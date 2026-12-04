"""LLM 호출 (SSAFY GMS, OpenAI 호환). 조건 추출·의도 분류와 일반 질문 답변에만 쓴다.

숫자 계산·상품 정보·응답 조립은 LLM이 하지 않는다. 호출하는 곳에서 이 모듈의 함수를
통해서만 접근하므로 테스트에서는 analyze / answer_general을 교체한다.
"""
import os
import re
from datetime import date, timedelta
from typing import Literal, Optional

from pydantic import BaseModel, Field

WEEKDAYS = "월화수목금토일"


class Analysis(BaseModel):
    intent: Literal["plan", "fact", "confirm", "modify", "chitchat"] = Field(
        "plan", description="plan=저축 계획/상품 조회, modify=이전 조건 일부 변경, "
        "fact=금융 개념·용어 질문, confirm=계획 확정/저장 요청, chitchat=인사·사용법")
    intent_reason: str = Field("", description="그렇게 분류한 이유 한 문장")
    goal_amount: Optional[int] = Field(None, description="목표 금액(원). 1,200만원=12000000")
    save_trm: Optional[int] = Field(None, description="저축 기간(개월). 2년=24")
    monthly_capacity: Optional[int] = Field(None, description="월 납입 여력(원)")
    product_type: Optional[Literal["saving", "deposit"]] = Field(None, description="적금=saving, 정기예금=deposit")
    region: Optional[str] = Field(None, description="방문 희망 지역")
    plan_date: Optional[str] = Field(None, description="방문 희망 날짜 YYYY-MM-DD")
    start_time: Optional[str] = Field(None, description="방문 희망 시각 HH:MM(24시간)")
    wants_visit: Optional[bool] = Field(None, description="영업점 방문 상담을 원하면 true")


def _calendar(today: date, days: int = 21) -> str:
    return ", ".join(f"{(today + timedelta(i)).isoformat()}({WEEKDAYS[(today + timedelta(i)).weekday()]})"
                     for i in range(days))


def fix_weekday(message: str, plan_date: str | None, today: date | None = None) -> str | None:
    """발화에 'X요일'이 있는데 LLM이 준 날짜의 요일이 다르면, 오늘 이후 가장 가까운 X요일로 바로잡는다."""
    today = today or date.today()
    m = re.search(r"([월화수목금토일])요일", message or "")
    if not m or not plan_date:
        return plan_date
    try:
        d = date.fromisoformat(plan_date)
    except ValueError:
        return plan_date
    want = WEEKDAYS.index(m.group(1))
    if d.weekday() == want and d >= today:
        return plan_date
    nxt = today + timedelta((want - today.weekday()) % 7 or 7)  # 오늘이 그 요일이면 다음 주
    if "다음주" in message.replace(" ", ""):
        nxt += timedelta(7) if (nxt - today).days < 7 - today.weekday() else timedelta(0)
    return nxt.isoformat()


def _system_prompt(previous: dict | None) -> str:
    today = date.today()
    prev = {k: v for k, v in (previous or {}).items() if v is not None}
    return (
        f"너는 목표 금액 저축 플래너의 요청 분석기다. 오늘은 {today.isoformat()}({WEEKDAYS[today.weekday()]}요일)이다.\n"
        f"앞으로의 날짜와 요일: {_calendar(today)}\n"
        "사용자 발화에서 조건을 뽑아라. 발화에 없는 조건은 절대 추측하거나 채우지 말고 null로 둔다.\n"
        "금액은 원 단위 정수, 기간은 개월 수, 날짜는 오늘 이후의 YYYY-MM-DD, 시각은 HH:MM이다.\n"
        "기간 예: '1년에'·'1년 안에'·'1년 동안' → save_trm=12, '2년' → 24, '6개월' → 6.\n"
        "금액 예: '월 50만원'은 monthly_capacity=500000, '2,000만원 모으고'는 goal_amount=20000000.\n"
        "'금요일' 같은 요일은 오늘 이후 가장 가까운 해당 요일 날짜로 바꾼다.\n"
        f"이전 대화에서 확보한 조건: {prev}\n"
        "후속 발화에서는 사용자가 이번에 새로 말한 조건만 채우고 나머지는 null로 둔다."
    )


