"""LangGraph 그래프 (설계서 §5.1).

START -> analyze -> clarify -> plan -> execute -> judge -> (replan -> judge)* -> respond -> END
되묻기, Tool이 필요 없는 요청, 치명적 실패는 plan 이후를 건너뛰고 respond로 간다.
"""
import uuid
from functools import lru_cache

from langgraph.graph import END, START, StateGraph

from . import nodes
from .state import AgentState


@lru_cache(maxsize=1)
def build_graph():
    g = StateGraph(AgentState)
    g.add_node("analyze", nodes.analyze)
    g.add_node("clarify", nodes.clarify)
    g.add_node("plan", nodes.plan)
    g.add_node("execute", nodes.execute)
    g.add_node("judge", nodes.judge)
    g.add_node("replan", nodes.replan)
    g.add_node("respond", nodes.respond)

    g.add_edge(START, "analyze")
    g.add_conditional_edges("analyze", nodes.route_after_analyze, {"clarify": "clarify", "respond": "respond"})
    g.add_conditional_edges("clarify", nodes.route_after_clarify, {"plan": "plan", "respond": "respond"})
    g.add_edge("plan", "execute")
    g.add_conditional_edges("execute", nodes.route_after_execute, {"judge": "judge", "respond": "respond"})
    g.add_conditional_edges("judge", nodes.route_after_judge, {"replan": "replan", "respond": "respond"})
    g.add_edge("replan", "judge")  # 재계획은 캐시만 사용해 judge를 다시 돈다
    g.add_edge("respond", END)
    return g.compile()


def run_agent(message: str, session_id: str | None = None) -> dict:
    """한 번의 사용자 요청을 처리하고 최종 상태를 돌려준다."""
    sid = session_id or str(uuid.uuid4())
    return build_graph().invoke({"session_id": sid, "message": message}, {"recursion_limit": 50})


def graph_structure() -> str:
    """명세서 4.2 확인용: 그래프 구조를 Mermaid 텍스트로 출력한다."""
    return build_graph().get_graph().draw_mermaid()
