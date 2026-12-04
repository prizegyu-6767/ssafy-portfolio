from datetime import date

from backend.agent.llm import fix_weekday

TODAY = date(2026, 11, 18)  # 수요일


def test_wrong_weekday_is_corrected_to_next_friday():
    assert fix_weekday("판교에서 금요일 오후에 상담", "2026-11-25", TODAY) == "2026-11-20"


def test_correct_weekday_is_kept():
    assert fix_weekday("금요일에 갈래", "2026-11-20", TODAY) == "2026-11-20"


def test_no_weekday_word_means_no_change():
    assert fix_weekday("11월 25일에 갈래", "2026-11-25", TODAY) == "2026-11-25"
    assert fix_weekday("금요일", None, TODAY) is None


# ---------------- LLM 추출 보완 (발화에 명시된 값만) ----------------
from backend.agent.llm import parse_conditions, supplement_from_text  # noqa: E402


def test_parse_period_amounts():
    p = parse_conditions("1년에 2,000만원 모으고 싶은데 월 50만원만 낼 수 있어")
    assert p == {"save_trm": 12, "monthly_capacity": 500_000, "goal_amount": 20_000_000}
    p = parse_conditions("2년 안에 1,200만원 모으고 싶어. 월 50만원까지 가능해")
    assert p == {"save_trm": 24, "monthly_capacity": 500_000, "goal_amount": 12_000_000}
    assert parse_conditions("18개월 동안 1억 모을래")["save_trm"] == 18
    assert parse_conditions("18개월 동안 1억 모을래")["goal_amount"] == 100_000_000


def test_parse_does_not_invent():
    assert parse_conditions("1,000만원 모으고 싶어") == {"goal_amount": 10_000_000}  # 기간·월 여력 없음
    assert "save_trm" not in parse_conditions("2026년 11월 25일에 갈래")         # 연도는 기간이 아니다
    assert parse_conditions("적금이랑 예금이 뭐가 달라?") == {}


def test_supplement_only_fills_missing():
    out = supplement_from_text("1년에 2,000만원, 월 50만원", {"save_trm": None, "goal_amount": 30_000_000,
                                                          "monthly_capacity": None})
    assert out["save_trm"] == 12 and out["monthly_capacity"] == 500_000
    assert out["goal_amount"] == 30_000_000  # LLM이 이미 준 값은 덮어쓰지 않는다
