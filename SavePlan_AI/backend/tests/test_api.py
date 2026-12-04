import pytest
from fastapi.testclient import TestClient

import sqlite3

from backend.agent import calc, llm, memory
from backend.db import repository
from backend.routers import plans as plans_router
from backend.agent.logging_agent import LoggingAgent
from backend.events.bus import bus
from backend.main import app

client = TestClient(app, raise_server_exceptions=False)

PLAN = {"goal_amount": 12000000, "save_trm": 24, "monthly_amount": 500000, "fin_co_no": "0010001",
        "fin_prdt_cd": "WR0001F", "bank_name": "우리은행", "product_name": "우리SUPER주거래적금",
        "applied_intr_rate": 2.4, "max_intr_rate": 3.8, "rate_type": "S", "rsrv_type": "S",
        "dcls_month": "202610", "join_way": "영업점,인터넷", "expected_after_tax_total": 12253800,
        "plan_date": "2026-11-23", "start_time": "14:00", "end_time": "15:00", "region": "판교"}


@pytest.fixture(autouse=True)
def _db(tmp_path, monkeypatch):
    monkeypatch.setenv("SAVEPLAN_DB", str(tmp_path / "api.db"))
    memory.clear()
    bus.unsubscribe_all()
    bus.subscribe(LoggingAgent())  # 다른 테스트가 구독을 지웠을 수 있으므로 다시 연결


def test_plan_crud_and_conflict_warning():
    r = client.post("/api/plans", json=PLAN)
    assert r.status_code == 200 and r.json()["data"]["conflict_warning"] is None
    pid = r.json()["data"]["plan_id"]
    # 같은 날짜·겹치는 시간 -> 저장은 되고 경고가 함께 온다
    r2 = client.post("/api/plans", json={**PLAN, "start_time": "14:30", "end_time": "15:30"})
    assert r2.status_code == 200
    w = r2.json()["data"]["conflict_warning"]
    assert w and w["conflicts"][0]["plan_id"] == pid
    assert len(client.get("/api/plans").json()["data"]["plans"]) == 2
    got = client.get(f"/api/plans/{pid}").json()["data"]["plan"]
    assert got["created_at"] and got["dcls_month"] == "202610"
    # 수정: 겹침이 사라지면 경고도 사라진다
    u = client.put(f"/api/plans/{pid}", json={"start_time": "09:00", "end_time": "10:00", "monthly_amount": 600000})
    assert u.json()["data"]["plan"]["monthly_amount"] == 600000 and u.json()["data"]["conflict_warning"] is None
    assert client.delete(f"/api/plans/{pid}").json() == {"ok": True, "data": None, "error": None}
    assert client.get(f"/api/plans/{pid}").status_code == 404
    assert len(client.get("/api/plans").json()["data"]["plans"]) == 1


def test_plan_requires_date_and_weekend_warning():
    bad = {k: v for k, v in PLAN.items() if k != "plan_date"}
    r = client.post("/api/plans", json=bad)
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_INPUT"
    r = client.post("/api/plans", json={**PLAN, "plan_date": "2026-11-21"})  # 토요일
    assert "주말" in r.json()["data"]["business_day_warning"]["message"]


def test_logs_are_read_and_delete_only():
    log_methods = {m for p, v in client.get("/openapi.json").json()["paths"].items()
                   if p.startswith("/api/logs") for m in v}
    assert log_methods == {"get", "delete"}  # PUT/PATCH 라우트가 존재하지 않는다
    assert client.put("/api/logs/x", json={}).status_code == 405
    assert client.patch("/api/logs/x", json={}).status_code == 405
    assert client.get("/api/logs/nonexistent").status_code == 404
    assert client.delete("/api/logs/nonexistent").json()["ok"] is True


