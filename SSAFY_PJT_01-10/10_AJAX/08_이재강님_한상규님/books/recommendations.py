"""F1005 AI 기반 연관 도서 추천.

동작 순서
1. GMS_KEY 가 있으면 SSAFY GMS(OpenAI Proxy)의 text-embedding-3-small 로 전체 도서를 임베딩한다.
   - 텍스트별 임베딩은 embeddings_gms.pkl 에 저장해서 같은 텍스트는 다시 요청하지 않는다.
2. 키가 없거나 네트워크·응답 오류가 나면 로컬 TF-IDF 벡터(numpy)로 폴백한다.
   - kiwipiepy 가 설치돼 있으면 명사·형용사·동사 위주로 형태소를 분석하고, 없으면 한글 2-gram 으로 토큰화한다.
3. 정규화한 벡터끼리 곱해 N x N 코사인 유사도 행렬을 만들고 similarity_<backend>.pkl 로 캐싱한다.
   - 도서 수·pk 합계·최대 pk 로 만든 시그니처가 바뀌면(도서 추가·삭제) 자동으로 다시 만든다.
4. 현재 도서 행에서 유사도가 높은 Top-N 을 고른다.
5. 위 과정이 모두 실패하면 기존 규칙(같은 장르 → 같은 작가 → 평점)으로 추천한다.
   어떤 경우에도 예외를 밖으로 던지지 않아 상세 페이지가 500 으로 죽지 않는다.

캐시를 미리 만들어 두려면 다음 명령을 실행한다(첫 상세 페이지 요청의 지연을 없애는 용도).
    python manage.py shell -c "from books.recommendations import build_index; build_index()"
"""
import hashlib
import logging
import os
import pickle
import re
import threading
import time
from math import log
from pathlib import Path

import numpy as np
import requests
from django.conf import settings
from django.db.models import Case, Count, IntegerField, Max, Sum, Value, When

from .models import Book
from .utils import get_gms_config

logger = logging.getLogger(__name__)

EMBEDDING_MODEL = "text-embedding-3-small"
BATCH_SIZE = 100            # 한 번의 임베딩 요청에 담을 문서 수
REQUEST_TIMEOUT = 20        # 초
MAX_TEXT_CHARS = 1500       # 임베딩에 넣을 최대 글자 수(토큰 비용 제한)
GMS_RETRY_COOLDOWN = 300    # GMS 실패 후 이 시간(초) 동안은 바로 로컬로 폴백
TFIDF_MAX_FEATURES = 8000
INDEX_VERSION = 1

_build_lock = threading.Lock()
_memory_index = {}          # backend -> index dict (매 요청마다 pickle 을 다시 읽지 않도록)
_gms_failed_at = None     # 마지막 GMS 실패 시각(time.monotonic)
_kiwi = None


