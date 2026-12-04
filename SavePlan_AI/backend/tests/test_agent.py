from datetime import date, timedelta

import pytest

from backend.agent import llm, memory
from backend.agent.graph import graph_structure, run_agent
from backend.events.bus import bus

NOT_ADVICE = "전문가의 조언을 대신하지"
FUTURE = (date.today() + timedelta(days=10)).isoformat()


@pytest.fixture(autouse=True)
def _reset(monkeypatch, tmp_path):
    memory.clear()
    bus.unsubscribe_all()
    monkeypatch.setenv("SAVEPLAN_DB", str(tmp_path / "a.db"))
    yield
    bus.unsubscribe_all()


def fake_analysis(**kw):
    base = {"intent": "plan", "intent_reason": "테스트", "goal_amount": None, "save_trm": None,
            "monthly_capacity": None, "product_type": None, "region": None, "plan_date": None,
            "start_time": None, "wants_visit": None}
    base.update(kw)
    return lambda message, previous=None: dict(base)


def collect():
    events = []
    bus.subscribe(events.append)
    return events


def test_graph_has_required_nodes():
    mermaid = graph_structure()
    for n in ("analyze", "clarify", "plan", "execute", "judge", "replan", "respond"):
        assert n in mermaid


def test_one_shot_success_with_branch_and_events(monkeypatch, fake_http):
    monkeypatch.setattr(llm, "analyze", fake_analysis(
        goal_amount=12_000_000, save_trm=24, monthly_capacity=500_000, region="판교",
        plan_date=FUTURE, start_time="14:00", wants_visit=True))
    events = collect()
    st = run_agent("2년 안에 1200만원, 월 50만, 판교에서 상담", "s-ok")
    assert st["replan_count"] == 0
    top = st["candidates"][0]
    assert top["kor_co_nm"] == "우리은행" and top["after_tax_total"] == 12_253_800
    assert top["intr_rate"] == 2.4 and top["branch"]["phone_label"] == "대표번호"
    # 영업점 가입 불가 상품(넷적금)은 제외되고 지점이 붙지 않는다
    assert all(c["kor_co_nm"] != "넷은행" for c in st["candidates"])
    assert st["excluded"] and st["excluded"][0]["reason_code"] == "GATE"
    reply = st["final_reply"]
    assert NOT_ADVICE in reply and "202610" in reply and "기본금리" in reply and "세후" in reply
    assert "1.우리은행 입출식 계좌" in reply          # spcl_cnd 원문
    assert "자유적립식" in reply and "한도 미공시" in reply
    types = [(e["type"], e["node"]) for e in events]
    assert ("LLM_DECISION", "analyze") in types
    nodes_in_order = [n for t, n in types if t == "NODE_ENTER"]
    assert nodes_in_order == ["analyze", "clarify", "plan", "execute", "judge", "respond"]
    tools = [e["payload"]["tool"] for e in events if e["type"] == "TOOL_CALL"]
    assert tools[0] == "search_saving_products" and "check_business_day" in tools and "search_bank_branches" in tools
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))


def test_replan_uses_cache_only_and_stops_at_cap(monkeypatch, fake_http):
    monkeypatch.setattr(llm, "analyze", fake_analysis(
        goal_amount=20_000_000, save_trm=12, monthly_capacity=500_000))
    events = collect()
    st = run_agent("1년에 2000만원, 월 50만", "s-cap")
    assert st["candidates"] == [] and st["replan_count"] == 3
    assert len(st["replan_trace"]) == 3 and "기간 확장" in st["replan_trace"][0]
    assert fake_http["fss"] == 1                      # 재계획 중 외부 재호출 0회
    assert st["suggestions"]["required_monthly"]["amount"] > 500_000
    assert st["suggestions"]["achievable_goal"]["amount"] < 20_000_000
    assert "재계획 상한(3회)" in st["final_reply"] and NOT_ADVICE in st["final_reply"]
    assert "원금 600만원" in st["final_reply"]          # 불가능한 이유를 숫자로 먼저 보여준다
    assert st["suggestions"]["extended"]["trm"] == 24   # 기간을 늘린 경우도 계산
    # 12개월 상품(넷적금)의 월 한도는 100만원인데 필요 월 납입액은 약 164만원 -> 한도 초과로 조정안 카드 없음
    assert st["alternatives"] == [] and "[조정안 1]" in st["final_reply"]
    assert sum(1 for e in events if e["type"] == "REPLAN") == 3


def test_replan_offers_real_alternative_within_limit(monkeypatch, fake_http):
    # 월 40만원 x 12개월로 1,200만원: 24개월로 늘려도 부족 -> 2차에서 월 약 98만원(한도 100만원 이내) 조정안
    monkeypatch.setattr(llm, "analyze", fake_analysis(
        goal_amount=12_000_000, save_trm=12, monthly_capacity=400_000))
    events = collect()
    st = run_agent("1년에 1200만원, 월 40만원", "s-alt")
    assert st["candidates"] == [] and st["replan_count"] == 3
    alt = st["alternatives"][0]
    assert alt["fin_prdt_nm"] == "넷적금" and 400_000 < alt["monthly"] <= 1_000_000
    assert alt["after_tax_total"] >= 12_000_000
    assert "🔧 조정안" in st["final_reply"] and fake_http["fss"] == 1
    assert sum(1 for e in events if e["type"] == "REPLAN") == 3