def test_chat_returns_steps_and_logs_saved(monkeypatch):
    monkeypatch.setattr(llm, "answer_general", lambda m: "설명입니다.")
    monkeypatch.setattr(llm, "analyze", lambda m, p=None: {"intent": "fact", "intent_reason": "개념 질문"})
    r = client.post("/api/chat", json={"session_id": "api-1", "message": "적금이 뭐야"})
    d = r.json()["data"]
    assert r.status_code == 200 and "전문가의 조언을 대신하지" in d["reply"]
    assert d["tool_calls"] == [] and any(s["kind"] == "decision" for s in d["steps"])
    ev = client.get("/api/logs/api-1").json()["data"]["events"]
    assert [e["seq"] for e in ev] == sorted(e["seq"] for e in ev) and ev[0]["type"] == "NODE_ENTER"
    assert any(s["session_id"] == "api-1" for s in client.get("/api/logs").json()["data"]["sessions"])
    assert client.delete("/api/logs/api-1").status_code == 200
    assert client.get("/api/logs/api-1").status_code == 404


def test_chat_validation_and_no_traceback():
    r = client.post("/api/chat", json={"session_id": "", "message": ""})
    assert r.status_code == 422 and "Traceback" not in r.text


def test_internal_error_hides_details(monkeypatch):
    import backend.routers.chat as chat_router

    def boom(*a, **k):
        raise RuntimeError("secret-internal-detail")
    monkeypatch.setattr(chat_router, "run_agent", boom)
    r = client.post("/api/chat", json={"session_id": "e", "message": "hi"})
    assert r.status_code == 500 and r.json()["ok"] is False
    assert "secret-internal-detail" not in r.text and "Traceback" not in r.text


def test_openapi_lists_expected_routes():
    paths = client.get("/openapi.json").json()["paths"]
    assert "post" in paths["/api/chat"] and {"get", "post"} <= set(paths["/api/plans"])
    assert {"get", "put", "delete"} <= set(paths["/api/plans/{plan_id}"])
    assert set(paths["/api/logs/{session_id}"]) == {"get", "delete"} and set(paths["/api/logs"]) == {"get"}


def test_plan_update_recalculates_after_tax_total():
    """월 납입액을 바꾸면 예상 세후 수령액도 같은 계산식으로 다시 계산된다 (F3016)."""
    pid = client.post("/api/plans", json=PLAN).json()["data"]["plan_id"]
    # 시간만 바꾸면 수령액은 그대로
    u = client.put(f"/api/plans/{pid}", json={"start_time": "16:00", "end_time": "17:00"})
    assert u.json()["data"]["plan"]["expected_after_tax_total"] == PLAN["expected_after_tax_total"]
    # 월 납입액을 바꾸면 다시 계산 (2.4% 단리 24개월, 월 60만원 -> 원금 1,440만 + 세후이자 약 304,560)
    u = client.put(f"/api/plans/{pid}", json={"monthly_amount": 600000})
    got = u.json()["data"]["plan"]
    want = calc.calc_maturity(product_type="saving", intr_rate=2.4, save_trm=24, rate_type="S",
                              monthly=600000, rsrv_type="S")["data"]["after_tax_total"]
    assert got["monthly_amount"] == 600000 and got["expected_after_tax_total"] == want == 14704560
    # 클라이언트가 수령액을 직접 보내도 반영되지 않는다 (서버 계산값만 저장)
    u = client.put(f"/api/plans/{pid}", json={"expected_after_tax_total": 1})
    assert client.get(f"/api/plans/{pid}").json()["data"]["plan"]["expected_after_tax_total"] == want


def test_plan_does_not_store_kakao_branch_info():
    """카카오 지점 정보(이름·주소·전화·URL)를 보내도 저장하지 않고, 사용자가 말한 지역만 저장한다."""
    pid = client.post("/api/plans", json={**PLAN, "branch_name": "우리은행 판교점", "branch_address": "판교역로 1",
                                          "branch_phone": "1588-5000", "branch_url": "http://place.map.kakao.com/1"}
                      ).json()["data"]["plan_id"]
    got = client.get(f"/api/plans/{pid}").json()["data"]["plan"]
    assert got["region"] == "판교" and not any(k.startswith("branch_") for k in got)


