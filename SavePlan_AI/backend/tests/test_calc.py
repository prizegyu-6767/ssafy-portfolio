from datetime import date

import pytest

from backend.agent.business_day import classify_day, next_business_days
from backend.agent.calc import achievable_goal, calc_maturity, required_monthly
from backend.agent.eligibility import gate


@pytest.mark.parametrize("kw,before,after,total", [
    (dict(product_type="saving", rate_type="S", monthly=500000, rsrv_type="S"), 437500, 370120, 12370120),
    (dict(product_type="saving", rate_type="M", monthly=500000, rsrv_type="S"), 447441, 378530, 12378530),
    (dict(product_type="deposit", rate_type="S", principal=12000000), 840000, 710640, 12710640),
    (dict(product_type="deposit", rate_type="M", principal=12000000), 868786, 734990, 12734990),
])
def test_four_branches_match_design_table(kw, before, after, total):
    r = calc_maturity(intr_rate=3.5, save_trm=24, **kw)
    d = r["data"]
    assert (d["interest_before_tax"], d["interest_after_tax"], d["after_tax_total"]) == (before, after, total)
    assert d["rate_basis"] == "기본금리"


def test_real_product_example():
    r = calc_maturity(product_type="saving", intr_rate=2.4, save_trm=24, rate_type="S",
                      monthly=500000, rsrv_type="S")
    assert r["data"]["after_tax_total"] == 12253800 and r["data"]["interest_before_tax"] == 300000


def test_required_monthly_roundtrip():
    m = required_monthly(12000000, 3.5, 24, "S")
    assert m == 485040
    r = calc_maturity(product_type="saving", intr_rate=3.5, save_trm=24, rate_type="S",
                      monthly=m, rsrv_type="S")
    assert r["data"]["after_tax_total"] == 12000010
    assert required_monthly(20000000, 3.5, 12, "S") == 1640358


def test_achievable_goal():
    assert achievable_goal(500000, 3.5, 24, "S") == 12370120


@pytest.mark.parametrize("rate", [None, "", 0, "0"])
def test_no_rate(rate):
    r = calc_maturity(product_type="saving", intr_rate=rate, save_trm=12, rate_type="S", monthly=1)
    assert r["error"]["code"] == "NO_RATE"


def test_free_rsrv_and_limit_unknown():
    r = calc_maturity(product_type="saving", intr_rate=3, save_trm=12, rate_type="S",
                      monthly=100000, rsrv_type="F")
    assert r["error"]["code"] == "FREE_RSRV"
    ok = calc_maturity(product_type="saving", intr_rate=3, save_trm=12, rate_type="S",
                       monthly=100000, rsrv_type="S", max_limit=None)
    assert ok["ok"] and ok["data"]["limit_verified"] is False  # 제외하지 않고 통과


def test_gate():
    assert gate({"join_deny": "2", "join_way": "영업점"}, False)[0] is False
    ok, reason, warn = gate({"join_deny": "3", "join_way": "영업점", "join_member": "청년만"}, True)
    assert ok and "청년만" in warn
    ok, reason, _ = gate({"join_deny": "1", "join_way": "인터넷,스마트폰"}, True)
    assert not ok and "영업점 방문 가입이 불가" in reason
    assert gate({"join_deny": "1", "join_way": "인터넷"}, False)[0] is True  # 방문 안 하면 통과


def test_business_day():
    assert classify_day(date(2026, 11, 21), {}) == (False, "주말")
    assert classify_day(date(2026, 12, 25), {"20261225": "기독탄신일"}) == (False, "공휴일(기독탄신일)")
    assert classify_day(date(2026, 11, 20), {}) == (True, "영업일")
    alts = next_business_days(date(2026, 12, 25), {"20261225": "기독탄신일"}, 2)
    assert alts == [date(2026, 12, 28), date(2026, 12, 29)]


@pytest.mark.parametrize("goal,rate,trm,rtype", [
    (12_000_000, 3.0, 12, "S"), (12_000_000, 3.5, 24, "S"), (20_000_000, 3.71, 12, "S"),
    (50_000_000, 3.16, 6, "S"), (10_000_000, 2.4, 36, "M"), (7_777_777, 4.1, 18, "M"),
])
def test_required_monthly_always_reaches_goal(goal, rate, trm, rtype):
    """역산한 월 납입액으로 정산하면 반드시 목표 이상, 1원 적으면 목표 미만 (최소값 보장)."""
    m = required_monthly(goal, rate, trm, rtype)
    calc_at = lambda x: calc_maturity(product_type="saving", intr_rate=rate, save_trm=trm,  # noqa: E731
                                      rate_type=rtype, monthly=x, rsrv_type="S")["data"]["after_tax_total"]
    assert calc_at(m) >= goal
    assert calc_at(m - 1) < goal
