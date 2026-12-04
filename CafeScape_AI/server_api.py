import json
import logging
import re

from rag_pipeline import CafeRAG
from wiki_pipeline import DocumentCollector, CacheStore
from settings import CACHE_PATH, TOP_K

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from settings import (
    CHAT_MODEL,
    DATA_PATH,
    ROOT,
    get_chroma_client,
    get_embedding_function,
    get_openai_client,
)

logger = logging.getLogger(__name__)

app = FastAPI(title="CafeScape RAG API Server")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "http://localhost:5500",
        "http://127.0.0.1:5500",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

# ==============================================================================
# 공통 설정으로 API·DB·데이터 초기화
# ==============================================================================
initialization_error = False
meta_coll = wiki_coll = llm_client = None
try:
    emb_fn = get_embedding_function()
    llm_client = get_openai_client()
    chroma_client = get_chroma_client()
    try:
        meta_coll = chroma_client.get_collection("cafe_meta", embedding_function=emb_fn)
    except Exception:
        meta_coll = None
    wiki_coll = chroma_client.get_or_create_collection("cafe_wiki_docs", embedding_function=emb_fn)
except Exception:
    initialization_error = True

with open(DATA_PATH, "r", encoding="utf-8") as f:
    cafes_data = json.load(f)

cafe_dict = {
    cafe["id"]: cafe
    for cafe in cafes_data
}

# ==============================================================================
# 요청·응답 모델
# ==============================================================================
class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)


class ChatRequest(BaseModel):
    cafe_id: str = Field(min_length=1)
    question: str = Field(min_length=1, max_length=5000)


class SourceItem(BaseModel):
    tag: str
    title: str
    url: str
    source_type: str = ""


class ChatResponse(BaseModel):
    answer: str
    sources: list[SourceItem]
    elapsed_seconds: float = 0
    cache_hit: bool = False
    logs: list[str] = []


# ==============================================================================
# 지역·베이커리 조건 검색
# ==============================================================================
BAKERY_WORDS = (
    "베이커리", "제과", "제빵", "빵", "바게트",
    "팡도르", "크루아상", "크로와상",
    "브리오슈", "소금빵", "몽블랑", "스콘",
)

# (조건 이름, 질문에서 찾을 단어, 카페 정보에서 확인할 단어)
SPACE_FEATURES = (
    ("바다 조망", ("바다", "오션", "해변", "바닷"), ("바다", "오션", "해변", "해안", "바닷")),
    ("통창", ("통창", "통유리"), ("통창", "통유리")),
    ("한옥", ("한옥",), ("한옥",)),
    ("루프탑", ("루프탑", "옥상"), ("루프탑", "옥상")),
    ("테라스", ("테라스",), ("테라스",)),
)


def space_text(cafe):
    return " ".join(
        [
            cafe.get("name", ""),
            " ".join(cafe.get("themes", [])),
            cafe.get("spatial_features", ""),
            cafe.get("overview", ""),
        ]
    )


def filter_candidates(query, apply_menu=True):
    aliases = {}

    for cafe in cafes_data:
        for part in cafe["region"].split():
            if len(part) < 2:
                continue

            aliases.setdefault(part, set()).add(part)

            if len(part) >= 3 and part.endswith(
                ("시", "군", "구", "동", "읍", "면")
            ):
                aliases.setdefault(part[:-1], set()).add(part)

    province_aliases = {
        "서울특별시": "서울",
        "부산광역시": "부산",
        "대전광역시": "대전",
        "대구광역시": "대구",
        "광주광역시": "광주",
        "인천광역시": "인천",
        "경기도": "경기",
        "강원도": "강원",
        "강원특별자치도": "강원",
        "제주도": "제주",
        "제주특별자치도": "제주",
    }

    for alias, name in province_aliases.items():
        aliases.setdefault(alias, set()).add(name)

    candidates = list(cafes_data)
    conditions = []

    for token in re.findall(r"[가-힣0-9]+", query):
        cleaned = re.sub(
            r"(?:에서는|에서|에는|에|의|쪽|근처|주변)$",
            "",
            token,
        )

        if cleaned in aliases:
            region_parts = aliases[cleaned]
            conditions.append(f"지역: {cleaned}")

            candidates = [
                cafe
                for cafe in candidates
                if region_parts.intersection(cafe["region"].split())
            ]

        elif len(cleaned) >= 3 and cleaned.endswith(
            ("시", "군", "구", "동", "읍", "면")
        ):
            return [], [f"등록되지 않은 지역: {cleaned}"]

    wants_bakery = any(
        word in query
        for word in ("베이커리", "제과", "제빵", "빵")
    )

    if apply_menu and wants_bakery:
        if re.search(
            r"(?:베이커리|제과|제빵|빵).{0,5}(?:없는|제외|말고)",
            query,
        ):
            raise HTTPException(
                status_code=400,
                detail="베이커리 제외 조건은 아직 지원하지 않습니다.",
            )

        conditions.append("메뉴: 베이커리 관련 정보 확인")

        matched = []

        for cafe in candidates:
            text = " ".join(
                [
                    cafe.get("name", ""),
                    " ".join(cafe.get("themes", [])),
                    cafe.get("signature_menu", ""),
                    cafe.get("overview", ""),
                ]
            )

            if any(word in text for word in BAKERY_WORDS):
                matched.append(cafe)

        candidates = matched

    if apply_menu:
        for label, query_words, cafe_words in SPACE_FEATURES:
            if not any(word in query for word in query_words):
                continue

            conditions.append(f"공간: {label}")

            candidates = [
                cafe
                for cafe in candidates
                if any(word in space_text(cafe) for word in cafe_words)
            ]

    return candidates, conditions