def test_plan_branches_are_looked_up_live_and_not_saved(monkeypatch):
    calls = []
    branch = {"place_name": "우리은행 판교점", "road_address_name": "판교역로 1", "phone": "1588-5000",
              "phone_label": "대표번호", "place_url": "u", "x": "1", "y": "2"}
    monkeypatch.setattr(plans_router, "call_tool",
                        lambda name, args: calls.append(args) or {"ok": True, "data": {"branches": [branch]}, "meta": {}})
    pid = client.post("/api/plans", json=PLAN).json()["data"]["plan_id"]
    r = client.get(f"/api/plans/{pid}/branches").json()
    assert r["ok"] and r["data"]["branches"][0]["place_name"] == "우리은행 판교점"
    assert calls == [{"region": "판교", "bank_name": "우리은행"}]
    client.get(f"/api/plans/{pid}/branches")
    assert len(calls) == 2  # 매번 실시간 조회
    assert "우리은행 판교점" not in str(client.get(f"/api/plans/{pid}").json())  # DB에는 남지 않는다
    # 영업점 가입이 안 되는 상품, 지역이 없는 계획은 조회하지 않는다
    pid2 = client.post("/api/plans", json={**PLAN, "join_way": "인터넷,스마트폰"}).json()["data"]["plan_id"]
    pid3 = client.post("/api/plans", json={**PLAN, "region": None}).json()["data"]["plan_id"]
    assert client.get(f"/api/plans/{pid2}/branches").json()["ok"] is False
    assert client.get(f"/api/plans/{pid3}/branches").json()["ok"] is False and len(calls) == 2


def test_old_db_kakao_columns_are_removed(tmp_path, monkeypatch):
    """예전 버전 DB에 저장돼 있던 카카오 지점 정보는 서버가 뜰 때 지워지고 region 열이 생긴다."""
    db = tmp_path / "old.db"
    monkeypatch.setenv("SAVEPLAN_DB", str(db))
    with sqlite3.connect(db) as c:
        c.execute("""CREATE TABLE plans (plan_id INTEGER PRIMARY KEY AUTOINCREMENT, goal_amount INTEGER NOT NULL,
            save_trm INTEGER NOT NULL, monthly_amount INTEGER NOT NULL, fin_co_no TEXT NOT NULL,
            fin_prdt_cd TEXT NOT NULL, bank_name TEXT NOT NULL, product_name TEXT NOT NULL,
            applied_intr_rate REAL NOT NULL, max_intr_rate REAL, rate_type TEXT NOT NULL, rsrv_type TEXT,
            dcls_month TEXT NOT NULL, join_way TEXT, expected_after_tax_total INTEGER NOT NULL,
            plan_date TEXT NOT NULL, start_time TEXT, end_time TEXT, branch_name TEXT, branch_address TEXT,
            branch_phone TEXT, branch_url TEXT, created_at TEXT NOT NULL, updated_at TEXT)""")
        c.execute("""INSERT INTO plans (goal_amount, save_trm, monthly_amount, fin_co_no, fin_prdt_cd, bank_name,
            product_name, applied_intr_rate, rate_type, dcls_month, expected_after_tax_total, plan_date,
            branch_name, branch_address, branch_phone, branch_url, created_at)
            VALUES (1,24,1,'a','b','수협은행','p',3.0,'S','202610',1,'2026-11-21','판교역지점','주소','031','url','t')""")
    repository.init_db()
    p = repository.list_plans()[0]
    assert "region" in p and not any(p.get(k) for k in repository.OLD_KAKAO_COLUMNS)
    assert p["bank_name"] == "수협은행"  # 다른 값은 그대로
