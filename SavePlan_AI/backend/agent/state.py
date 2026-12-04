"""AgentState (설계서 §5.2).

Tool 원본 JSON(baseList/optionList)은 여기에 넣지 않는다. 요약만 담는다 (규칙 19).
전체 상품 데이터는 tools/cache.py의 세션 캐시에만 있다.
"""
from typing import Any, Literal, TypedDict


class Conditions(TypedDict, total=False):
    # 기준 조건
    goal_amount: int | None
    save_trm: int | None
    plan_date: str | None       # YYYY-MM-DD
    start_time: str | None      # HH:MM
    # 선호 조건
    product_type: Literal["saving", "deposit"]
    region: str | None
    wants_visit: bool
    # 제약 조건
    monthly_capacity: int | None


class AgentState(TypedDict, total=False):
    session_id: str
    message: str
    intent: Literal["plan", "fact", "confirm", "modify", "chitchat"]
    intent_reason: str
    conditions: Conditions
    plan_steps: list[dict]
    tool_results: dict[str, Any]       # Tool 이름 -> 요약
    tool_failures: list[dict]          # {tool, code, message} 실패해도 진행
    candidates: list[dict]
    excluded: list[dict]               # {product, reason_code, reason}
    excluded_counts: dict[str, int]
    replan_count: int                  # 상한 3
    replan_trace: list[str]
    extend_terms: bool                 # 재계획 1차: 기간 확장 중
    suggestions: dict[str, Any]        # 재계획 2·3차 역산 결과
    alternatives: list[dict]           # 재계획 2차 조정안(월 납입액을 올리면 달성되는 실제 상품)
    needs_clarification: list[str]
    dcls_month: str | None
    mode: str                          # judge가 쓴 계산 모드
    fatal: bool                        # 더 진행할 수 없음(키 누락 등) -> 바로 respond
    analysis_failed: bool              # LLM 조건 추출 실패
    final_reply: str
