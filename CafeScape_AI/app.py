import html
import json
import re

import streamlit as st

from rag_pipeline import CafeRAG
from wiki_pipeline import DocumentCollector, CacheStore
from settings import CACHE_PATH, TOP_K

from settings import (
    CHAT_MODEL,
    DATA_PATH,
    get_chroma_client,
    get_embedding_function,
    get_openai_client,
)

st.set_page_config(
    page_title="CafeScape AI - Semantic Explorer",
    page_icon="☕",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ==============================================================================
# 디자인
# ==============================================================================
st.markdown(
    """
<style>
  .stApp {
    background-color: #0d0e12 !important;
    background-image:
      radial-gradient(circle at 15% 15%, rgba(212,163,115,0.08) 0%, transparent 40%),
      radial-gradient(circle at 85% 85%, rgba(212,163,115,0.05) 0%, transparent 40%) !important;
    color: #f3f4f6 !important;
  }

  section[data-testid="stSidebar"] {
    background-color: rgba(18,19,24,0.9) !important;
    backdrop-filter: blur(20px);
    border-right: 1px solid rgba(255,255,255,0.08);
  }

  p, span, div, label {
    color: #e5e7eb !important;
  }

  h1, h2, h3, h4 {
    color: #ffffff !important;
    font-weight: 700 !important;
  }

  .gold-text {
    color: #e5b869 !important;
    font-weight: 700;
  }

  .cafe-card-box {
    background: rgba(26,27,34,0.8);
    border: 1px solid rgba(255,255,255,0.1);
    border-radius: 16px;
    padding: 16px;
    margin-bottom: 12px;
    backdrop-filter: blur(16px);
    transition: all 0.2s ease;
  }

  .cafe-card-box:hover {
    border-color: rgba(229,184,105,0.5);
    transform: translateY(-4px);
    box-shadow: 0 10px 25px rgba(0,0,0,0.6);
  }

  .card-img-wrap {
    width: 100%;
    height: 130px;
    border-radius: 10px;
    background-size: cover;
    background-position: center;
    margin-bottom: 12px;
    border: 1px solid rgba(255,255,255,0.08);
  }

  .chip-tag {
    display: inline-block;
    background: rgba(229,184,105,0.15);
    border: 1px solid rgba(229,184,105,0.3);
    padding: 2px 7px;
    border-radius: 6px;
    font-size: 0.72rem;
    font-weight: 600;
    margin-right: 4px;
    margin-bottom: 4px;
  }

  .match-label {
    display: inline-block;
    background: rgba(16,185,129,0.15);
    border: 1px solid rgba(16,185,129,0.4);
    border-radius: 6px;
    padding: 4px 8px;
    margin-bottom: 10px;
    font-size: 0.78rem;
    font-weight: 700;
  }

  .alternative-label {
    display: inline-block;
    background: rgba(229,184,105,0.12);
    border: 1px solid rgba(229,184,105,0.4);
    border-radius: 6px;
    padding: 4px 8px;
    margin-bottom: 10px;
    font-size: 0.78rem;
    font-weight: 700;
  }

  .source-badge {
    display: inline-block;
    background: rgba(229,184,105,0.25) !important;
    color: #f6c878 !important;
    border: 1px solid #d4a373;
    border-radius: 4px;
    padding: 1px 6px;
    font-size: 0.78rem;
    font-weight: 700;
    margin: 0 3px;
  }

  div[data-testid="stChatMessage"] {
    background-color: #161820 !important;
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px;
    padding: 14px;
    margin-bottom: 12px;
  }

  .stTextInput > div > div > input {
    background: rgba(15,16,19,0.9) !important;
    border: 1px solid #d4a373 !important;
    color: #ffffff !important;
    border-radius: 10px;
  }

  div[data-testid="stChatInput"] {
    background-color: transparent !important;
  }

  div[data-testid="stChatInput"] > div {
    background-color: #1a1b22 !important;
    border: 1px solid rgba(229,184,105,0.5);
    border-radius: 12px;
  }

  div[data-testid="stChatInput"] textarea {
    color: #ffffff !important;
    -webkit-text-fill-color: #ffffff !important;
    caret-color: #e5b869 !important;
  }

  div[data-testid="stChatInput"] textarea::placeholder {
    color: #9ca3af !important;
    -webkit-text-fill-color: #9ca3af !important;
  }

  .stButton > button {
    background: linear-gradient(135deg, #e5b869, #d4a373);
    color: #121316 !important;
    font-weight: 700;
    border: none;
    border-radius: 8px;
  }

  .stButton > button:hover {
    box-shadow: 0 0 14px rgba(212,163,115,0.4);
  }

  details[data-testid="stExpander"] summary {
    background-color: #22252f !important;
  }
  /* 카페 선택창: 전역 밝은 글자색 규칙보다 우선 적용 */
  section[data-testid="stSidebar"] [data-testid="stSelectbox"] [data-baseweb="select"] > div {
    background: #ffffff !important;
    border: 2px solid #b78036 !important;
    border-radius: 10px !important;
    min-height: 48px;
  }

  section[data-testid="stSidebar"] [data-testid="stSelectbox"] [data-baseweb="select"],
  section[data-testid="stSidebar"] [data-testid="stSelectbox"] [data-baseweb="select"] * {
    color: #172033 !important;
    -webkit-text-fill-color: #172033 !important;
    opacity: 1 !important;
    font-size: 15px !important;
    font-weight: 600 !important;
  }

  section[data-testid="stSidebar"] [data-testid="stSelectbox"] input {
    background: transparent !important;
    caret-color: #172033 !important;
  }

  section[data-testid="stSidebar"] [data-testid="stSelectbox"] svg {
    fill: #172033 !important;
  }

  /* 펼쳐진 목록은 사이드바 밖에 표시되므로 별도로 지정 */
  [data-baseweb="popover"],
  [data-baseweb="popover"] [data-baseweb="menu"],
  [role="listbox"],
  [data-testid="stSelectboxVirtualDropdown"] {
    background: #ffffff !important;
  }

  [data-baseweb="popover"] *,
  [role="listbox"] *,
  [data-testid="stSelectboxVirtualDropdown"] * {
    color: #172033 !important;
    -webkit-text-fill-color: #172033 !important;
    opacity: 1 !important;
    font-size: 15px !important;
    font-weight: 500 !important;
  }

  [role="listbox"] [role="option"],
  [data-testid="stSelectboxVirtualDropdown"] [role="option"] {
    background: #ffffff !important;
    padding-top: 12px !important;
    padding-bottom: 12px !important;
    line-height: 1.6 !important;
  }

  [role="listbox"] [role="option"]:hover,
  [role="listbox"] [role="option"]:focus,
  [role="listbox"] [role="option"][aria-selected="true"],
  [data-testid="stSelectboxVirtualDropdown"] [role="option"]:hover,
  [data-testid="stSelectboxVirtualDropdown"] [role="option"][aria-selected="true"] {
    background: #f3e5ce !important;
  }
</style>
""",
    unsafe_allow_html=True,
)

# ==============================================================================
# API 및 DB 초기화
# ==============================================================================
try:
    emb_fn = get_embedding_function()
    llm_client = get_openai_client()
except Exception as e:
    st.error(f"API 초기화 실패: {type(e).__name__}")
    st.info("settings.py와 프로젝트 .env의 API 설정을 확인해 주세요.")
    st.stop()

try:
    chroma_client = get_chroma_client()
except Exception as e:
    st.error(f"DB 연결 실패: {type(e).__name__}")
    st.stop()

collection_errors = []

try:
    meta_coll = chroma_client.get_collection(
        name="cafe_meta",
        embedding_function=emb_fn,
    )
    m_count = meta_coll.count()
except Exception as e:
    meta_coll = None
    m_count = 0
    collection_errors.append(f"카페 메타데이터: {type(e).__name__}")

try:
    wiki_coll = chroma_client.get_collection(
        name="cafe_wiki_docs",
        embedding_function=emb_fn,
    )
    w_count = wiki_coll.count()
except Exception as e:
    wiki_coll = None
    w_count = 0
    collection_errors.append(f"위키 문서: {type(e).__name__}")


# ==============================================================================
# 카페 데이터
# ==============================================================================
@st.cache_data
def load_cafes(path, modified_time):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


try:
    cafes = load_cafes(
        str(DATA_PATH),
        DATA_PATH.stat().st_mtime_ns,
    )

    if not cafes:
        raise ValueError("카페 데이터가 비어 있습니다.")

except Exception as e:
    st.error(f"카페 데이터 로드 실패: {type(e).__name__}")
    st.stop()

cafe_dict = {c["id"]: c for c in cafes}
cafe_options = [f"{c['name']} ({c['region']})" for c in cafes]

cafe_name_to_id = {
    f"{c['name']} ({c['region']})": c["id"]
    for c in cafes
}

THUMBNAILS = [
    "https://images.unsplash.com/photo-1554118811-1e0d58224f24?auto=format&fit=crop&w=600&q=80",
    "https://images.unsplash.com/photo-1495474472287-4d71bcdd2085?auto=format&fit=crop&w=600&q=80",
    "https://images.unsplash.com/photo-1501339847302-ac426a4a7cbb?auto=format&fit=crop&w=600&q=80",
]

if "messages" not in st.session_state:
    st.session_state.messages = []

if st.session_state.get("selected_cafe_id") not in cafe_dict:
    st.session_state.selected_cafe_id = cafes[0]["id"]
    st.session_state.messages = []

SEARCH_VERSION = "regional_alternatives_tpo4_v3"

if st.session_state.get("search_version") != SEARCH_VERSION:
    st.session_state.search_version = SEARCH_VERSION
    st.session_state.search_results = []
    st.session_state.last_search_query = ""
    st.session_state.search_conditions = []
    st.session_state.search_initialized = False
    st.session_state.search_notice = ""

# ==============================================================================
# 지역·메뉴 조건 필터
# ==============================================================================
BAKERY_WORDS = (
    "베이커리",
    "제과",
    "제빵",
    "빵",
    "바게트",
    "팡도르",
    "크루아상",
    "크로와상",
    "브리오슈",
    "소금빵",
    "몽블랑",
    "스콘",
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


def filter_candidates(query, cafe_data, apply_attrs=True):
    aliases = {}

    for cafe in cafe_data:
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

    for alias, region_name in province_aliases.items():
        aliases.setdefault(alias, set()).add(region_name)

    tokens = re.findall(r"[가-힣0-9]+", query)
    regions = []

    for token in tokens:
        cleaned = re.sub(
            r"(?:에서는|에서|에는|에|의|쪽|근처|주변)$",
            "",
            token,
        )

        if cleaned in aliases:
            regions.append((cleaned, aliases[cleaned]))

        elif len(cleaned) >= 3 and cleaned.endswith(
            ("시", "군", "구", "동", "읍", "면")
        ):
            return [], [f"등록되지 않은 지역: {cleaned}"]

    candidates = list(cafe_data)
    labels = []

    for label, region_parts in regions:
        labels.append(f"지역: {label}")

        candidates = [
            cafe
            for cafe in candidates
            if region_parts.intersection(cafe["region"].split())
        ]

    wants_bakery = any(
        word in query
        for word in ("베이커리", "제과", "제빵", "빵")
    )

    if apply_attrs and wants_bakery:
        if re.search(
            r"(?:베이커리|제과|제빵|빵).{0,5}(?:없는|제외|말고)",
            query,
        ):
            raise ValueError(
                "베이커리 제외 조건은 아직 지원하지 않습니다. "
                "지역과 원하는 메뉴를 입력해 주세요."
            )

        labels.append("메뉴: 베이커리 관련 정보 확인")

        def has_bakery_information(cafe):
            text = " ".join(
                [
                    cafe.get("name", ""),
                    " ".join(cafe.get("themes", [])),
                    cafe.get("signature_menu", ""),
                    cafe.get("overview", ""),
                ]
            )

            return any(word in text for word in BAKERY_WORDS)

        candidates = [
            cafe
            for cafe in candidates
            if has_bakery_information(cafe)
        ]

    if apply_attrs:
        for label, query_words, cafe_words in SPACE_FEATURES:
            if not any(word in query for word in query_words):
                continue

            labels.append(f"공간: {label}")

            candidates = [
                cafe
                for cafe in candidates
                if any(word in space_text(cafe) for word in cafe_words)
            ]

    return candidates, labels


def candidate_groups(query, cafe_data):
    exact, conditions = filter_candidates(query, cafe_data)

    has_region = any(
        condition.startswith("지역:")
        for condition in conditions
    )

    if not has_region:
        return exact, [], conditions

    # 대안은 메뉴·공간 조건만 완화하고 지역 조건은 유지합니다.
    regional, _ = filter_candidates(query, cafe_data, apply_attrs=False)
    exact_ids = {cafe["id"] for cafe in exact}

    alternatives = [
        cafe
        for cafe in regional
        if cafe["id"] not in exact_ids
    ]

    return exact, alternatives, conditions


def rank_candidates(query, candidates, limit):
    if not candidates or limit <= 0:
        return []

    candidate_ids = [cafe["id"] for cafe in candidates]

    if len(candidate_ids) == 1:
        where_filter = {"cafe_id": candidate_ids[0]}
    else:
        where_filter = {
            "cafe_id": {"$in": candidate_ids}
        }

    result = meta_coll.query(
        query_texts=[query],
        n_results=min(limit, len(candidate_ids)),
        where=where_filter,
    )

    allowed_ids = set(candidate_ids)

    return [
        cafe_id
        for cafe_id in (result.get("ids") or [[]])[0]
        if cafe_id in allowed_ids
    ]


def search_cafes(query):
    exact, alternatives, conditions = candidate_groups(
        query,
        cafes,
    )

    exact_ids = rank_candidates(query, exact, 3)

    # 条件一致を優先し、残りだけ同じ地域の代案で補います。
    remaining = 3 - len(exact_ids)

    alternative_ids = rank_candidates(
        query,
        alternatives,
        remaining,
    )

    has_filters = bool(conditions)

    results = [
        {
            "id": cafe_id,
            "kind": "exact",
            "label": "条件一致" if has_filters else "意味検索推薦",
        }
        for cafe_id in exact_ids
    ]

    results.extend(
        {
            "id": cafe_id,
            "kind": "alternative",
            "label": "同じ地域の代案",
        }
        for cafe_id in alternative_ids
    )

    # UI表示は韓国語に統一
    for result in results:
        if result["kind"] == "alternative":
            result["label"] = "같은 지역 대안"
        elif has_filters:
            result["label"] = "적용 필터 일치"
        else:
            result["label"] = "의미 검색 추천"

    return results, conditions


# ==============================================================================
# 근거 검색·답변
# ==============================================================================
@st.cache_resource
def get_rag_service():
    db = get_chroma_client()
    embedding = get_embedding_function()
    meta = db.get_collection("cafe_meta", embedding_function=embedding)
    wiki = db.get_or_create_collection("cafe_wiki_docs", embedding_function=embedding)
    llm = get_openai_client()
    collector = DocumentCollector(llm, wiki, CacheStore(CACHE_PATH))
    return CafeRAG(meta, wiki, llm, collector, cafes)


def generate_answer(cafe, question, tpo=False):
    st.session_state.last_pipeline_run = {}
    try:
        with st.status("근거 수집·검색 및 답변 생성 중...", expanded=True) as status:
            def show_progress(message):
                status.update(label=message)
                st.write(message)
            result = get_rag_service().run(cafe, question, tpo=tpo, top_k=TOP_K,
                                           progress=show_progress)
            status.update(label=f"답변 완료 · {result['elapsed_seconds']:.2f}초", state="complete", expanded=False)
        st.session_state.last_pipeline_run = {
            "logs": result["logs"],
            "elapsed_seconds": result["elapsed_seconds"],
            "cache_hit": result["collection_result"]["cache_hit"],
            "retrieved_count": len(result["all_sources"]),
        }
        return result["answer"], result["sources"], False
    except Exception as exc:
        message = f"검색 또는 답변 생성 실패: {type(exc).__name__}"
        if isinstance(exc, ValueError):
            # 내부 키·주소·응답 전문 대신 고정 설정 안내만 표시합니다.
            message += "\n\n메타 색인·WIKI_CONTACT·TOP_K 설정과 문서 선별·근거 인용 응답을 확인해 주세요."
        else:
            message += "\n\nAPI 설정·네트워크·DB 연결을 확인해 주세요."
        return message, [], True


def render_message(message):
    with st.chat_message(message["role"]):
        content = html.escape(message["content"], quote=False)
        content = re.sub(r"\[근거 (\d+)\]", r"<span class='source-badge'>[근거 \1]</span>", content)
        st.markdown(content, unsafe_allow_html=True)
        if message["role"] == "assistant":
            if message.get("sources"):
                with st.expander("📑 답변에 실제 인용한 근거", expanded=False):
                    for source in message["sources"]:
                        st.markdown(f"**[{source['tag']}] {source['title']}**")
                        st.caption(source.get("source_type", "출처 유형 미확인"))
                        url = source.get("url", "")
                        if url.startswith(("https://", "http://")):
                            st.link_button("관련 출처 열기", url)
                        if source.get("text"):
                            st.text(source["text"])
                        st.divider()
            elif not message.get("failed"):
                st.info("답변에 인용된 근거가 없습니다. 문서에서 확인되지 않는 내용입니다.")
            pipeline = message.get("pipeline", {})
            if pipeline:
                st.caption(f"처리 {pipeline['elapsed_seconds']:.2f}초 · "
                           f"수집 캐시 {'재사용' if pipeline['cache_hit'] else '신규'} · "
                           f"검색 근거 {pipeline['retrieved_count']}건")
                with st.expander("검색어·문서 선별·수집 기록"):
                    st.text("\n".join(pipeline["logs"]))


# ==============================================================================
# 사이드바
# ==============================================================================
with st.sidebar:
    st.markdown(
        "## ☕ <span class='gold-text'>CafeScape AI</span>",
        unsafe_allow_html=True,
    )
    st.caption("AI-Powered Semantic Space Guide")

    db_ready = (
        meta_coll is not None
        and wiki_coll is not None
        and m_count > 0
        and w_count > 0
    )

    if db_ready:
        st.success("Vector DB 연결됨")
    else:
        st.warning("Vector DB 일부 미준비")

    st.caption(f"Meta: {m_count}건 | Wiki: {w_count}청크")

    for error in collection_errors:
        st.warning(error)

    st.markdown("### 🏢 대상 카페 선택")

    current_index = next(
        index
        for index, cafe in enumerate(cafes)
        if cafe["id"] == st.session_state.selected_cafe_id
    )

    selected_name = st.selectbox(
        "카페 목록",
        cafe_options,
        index=current_index,
        label_visibility="collapsed",
    )

    new_id = cafe_name_to_id[selected_name]

    if new_id != st.session_state.selected_cafe_id:
        st.session_state.selected_cafe_id = new_id
        st.session_state.messages = []
        st.rerun()

    cur_cafe = cafe_dict[st.session_state.selected_cafe_id]

    st.markdown(
        f"📍 **위치:** {cur_cafe['region']}\n\n"
        f"☕ **시그니처:** {cur_cafe.get('signature_menu', '')}\n\n"
        f"🏛 **특징:** {cur_cafe.get('spatial_features', '')}"
    )

    st.divider()
    st.markdown("### ✨ 도메인 특화 기능")

    tpo_clicked = st.button(
        "📍 TPO · 취향별 방문 가이드",
        use_container_width=True,
    )

    if tpo_clicked:
        question = (
            "다음 순서로 근거 기반 방문 가이드를 작성해 주세요.\n"
            "1. 방문 대상 제안\n"
            "2. 지역 탐방 제안\n"
            "3. 공간의 매력\n"
            "4. 취향별 추천"
        )

        answer, sources, failed = generate_answer(cur_cafe, question, tpo=True)

        st.session_state.messages.append(
            {
                "role": "user",
                "content": (
                    "방문 대상·지역 탐방·공간의 매력·"
                    "취향별 추천을 알려줘."
                ),
            }
        )

        st.session_state.messages.append(
            {
                "role": "assistant",
                "content": answer,
                "sources": sources,
                "failed": failed,
                "pipeline": st.session_state.get("last_pipeline_run", {}),
            }
        )

        st.rerun()

# ==============================================================================
# 자연어 조건 기반 카페 탐색
# ==============================================================================
st.markdown(
    "### 🔍 <span class='gold-text'>자연어 조건 기반 카페 탐색</span>",
    unsafe_allow_html=True,
)

col_search, col_button = st.columns([5, 1])

with col_search:
    search_query = st.text_input(
        "자연어 조건 입력",
        value="성수동 베이커리 카페",
        placeholder="예: 성수동 베이커리 카페",
        label_visibility="collapsed",
    )

with col_button:
    search_clicked = st.button(
        "AI로 탐색 ✨",
        use_container_width=True,
        disabled=meta_coll is None or m_count == 0,
    )

st.caption(
    "지역·베이커리·공간(바다·통창·한옥·루프탑·테라스) 조건을 우선 적용하고, "
    "결과가 적으면 같은 지역의 대안을 함께 보여드립니다."
)

initial_search = (
    not st.session_state.search_initialized
    and meta_coll is not None
    and m_count > 0
)

if search_clicked or initial_search:
    st.session_state.search_initialized = True
    st.session_state.search_results = []
    st.session_state.search_conditions = []
    st.session_state.search_notice = ""
    st.session_state.last_search_query = search_query.strip()

    if not search_query.strip():
        st.session_state.search_notice = "검색 조건을 입력해 주세요."

    else:
        try:
            with st.spinner("조건 일치 카페와 같은 지역 대안 검색 중..."):
                results, conditions = search_cafes(
                    search_query.strip()
                )

            st.session_state.search_results = results
            st.session_state.search_conditions = conditions

            if not results:
                st.session_state.search_notice = (
                    "입력한 조건을 모두 만족하는 카페가 등록 데이터에 없습니다. "
                    "지역·메뉴·공간 조건을 줄여 다시 검색해 주세요."
                )

        except ValueError as e:
            st.session_state.search_notice = str(e)

        except Exception as e:
            st.session_state.search_notice = (
                f"카페 검색 실패: {type(e).__name__}. "
                "DB 연결과 임베딩 API 설정을 확인해 주세요."
            )

if st.session_state.last_search_query:
    st.caption(
        f"검색 조건: {st.session_state.last_search_query}"
    )

if st.session_state.search_conditions:
    st.info(
        "적용한 필터: "
        + " · ".join(st.session_state.search_conditions)
    )

if st.session_state.search_notice:
    st.warning(st.session_state.search_notice)

results = st.session_state.search_results

if results:
    exact_count = sum(
        item["kind"] == "exact"
        for item in results
    )

    alternative_count = sum(
        item["kind"] == "alternative"
        for item in results
    )

    if st.session_state.search_conditions:
        st.caption(
            f"적용 필터 일치 {exact_count}곳"
            f" · 같은 지역 대안 {alternative_count}곳"
        )
    else:
        st.caption(f"의미 검색 추천 {len(results)}곳")

    if alternative_count:
        st.info(
            "‘같은 지역 대안’은 지역 조건은 일치하지만, "
            "등록 데이터에서 메뉴·공간 조건이 확인되지 않은 카페입니다."
        )

    # 한 곳만 있어도 카드가 화면 전체로 늘어나지 않도록 유지
    columns = st.columns(3)

    for index, item in enumerate(results):
        target = cafe_dict.get(item["id"])

        if target is None:
            continue

        with columns[index]:
            chips = "".join(
                f"<span class='chip-tag'>{html.escape(str(theme))}</span>"
                for theme in target.get("themes", [])[:3]
            )

            thumbnail = THUMBNAILS[index % len(THUMBNAILS)]

            label_class = (
                "alternative-label"
                if item["kind"] == "alternative"
                else "match-label"
            )

            st.markdown(
                f"""
<div class="cafe-card-box">
  <span class="{label_class}">{html.escape(item['label'])}</span>
  <div class="card-img-wrap"
       style="background-image:url('{thumbnail}');"></div>
  <div>{chips}</div>
  <h4>{html.escape(target['name'])}</h4>
  <div>📍 {html.escape(target['region'])}</div>
  <div>☕ {html.escape(target.get('signature_menu', ''))}</div>
</div>
""",
                unsafe_allow_html=True,
            )

            st.caption("분위기 예시 이미지 · 실제 매장 사진 아님")

            if st.button(
                "👉 이 카페로 Q&A 시작",
                key=f"select_{item['id']}",
                use_container_width=True,
            ):
                st.session_state.selected_cafe_id = item["id"]
                st.session_state.messages = []
                st.rerun()

st.divider()

# ==============================================================================
# RAG 질의응답
# ==============================================================================
st.markdown(
    f"### 🏢 {cur_cafe['name']} - 공간 Q&A 세션"
)

st.markdown(
    f"📍 **위치:** {cur_cafe['region']} | "
    f"☕ **대표메뉴:** {cur_cafe.get('signature_menu', '정보 없음')}"
)

st.write(cur_cafe.get("overview", ""))

for message in st.session_state.messages:
    render_message(message)

user_question = st.chat_input(
    f"{cur_cafe['name']}의 특징, 메뉴, 주변 명소에 대해 물어보세요..."
)

if user_question and user_question.strip():
    user_message = {
        "role": "user",
        "content": user_question.strip(),
    }

    st.session_state.messages.append(user_message)
    render_message(user_message)

    answer, sources, failed = generate_answer(cur_cafe, user_question.strip())

    assistant_message = {
        "role": "assistant",
        "content": answer,
        "sources": sources,
        "failed": failed,
                "pipeline": st.session_state.get("last_pipeline_run", {}),
    }

    st.session_state.messages.append(assistant_message)
    render_message(assistant_message)