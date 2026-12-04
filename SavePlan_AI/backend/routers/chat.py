"""POST /api/chat — 대화 요청 (F3017)."""
from fastapi import APIRouter

from ..agent.graph import run_agent
from ..events.bus import bus
from .models import ChatRequest, Envelope

router = APIRouter(prefix="/api", tags=["chat"])


def _steps(events: list[dict]) -> list[dict]:
    """화면의 실행 과정 타임라인에 쓸 단계 목록 (seq 순)."""
    out = []
    for e in events:
        p = e["payload"]
        if e["type"] == "NODE_EXIT":
            out.append({"seq": e["seq"], "kind": "node", "node": e["node"], "elapsed_ms": e["elapsed_ms"]})
        elif e["type"] == "REPLAN":
            out.append({"seq": e["seq"], "kind": "replan", "node": e["node"],
                        "attempt": p.get("attempt"), "strategy": p.get("strategy")})
        elif e["type"] == "LLM_DECISION":
            out.append({"seq": e["seq"], "kind": "decision", "node": e["node"],
                        "decision": p.get("decision"), "reason": p.get("reason")})
        elif e["type"] == "ERROR":
            out.append({"seq": e["seq"], "kind": "error", "node": e["node"], "code": p.get("code")})
    return out


def _tool_calls(events: list[dict]) -> list[dict]:
    calls, pending = [], {}
    for e in events:
        p = e["payload"]
        if e["type"] == "TOOL_CALL":
            pending[(e["node"], p["tool"])] = {"seq": e["seq"], "tool": p["tool"], "node": e["node"],
                                               "args": p.get("args")}
        elif e["type"] == "TOOL_RESULT":
            item = pending.pop((e["node"], p["tool"]), {"seq": e["seq"], "tool": p["tool"], "node": e["node"]})
            item.update({"ok": p.get("ok"), "error_code": p.get("error_code"),
                         "result_count": p.get("result_count"), "cached": p.get("cached"),
                         "elapsed_ms": e["elapsed_ms"]})
            calls.append(item)
    return calls


@router.post("/chat", response_model=Envelope)
def chat(req: ChatRequest):
    events: list[dict] = []
    collector = events.append
    bus.subscribe(collector)  # 이 요청의 이벤트를 화면용으로 모은다 (메인 Agent는 구독자를 모른다)
    try:
        state = run_agent(req.message, req.session_id)
    finally:
        try:
            bus._subscribers.remove(collector)
        except ValueError:
            pass
    mine = [e for e in events if e["session_id"] == req.session_id]
    c = state.get("conditions", {})
    return {"ok": True, "data": {
        "reply": state["final_reply"],
        "intent": state.get("intent"),
        "conditions": c,
        "steps": _steps(mine),
        "tool_calls": _tool_calls(mine),
        "replan_count": state.get("replan_count", 0),
        "replan_trace": state.get("replan_trace", []),
        "candidates": state.get("candidates", []),
        "alternatives": state.get("alternatives", []),
        "excluded": state.get("excluded", []),
        "excluded_counts": state.get("excluded_counts", {}),
        "tool_failures": state.get("tool_failures", []),
        "dcls_month": state.get("dcls_month"),
        "business_day": state.get("tool_results", {}).get("check_business_day"),
    }}