def rank_candidates(query, candidates, limit):
    if not candidates or limit <= 0:
        return []

    ids = [cafe["id"] for cafe in candidates]

    if len(ids) == 1:
        where_filter = {"cafe_id": ids[0]}
    else:
        where_filter = {"cafe_id": {"$in": ids}}

    result = meta_coll.query(
        query_texts=[query],
        n_results=min(limit, len(ids)),
        where=where_filter,
    )

    allowed_ids = set(ids)

    return [
        cafe_id
        for cafe_id in (result.get("ids") or [[]])[0]
        if cafe_id in allowed_ids
    ]


# ==============================================================================
# 엔드포인트
# ==============================================================================
@app.get("/")
def get_index():
    index_path = ROOT / "index.html"

    if not index_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="index.html 파일이 없습니다.",
        )

    return FileResponse(index_path)


@app.get("/api/health")
def get_health():
    meta_count = meta_coll.count() if meta_coll is not None else 0
    wiki_count = wiki_coll.count() if wiki_coll is not None else 0

    return {
        "status": (
            "ok"
            if meta_count > 0 and wiki_count > 0
            else "degraded"
        ),
        "cafes": len(cafes_data),
        "meta_count": meta_count,
        "wiki_count": wiki_count,
        "chat_model": CHAT_MODEL,
    }


@app.post("/api/search")
def search_cafes(req: SearchRequest):
    query = req.query.strip()

    if not query:
        raise HTTPException(
            status_code=400,
            detail="검색 조건을 입력해 주세요.",
        )

    if meta_coll is None:
        raise HTTPException(
            status_code=503,
            detail="카페 DB가 준비되지 않았습니다.",
        )

    exact, conditions = filter_candidates(query)
    alternatives = []

    if any(label.startswith("지역:") for label in conditions):
        regional, _ = filter_candidates(
            query,
            apply_menu=False,
        )
        exact_ids = {cafe["id"] for cafe in exact}

        alternatives = [
            cafe
            for cafe in regional
            if cafe["id"] not in exact_ids
        ]

    try:
        exact_ids = rank_candidates(query, exact, 3)

        alternative_ids = rank_candidates(
            query,
            alternatives,
            3 - len(exact_ids),
        )

    except Exception:
        logger.exception("카페 검색 실패")
        raise HTTPException(
            status_code=502,
            detail="카페 검색에 실패했습니다. 서버 로그를 확인해 주세요.",
        ) from None

    matched_cafes = []

    for kind, ids in (
        ("exact", exact_ids),
        ("alternative", alternative_ids),
    ):
        for cafe_id in ids:
            cafe = cafe_dict[cafe_id]

            if kind == "alternative":
                label = "같은 지역 대안"
            elif conditions:
                label = "적용 필터 일치"
            else:
                label = "의미 검색 추천"

            matched_cafes.append(
                {
                    "id": cafe["id"],
                    "name": cafe["name"],
                    "region": cafe["region"],
                    "themes": cafe.get("themes", []),
                    "signature_menu": cafe.get("signature_menu", ""),
                    "rank": len(matched_cafes) + 1,
                    "match_type": kind,
                    "match_label": label,
                }
            )

    if alternative_ids:
        notice = "같은 지역 대안은 지역은 맞지만 메뉴·공간 조건이 확인되지 않은 카페입니다."
    elif not matched_cafes and conditions:
        notice = (
            "입력한 조건(" + " · ".join(conditions) + ")을 모두 만족하는 카페가 "
            "등록 데이터에 없습니다. 조건을 줄여 다시 검색해 주세요."
        )
    else:
        notice = ""

    return {
        "results": matched_cafes,
        "conditions": conditions,
        "notice": notice,
    }


_rag_service = None


def get_rag_service():
    global _rag_service
    if initialization_error or meta_coll is None or llm_client is None or wiki_coll is None:
        raise HTTPException(status_code=503, detail="API 또는 카페 DB가 준비되지 않았습니다. 설정·색인을 확인하세요.")
    if _rag_service is None:
        _rag_service = CafeRAG(meta_coll, wiki_coll, llm_client,
            DocumentCollector(llm_client, wiki_coll, CacheStore(CACHE_PATH)), cafes_data)
    return _rag_service


@app.post("/api/chat", response_model=ChatResponse)
def chat_with_rag(req: ChatRequest):
    cafe = cafe_dict.get(req.cafe_id)
    if cafe is None:
        raise HTTPException(status_code=404, detail="카페를 찾을 수 없습니다.")
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="질문을 입력해 주세요.")
    service = get_rag_service()
    try:
        result = service.run(cafe, req.question, top_k=TOP_K)
    except Exception as exc:
        # 예외 전문·키를 응답하지 않음. 세부 원인 대신 설정 안내.
        logger.warning("RAG 요청 실패: %s", type(exc).__name__)
        raise HTTPException(status_code=502,
            detail="근거 수집 또는 답변 생성 실패. API·WIKI_CONTACT·색인 설정과 응답 형식을 확인하세요.") from None
    return ChatResponse(answer=result["answer"],
        sources=[SourceItem(**{k:s[k] for k in ("tag","title","url","source_type")}) for s in result["sources"]],
        elapsed_seconds=result["elapsed_seconds"],
        cache_hit=result["collection_result"]["cache_hit"], logs=result["logs"])