# --------------------------------------------------------------------------- 캐시 유틸
def cache_dir() -> Path:
    path = Path(getattr(settings, "RECOMMENDATION_CACHE_DIR", settings.BASE_DIR / "recommend_cache"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def _load_pickle(path: Path):
    try:
        with open(path, "rb") as f:
            return pickle.load(f)
    except FileNotFoundError:
        return None
    except Exception:  # 깨진 캐시 파일은 무시하고 다시 만든다.
        logger.warning("추천 캐시 %s 를 읽지 못해 새로 만듭니다.", path.name)
        return None


def _save_pickle(path: Path, obj) -> None:
    # 임시 파일에 쓴 뒤 교체해서, 쓰는 도중 다른 요청이 반쯤 쓰인 파일을 읽지 않게 한다.
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    with open(tmp, "wb") as f:
        pickle.dump(obj, f, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(tmp, path)


def _text_hash(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- 코퍼스
def corpus_signature() -> str:
    agg = Book.objects.aggregate(count=Count("pk"), total=Sum("pk"), last=Max("pk"))
    return f"{agg['count']}-{agg['total']}-{agg['last']}"


def _book_rows():
    return list(
        Book.objects.order_by("pk").values(
            "pk", "title", "subTitle", "author", "category__name", "description"
        )
    )


def book_text(row) -> str:
    """임베딩에 사용할 도서 텍스트: 제목·부제·작가·분류·소개."""
    parts = [row["title"], row.get("subTitle") or "", f"저자 {row['author']}",
             f"분류 {row['category__name']}", row["description"]]
    return "\n".join(p for p in parts if p)[:MAX_TEXT_CHARS]


# --------------------------------------------------------------------------- 백엔드 1: GMS 임베딩
def _request_embeddings(texts, key, url):
    response = requests.post(
        f"{url}/embeddings",
        headers={"Authorization": f"Bearer {key}"},
        json={"model": EMBEDDING_MODEL, "input": texts, "encoding_format": "float"},
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    rows = sorted(response.json()["data"], key=lambda row: row["index"])
    if len(rows) != len(texts):
        raise ValueError("임베딩 응답 개수가 요청과 다릅니다.")
    return [row["embedding"] for row in rows]


def _gms_vectors(rows) -> np.ndarray:
    key, url = get_gms_config()
    if not key:
        raise RuntimeError("GMS_KEY 가 설정되지 않았습니다.")

    path = cache_dir() / "embeddings_gms.pkl"
    store = _load_pickle(path)
    if not isinstance(store, dict) or store.get("model") != EMBEDDING_MODEL:
        store = {"model": EMBEDDING_MODEL, "vectors": {}}
    vectors = store["vectors"]

    texts = [book_text(row) for row in rows]
    hashes = [_text_hash(text) for text in texts]
    missing = list(dict.fromkeys(h for h in hashes if h not in vectors))  # 중복 제거, 순서 유지
    text_by_hash = dict(zip(hashes, texts))

    for start in range(0, len(missing), BATCH_SIZE):
        batch = missing[start:start + BATCH_SIZE]
        embeddings = _request_embeddings([text_by_hash[h] for h in batch], key, url)
        for h, embedding in zip(batch, embeddings):
            vectors[h] = np.asarray(embedding, dtype=np.float32)
        _save_pickle(path, store)  # 배치마다 저장 → 중간에 실패해도 받은 만큼은 남는다.
        logger.info("GMS 임베딩 %d/%d", min(start + BATCH_SIZE, len(missing)), len(missing))

    return np.vstack([vectors[h] for h in hashes])


# --------------------------------------------------------------------------- 백엔드 2: 로컬 TF-IDF
_TOKEN_RE = re.compile(r"[가-힣]+|[a-z]+|\d+")
_KIWI_TAGS = {"NNG", "NNP", "VV", "VA", "SL"}


def _get_kiwi():
    global _kiwi
    if _kiwi is None:
        try:
            from kiwipiepy import Kiwi  # 선택 의존성
            _kiwi = Kiwi()
        except Exception:
            _kiwi = False
    return _kiwi or None


def tokenizer_name() -> str:
    return "kiwi" if _get_kiwi() else "bigram"


def tokenize(text: str):
    kiwi = _get_kiwi()
    if kiwi:
        return [t.form.lower() for t in kiwi.tokenize(text) if t.tag in _KIWI_TAGS and len(t.form) > 1]
    tokens = []
    for word in _TOKEN_RE.findall(text.lower()):
        if "가" <= word[0] <= "힣":
            # 형태소 분석기 없이도 '소년이'·'소년은' 이 '소년' 을 공유하도록 2글자 단위로 자른다.
            tokens.extend(word[i:i + 2] for i in range(max(len(word) - 1, 1)))
        elif len(word) > 1:
            tokens.append(word)
    return tokens


def _local_vectors(rows) -> np.ndarray:
    docs = []
    for row in rows:
        tokens = tokenize(f"{row['title']} {row.get('subTitle') or ''} {row['description']}")
        # 같은 작가·같은 분류를 특수 토큰으로 넣어 약한 가산점을 준다(작가는 2회).
        tokens += [f"__author__{row['author']}"] * 2 + [f"__category__{row['category__name']}"]
        docs.append(tokens)

    n_docs = len(docs)
    df = {}
    for tokens in docs:
        for token in set(tokens):
            df[token] = df.get(token, 0) + 1
    # 한 문서에만 나온 단어와 절반 이상에 나온 흔한 단어는 유사도 판단에 도움이 안 되므로 제외
    candidates = [t for t, c in df.items() if 2 <= c <= max(2, n_docs // 2)]
    candidates.sort(key=lambda t: (-df[t], t))
    vocab = {t: i for i, t in enumerate(candidates[:TFIDF_MAX_FEATURES])}
    idf = np.array([log((1 + n_docs) / (1 + df[t])) + 1 for t in vocab], dtype=np.float32)

    matrix = np.zeros((n_docs, len(vocab)), dtype=np.float32)
    for row_index, tokens in enumerate(docs):
        counts = {}
        for token in tokens:
            col = vocab.get(token)
            if col is not None:
                counts[col] = counts.get(col, 0) + 1
        for col, count in counts.items():
            matrix[row_index, col] = 1 + log(count)
    return matrix * idf


# --------------------------------------------------------------------------- 유사도 행렬
def cosine_similarity_matrix(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    normalized = vectors / np.where(norms == 0, 1, norms)
    similarity = (normalized @ normalized.T).astype(np.float32)
    np.fill_diagonal(similarity, -1.0)  # 자기 자신은 추천하지 않는다.
    return similarity


def _signature_for(backend: str) -> str:
    signature = corpus_signature()
    if backend == "local":
        signature += f"-{tokenizer_name()}"
    elif backend == "gms":
        signature += f"-{EMBEDDING_MODEL}"
    return signature


def get_index(backend: str, rebuild: bool = False):
    """backend('gms'|'local') 의 유사도 인덱스를 메모리 → pickle → 새로 계산 순으로 가져온다."""
    signature = _signature_for(backend)
    path = cache_dir() / f"similarity_{backend}.pkl"

    def is_fresh(index):
        return (isinstance(index, dict) and index.get("version") == INDEX_VERSION
                and index.get("signature") == signature)

    if not rebuild:
        index = _memory_index.get(backend)
        if is_fresh(index):
            return index
        index = _load_pickle(path)
        if is_fresh(index):
            _memory_index[backend] = index
            return index

    with _build_lock:  # 여러 요청이 동시에 같은 인덱스를 만들지 않도록
        if not rebuild:
            index = _memory_index.get(backend) or _load_pickle(path)
            if is_fresh(index):
                _memory_index[backend] = index
                return index
        started = time.monotonic()
        rows = _book_rows()
        vectors = _gms_vectors(rows) if backend == "gms" else _local_vectors(rows)
        pks = [row["pk"] for row in rows]
        index = {
            "version": INDEX_VERSION,
            "backend": backend,
            "signature": signature,
            "pks": pks,
            "position": {pk: i for i, pk in enumerate(pks)},
            "similarity": cosine_similarity_matrix(vectors),
        }
        _save_pickle(path, index)
        _memory_index[backend] = index
        logger.info("추천 인덱스(%s) %d권 생성: %.1fs", backend, len(pks), time.monotonic() - started)
        return index


def build_index():
    """캐시 사전 생성용. 가능한 백엔드의 인덱스를 모두 만든다."""
    built = {"local": len(get_index("local", rebuild=True)["pks"])}
    if get_gms_config()[0]:
        built["gms"] = len(get_index("gms", rebuild=True)["pks"])
    return built


# --------------------------------------------------------------------------- 추천
def _top_from_index(index, book, top_n):
    position = index["position"].get(book.pk)
    if position is None:
        return None
    row = index["similarity"][position]
    order = np.argsort(-row)[:top_n]
    picks = [(index["pks"][i], float(row[i])) for i in order if row[i] > 0]
    books = Book.objects.in_bulk([pk for pk, _ in picks])
    result = []
    for pk, score in picks:
        item = books.get(pk)
        if item is not None:
            item.similarity = round(score, 3)
            result.append(item)
    return result


def _rule_based(book, top_n):
    """임베딩을 쓸 수 없을 때의 최종 폴백: 같은 장르 → 같은 작가 → 평점 순."""
    return list(
        Book.objects.exclude(pk=book.pk).annotate(
            same_genre=Case(When(category_id=book.category_id, then=Value(1)), default=Value(0), output_field=IntegerField()),
            same_author=Case(When(author=book.author, then=Value(1)), default=Value(0), output_field=IntegerField()),
        ).order_by("-same_genre", "-same_author", "-customer_review_rank", "pk")[:top_n]
    )


def recommend_with_meta(book, top_n=3):
    """(추천 도서 리스트, 사용한 방식) 을 돌려준다. 방식: 'gms' | 'local' | 'rule'."""
    global _gms_failed_at
    backends = []
    in_cooldown = _gms_failed_at is not None and time.monotonic() - _gms_failed_at < GMS_RETRY_COOLDOWN
    if get_gms_config()[0] and not in_cooldown:
        backends.append("gms")
    backends.append("local")

    for backend in backends:
        try:
            result = _top_from_index(get_index(backend), book, top_n)
            if result:
                return result, backend
        except Exception:
            if backend == "gms":
                _gms_failed_at = time.monotonic()
                logger.warning("GMS 임베딩 추천 실패 → 로컬 TF-IDF 로 폴백합니다.", exc_info=True)
            else:
                logger.warning("로컬 추천 실패 → 규칙 기반으로 폴백합니다.", exc_info=True)

    try:
        return _rule_based(book, top_n), "rule"
    except Exception:
        logger.exception("규칙 기반 추천까지 실패했습니다.")
        return [], "rule"


def recommend(book, top_n=3):
    """기존 시그니처 유지: 추천 도서 리스트만 돌려준다."""
    return recommend_with_meta(book, top_n)[0]
