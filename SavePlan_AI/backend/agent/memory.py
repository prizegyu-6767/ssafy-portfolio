"""대화 맥락(Memory) 보관과 갱신 (설계서 §5.5, F3010).

보관: 추출된 조건, 선정 상품 요약, 역산 결과, 마지막 제안(날짜·시각·지점), 직전 intent·replan_count
비보관: Tool 원본 JSON, spcl_cnd 전문, 제외 후보 상세, LLM 중간 추론
후속 발화에서 바뀐 조건만 덮어쓰고 나머지는 유지한다.
"""
from copy import deepcopy

CONDITION_KEYS = ("goal_amount", "save_trm", "monthly_capacity", "plan_date",
                  "start_time", "region", "product_type", "wants_visit")

_store: dict[str, dict] = {}


def clear(session_id: str | None = None) -> None:
    if session_id is None:
        _store.clear()
    else:
        _store.pop(session_id, None)


def get(session_id: str) -> dict:
    return deepcopy(_store.get(session_id, {}))


def merge_conditions(prev: dict | None, new: dict | None) -> dict:
    """new에서 값이 있는(None이 아닌) 조건만 prev 위에 덮어쓴다."""
    merged = dict(prev or {})
    for k, v in (new or {}).items():
        if k in CONDITION_KEYS and v is not None:
            merged[k] = v
    return merged


def save(session_id: str, *, conditions: dict, intent: str, replan_count: int,
         selected: list[dict] | None = None, suggestions: dict | None = None,
         last_proposal: dict | None = None) -> None:
    prev = _store.get(session_id, {})
    _store[session_id] = {
        "conditions": deepcopy(conditions),
        "intent": intent,
        "replan_count": replan_count,
        "selected": deepcopy(selected) if selected is not None else prev.get("selected", []),
        "suggestions": deepcopy(suggestions) if suggestions else prev.get("suggestions", {}),
        "last_proposal": deepcopy(last_proposal) if last_proposal else prev.get("last_proposal", {}),
    }