def get_llm():
    from langchain_openai import ChatOpenAI  # 지연 import: 테스트에서 네트워크 불필요
    return ChatOpenAI(api_key=os.getenv("OPENAI_API_KEY"),
                      base_url=os.getenv("OPENAI_BASE_URL") or None,
                      model=os.getenv("LLM_MODEL", "gpt-4o-mini"), temperature=0, timeout=30)


def analyze(message: str, previous: dict | None = None) -> dict:
    """사용자 발화 -> Analysis dict. 실패하면 예외를 그대로 던진다(호출하는 노드가 처리)."""
    llm = get_llm().with_structured_output(Analysis, method="function_calling")
    res = llm.invoke([("system", _system_prompt(previous)), ("human", message)])
    out = res.model_dump()
    out["plan_date"] = fix_weekday(message, out.get("plan_date"))  # LLM의 요일 계산 오류 보정
    return supplement_from_text(message, out)


# ---------------------------------------------------------------- LLM 추출 보완
# LLM이 같은 발화에서도 가끔 값을 빠뜨린다(실제 발생: "1년에"를 기간으로 뽑지 못함).
# 발화에 '명시적으로 적힌' 표현만 읽어 LLM이 비워 둔 칸을 채운다. 추측해서 채우지 않는다.
_NUM = r"(\d[\d,]*(?:\.\d+)?)"


def _to_won(num: str, unit: str) -> int:
    n = float(num.replace(",", ""))
    return int(n * {"억": 100_000_000, "천만": 10_000_000, "만": 10_000, "": 1}[unit])


def parse_conditions(message: str) -> dict:
    text = message or ""
    found: dict = {}
    # 기간: "1년", "2 년", "18개월" (연도 "2026년"은 제외: 1~2자리 숫자만)
    m = re.search(r"(?<!\d)(\d{1,3})\s*개월", text)
    if m:
        found["save_trm"] = int(m.group(1))
    else:
        m = re.search(r"(?<![\d.])(\d{1,2})\s*년(?!\s*\d)", text)
        if m:
            found["save_trm"] = int(m.group(1)) * 12
    # 월 납입 여력: "월 50만원", "매달 30만", "한 달에 100만원"
    m = re.search(r"(?:월|매달|매월|한\s*달에?)\s*" + _NUM + r"\s*(억|천만|만)\s*원?", text)
    if m:
        found["monthly_capacity"] = _to_won(m.group(1), m.group(2))
    # 목표 금액: 월 납입 표현이 아닌 첫 금액 ("1,200만원", "1억")
    for m in re.finditer(_NUM + r"\s*(억|천만|만)\s*원?", text):
        before = text[max(0, m.start() - 4):m.start()]
        if re.search(r"(월|매달|매월|달에)\s*$", before):
            continue
        found["goal_amount"] = _to_won(m.group(1), m.group(2))
        break
    return found


def supplement_from_text(message: str, out: dict) -> dict:
    for k, v in parse_conditions(message).items():
        if out.get(k) is None:
            out[k] = v
    return out


def answer_general(message: str) -> str:
    """Tool이 필요 없는 질문(개념 설명, 인사)에 대한 짧은 답변."""
    system = ("너는 예·적금 저축 플래너 서비스의 안내자다. 예금·적금·금리·세금 같은 금융 개념과 "
              "서비스 사용법을 쉬운 말로 5문장 이내로 설명한다. 특정 상품이나 금리 수치를 지어내지 않는다.")
    res = get_llm().invoke([("system", system), ("human", message)])
    return str(res.content).strip()
