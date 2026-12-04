"""세후 만기수령액 계산과 역산 (설계서 §3.3, F3008).

절대 규칙: intr_rate(기본금리)만 쓴다. intr_rate2(최고우대)는 계산에 넣지 않는다.
API 금리는 퍼센트 숫자(3.5)이므로 반드시 /100 한다. 계산은 Decimal.
"""
from decimal import ROUND_DOWN, ROUND_UP, Decimal

TAX = Decimal("0.154")  # 이자소득세 14% + 지방소득세 1.4%


def _after_tax(interest: Decimal) -> Decimal:
    net = interest * (Decimal(1) - TAX)
    return (net / 10).quantize(Decimal("1"), rounding=ROUND_DOWN) * 10  # 10원 단위 절사 근사


def _err(code: str, message: str) -> dict:
    return {"ok": False, "error": {"code": code, "message": message}}


def calc_maturity(*, product_type, intr_rate, save_trm, rate_type,
                  monthly=None, principal=None, rsrv_type=None, max_limit=None) -> dict:
    """product_type 'deposit'|'saving', rate_type 'S'(단리)|'M'(월복리)."""
    if intr_rate in (None, "", 0, "0", 0.0):
        return _err("NO_RATE", "금리가 공시되지 않아 계산에서 제외했습니다.")
    if product_type == "saving" and str(rsrv_type) == "F":
        return _err("FREE_RSRV", "자유적립식 상품이라 정액 기준으로 계산하지 않았습니다.")

    r = Decimal(str(intr_rate)) / Decimal(100)
    n = int(save_trm)
    i = r / Decimal(12)

    if product_type == "deposit":
        p = Decimal(str(principal))
        if rate_type == "S":
            interest = p * r * Decimal(n) / Decimal(12)
        else:
            interest = p * ((Decimal(1) + i) ** n) - p
        total_principal = p
    else:
        m = Decimal(str(monthly))
        total_principal = m * n
        if rate_type == "S":
            interest = m * i * Decimal(n * (n + 1)) / Decimal(2)
        else:  # 회차별 거치기간 누적 (1회차 n개월 ... n회차 1개월)
            bal = Decimal(0)
            for _ in range(n):
                bal = (bal + m) * (Decimal(1) + i)
            interest = bal - total_principal

    net = _after_tax(interest)
    return {"ok": True, "data": {
        "principal": int(total_principal),
        "interest_before_tax": int(interest.quantize(Decimal("1"), rounding=ROUND_DOWN)),
        "interest_after_tax": int(net),
        "after_tax_total": int(total_principal + net),
        "rate_basis": "기본금리",
        "limit_verified": max_limit not in (None, "", "0"),
        "tax_note": "일반과세 15.4% 적용, 10원 단위 절사 근사치",
    }}


def _factor(intr_rate, save_trm, rate_type) -> Decimal:
    r = Decimal(str(intr_rate)) / Decimal(100)
    n = int(save_trm)
    i = r / Decimal(12)
    if rate_type == "S":
        return Decimal(n) + i * Decimal(n * (n + 1)) / Decimal(2) * (Decimal(1) - TAX)
    bal = Decimal(0)
    for _ in range(n):
        bal = (bal + Decimal(1)) * (Decimal(1) + i)
    return Decimal(n) + (bal - Decimal(n)) * (Decimal(1) - TAX)


def required_monthly(goal, intr_rate, save_trm, rate_type) -> int:
    """역산: 목표 금액(세후)을 달성하는 최소 월 납입액 (원, 올림).

    공식으로 구한 값은 세후 이자 10원 절사 때문에 정산하면 목표에 몇 원 모자랄 수 있다
    (실측: 3.0%·12개월·1,200만원 -> 11,999,998원). 정산으로 다시 확인해 목표 이상이 될 때까지 1원씩 올린다.
    """
    m = int((Decimal(str(goal)) / _factor(intr_rate, save_trm, rate_type))
            .quantize(Decimal("1"), rounding=ROUND_UP))
    for _ in range(1000):  # 절사 오차는 수십 원 이내이므로 몇 번이면 끝난다
        r = calc_maturity(product_type="saving", intr_rate=intr_rate, save_trm=save_trm,
                          rate_type=rate_type, monthly=m, rsrv_type="S")
        if not r["ok"] or r["data"]["after_tax_total"] >= int(goal):
            break
        m += 1
    return m


def achievable_goal(monthly, intr_rate, save_trm, rate_type) -> int:
    """역산: 현 여력·기간으로 달성 가능한 세후 만기수령액."""
    res = calc_maturity(product_type="saving", intr_rate=intr_rate, save_trm=save_trm,
                        rate_type=rate_type, monthly=monthly, rsrv_type="S")
    return res["data"]["after_tax_total"] if res["ok"] else 0
