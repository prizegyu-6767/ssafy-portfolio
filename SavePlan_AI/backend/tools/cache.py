"""캐시 + get_product_detail (로컬 서버 API 툴, 외부 호출 0회).

- session_cache : 세션(대화)별, 메모리에만, 마지막 조회 후 SESSION_TTL 지나면 버린다.
  재계획·후속 요청은 여기만 쓴다 (F3009, NF3004).
금감원 약관 제9조 ③(정보 복제·저장 금지)에 따라 세션을 넘어 공유하는 전역 캐시나
디스크 저장은 하지 않는다. 새 대화는 금감원을 다시 조회한다.
AgentState에는 넣지 않는다(토큰 폭발 방지).
"""
import time

from .errors import ToolError
from .schema import fail, ok, tool_guard

SESSION_TTL = 3600  # 1시간: 한 번의 상담(재계획·후속 요청)에는 충분하고, 오래 쌓아두지 않는다
session_cache: dict[str, dict[str, tuple[float, dict]]] = {}


def clear_all() -> None:
    session_cache.clear()


def _expire() -> None:
    now = time.time()
    for sid in list(session_cache):
        alive = {k: v for k, v in session_cache[sid].items() if now - v[0] < SESSION_TTL}
        if alive:
            session_cache[sid] = alive
        else:
            del session_cache[sid]


def get_product_entry(session_id: str, product_type: str) -> dict | None:
    _expire()
    hit = session_cache.get(session_id, {}).get(product_type)
    return hit[1] if hit else None


def put_session_entry(session_id: str, product_type: str, entry: dict) -> None:
    _expire()
    session_cache.setdefault(session_id, {})[product_type] = (time.time(), entry)


def make_entry(base_list: list[dict], option_list: list[dict]) -> dict:
    """baseList/optionList를 (fin_co_no, fin_prdt_cd) 키로 색인한다."""
    base = {(b["fin_co_no"], b["fin_prdt_cd"]): b for b in base_list}
    options: dict[tuple, list[dict]] = {}
    for o in option_list:
        options.setdefault((o["fin_co_no"], o["fin_prdt_cd"]), []).append(o)
    months = sorted({b.get("dcls_month") for b in base_list if b.get("dcls_month")})
    return {"base": base, "options": options, "dcls_month": months[-1] if months else None}


@tool_guard("CACHE")
def get_product_detail(session_id: str, product_type: str, fin_co_no: str,
                       fin_prdt_cd: str, save_trm: int | None = None) -> dict:
    entry = get_product_entry(session_id, product_type)
    if entry is None:
        return fail(ToolError.NO_RESULT, "CACHE",
                    "조회된 상품 목록이 없습니다. 먼저 상품을 조회해야 합니다.")
    key = (fin_co_no, fin_prdt_cd)
    base = entry["base"].get(key)
    if base is None:
        return fail(ToolError.NO_RESULT, "CACHE", "해당 상품을 찾지 못했습니다.")
    opts = entry["options"].get(key, [])
    if save_trm is not None:
        opts = [o for o in opts if str(o.get("save_trm")) == str(save_trm)]
        if not opts:
            return fail(ToolError.NO_TERM_OPTION, "CACHE")
    return ok({"base": base, "options": opts}, "CACHE",
              dcls_month=entry["dcls_month"], cached=True)
