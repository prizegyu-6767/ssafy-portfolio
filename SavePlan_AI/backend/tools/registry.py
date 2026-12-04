"""Tool 레지스트리 (F3001). LLM에는 이름·설명·입력 스키마만 넘긴다.

설명은 기능이 아니라 '언제 쓰는지'를 적는다 (명세서 2.3).
session_id는 LLM이 정하는 값이 아니므로 스키마에 넣지 않고 호출할 때 주입한다.
"""
from . import cache, fss, holiday, kakao
from .errors import ToolError
from .schema import fail

TOOLS: dict[str, dict] = {
    "search_saving_products": {
        "kind": "external", "fn": fss.search_saving_products,
        "description": "사용자가 저축 목표 달성이나 예금·적금 상품 조회를 요청해 후보 상품 목록과 금리가 필요할 때 사용한다.",
        "parameters": {"type": "object", "properties": {
            "product_type": {"type": "string", "enum": ["saving", "deposit"],
                             "description": "적금이면 saving, 정기예금이면 deposit"}},
            "required": ["product_type"]},
    },
    "get_product_detail": {
        "kind": "local", "fn": cache.get_product_detail,
        "description": "이미 조회한 상품 하나의 금리 옵션·한도·가입조건 상세가 필요할 때 사용한다. 외부 호출 없이 캐시에서 반환한다.",
        "parameters": {"type": "object", "properties": {
            "product_type": {"type": "string", "enum": ["saving", "deposit"]},
            "fin_co_no": {"type": "string"}, "fin_prdt_cd": {"type": "string"},
            "save_trm": {"type": "integer", "description": "저축 기간(개월)"}},
            "required": ["product_type", "fin_co_no", "fin_prdt_cd"]},
    },
    "search_bank_branches": {
        "kind": "external", "fn": kakao.search_bank_branches,
        "description": "사용자가 지역을 말하고 영업점 방문 상담을 원할 때, 그 지역의 은행 지점을 찾는다. 영업점 가입이 가능한 상품에만 쓴다.",
        "parameters": {"type": "object", "properties": {
            "region": {"type": "string"}, "bank_name": {"type": "string"}},
            "required": ["region", "bank_name"]},
    },
    "check_business_day": {
        "kind": "external", "fn": holiday.check_business_day,
        "description": "사용자가 영업점 방문 희망 날짜를 지정했을 때 그 날이 영업일(평일·비공휴일)인지 확인한다.",
        "parameters": {"type": "object", "properties": {
            "plan_date": {"type": "string", "description": "YYYY-MM-DD"}},
            "required": ["plan_date"]},
    },
}

_NEEDS_SESSION = {"search_saving_products", "get_product_detail"}


def tool_specs() -> list[dict]:
    """LLM(OpenAI function calling)에 넘기는 명세. 실행 함수는 포함하지 않는다."""
    return [{"type": "function", "function": {
        "name": n, "description": t["description"], "parameters": t["parameters"]}}
        for n, t in TOOLS.items()]


def list_tools() -> list[dict]:
    return [{"name": n, "kind": t["kind"], "description": t["description"],
             "parameters": t["parameters"]} for n, t in TOOLS.items()]


def call_tool(name: str, args: dict, session_id: str = "default") -> dict:
    """어떤 경우에도 예외 없이 공통 응답 형식을 반환한다."""
    tool = TOOLS.get(name)
    if tool is None:
        return fail(ToolError.INVALID_INPUT, "REGISTRY", f"알 수 없는 도구입니다: {name}")
    kwargs = dict(args or {})
    if name in _NEEDS_SESSION:
        kwargs["session_id"] = session_id
    try:
        return tool["fn"](**kwargs)
    except TypeError:  # LLM이 잘못된 인자를 넘긴 경우
        return fail(ToolError.INVALID_INPUT, "REGISTRY")