def test_no_replan_when_candidates_exist(monkeypatch, fake_http):
    monkeypatch.setattr(llm, "analyze", fake_analysis(goal_amount=1_000_000, save_trm=24, monthly_capacity=500_000))
    st = run_agent("x", "s-no-replan")
    assert st["candidates"] and st["replan_count"] == 0


def test_clarify_before_any_tool_call(monkeypatch, fake_http):
    monkeypatch.setattr(llm, "analyze", fake_analysis(goal_amount=10_000_000))
    st = run_agent("1000만원 모으고 싶어", "s-ask")
    assert st["needs_clarification"] == ["save_trm", "monthly_capacity"]
    assert fake_http == {"fss": 0, "kakao": 0, "holiday": 0, "kakao_json": None}
    assert st["conditions"].get("save_trm") is None and st["conditions"].get("monthly_capacity") is None
    assert "저축 기간" in st["final_reply"] and NOT_ADVICE in st["final_reply"]


def test_toolless_question_skips_plan(monkeypatch, fake_http):
    monkeypatch.setattr(llm, "analyze", fake_analysis(intent="fact"))
    monkeypatch.setattr(llm, "answer_general", lambda m: "적금은 매달 넣고 예금은 한 번에 넣습니다.")
    events = collect()
    st = run_agent("적금이랑 예금이 뭐가 달라?", "s-fact")
    assert "plan" not in [e["node"] for e in events if e["type"] == "NODE_ENTER"]
    assert not any(e["type"] == "TOOL_CALL" for e in events)
    assert fake_http["fss"] == 0 and NOT_ADVICE in st["final_reply"]
    assert "조회한 결과" not in st["final_reply"]   # 조회하지 않았으므로 조회 문구를 붙이지 않는다


def test_api_key_missing_replies_without_replan(monkeypatch, fake_http):
    monkeypatch.delenv("FSS_API_KEY")
    monkeypatch.setattr(llm, "analyze", fake_analysis(goal_amount=1, save_trm=12, monthly_capacity=1))
    st = run_agent("x", "s-key")
    assert st["replan_count"] == 0 and "서비스 설정이 완료되지 않았습니다" in st["final_reply"]
    assert NOT_ADVICE in st["final_reply"]


def test_one_tool_failure_does_not_stop_the_flow(monkeypatch, fake_http):
    fake_http["kakao_json"] = {"documents": [], "meta": {}}
    monkeypatch.setattr(llm, "analyze", fake_analysis(
        goal_amount=12_000_000, save_trm=24, monthly_capacity=500_000, region="울릉도", wants_visit=True))
    st = run_agent("울릉도 수협", "s-fail")
    assert st["candidates"] and st["candidates"][0]["branch_code"] == "NO_RESULT"
    assert "영업점을 찾지 못했습니다" in st["final_reply"]
    assert any(f["tool"] == "search_bank_branches" for f in st["tool_failures"])


def test_followup_changes_only_region(monkeypatch, fake_http):
    monkeypatch.setattr(llm, "analyze", fake_analysis(
        goal_amount=12_000_000, save_trm=24, monthly_capacity=500_000, region="강남", wants_visit=True))
    run_agent("2년 1200만원 월 50만 강남", "s-mem")
    assert fake_http["fss"] == 1 and fake_http["kakao"] == 1
    monkeypatch.setattr(llm, "analyze", fake_analysis(intent="modify", region="판교"))
    st = run_agent("지역만 판교로", "s-mem")
    c = st["conditions"]
    assert (c["goal_amount"], c["save_trm"], c["monthly_capacity"], c["region"]) == (12_000_000, 24, 500_000, "판교")
    assert fake_http["fss"] == 1 and fake_http["kakao"] == 2   # 금감원은 캐시, 카카오만 재호출
    saved = memory.get("s-mem")
    assert "optionList" not in str(saved) and "baseList" not in str(saved)
    assert "spcl_cnd" not in str(saved)


def test_derives_missing_condition(monkeypatch, fake_http):
    monkeypatch.setattr(llm, "analyze", fake_analysis(goal_amount=12_000_000, save_trm=24))
    st = run_agent("2년 1200만원", "s-derive")
    assert st["mode"] == "required_monthly" and st["candidates"][0]["monthly"] > 480_000
    assert "필요한 월 납입액" in st["final_reply"]


def test_llm_failure_asks_user(monkeypatch, fake_http):
    def boom(m, p=None):
        raise RuntimeError("down")
    monkeypatch.setattr(llm, "analyze", boom)
    st = run_agent("안녕", "s-llm")
    assert fake_http["fss"] == 0 and NOT_ADVICE in st["final_reply"] and "Traceback" not in st["final_reply"]


def test_agent_works_without_logging_subscriber(monkeypatch, fake_http):
    bus.unsubscribe_all()
    monkeypatch.setattr(llm, "analyze", fake_analysis(goal_amount=1_000_000, save_trm=24, monthly_capacity=500_000))
    assert run_agent("x", "s-nolog")["candidates"]


def test_no_period_and_no_candidates_still_gives_guidance(monkeypatch, fake_http):
    monkeypatch.setattr(llm, "analyze", fake_analysis(goal_amount=20_000_000, monthly_capacity=500_000))
    st = run_agent("2000만원, 월 50만원", "s-minterm")
    assert st["mode"] == "min_term" and st["candidates"] == []
    assert st["suggestions"]["required_monthly"]["amount"] > 500_000
    assert st["suggestions"]["achievable_goal"]["amount"] < 20_000_000
    assert "가장 긴 기간으로도" in st["final_reply"] and "조정할 수 있는지" in st["final_reply"]
