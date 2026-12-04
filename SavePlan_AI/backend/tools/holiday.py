"""check_business_day — 공공데이터포털 특일 정보 (외부 API 툴, F3004).

공휴일 없는 달은 totalCount=0 이 정상이다(NO_RESULT 아님).
영업시간은 어떤 API도 주지 않으므로 판정하지 않는다.
"""
import os
import time
from datetime import date
from urllib.parse import unquote

import requests

from ..agent.business_day import classify_day, next_business_days
from .errors import ToolError
from .schema import fail, ok, tool_guard

URL = "https://apis.data.go.kr/B090041/openapi/service/SpcdeInfoService/getRestDeInfo"
TIMEOUT = 10
TTL = 30 * 24 * 3600
_cache: dict[tuple, tuple[float, dict]] = {}


def clear_cache() -> None:
    _cache.clear()


class _Upstream(Exception):
    def __init__(self, code: ToolError):
        super().__init__(code.value)
        self.code = code


def _month_holidays(year: int, month: int, key: str) -> dict[str, str]:
    hit = _cache.get((year, month))
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    r = requests.get(URL, params={"serviceKey": unquote(key), "solYear": year,
                                  "solMonth": f"{month:02d}", "numOfRows": 100,
                                  "_type": "json"}, timeout=TIMEOUT)
    if r.status_code in (401, 403):
        raise _Upstream(ToolError.API_KEY_MISSING)
    if r.status_code == 429:
        raise _Upstream(ToolError.RATE_LIMITED)
    try:
        body = r.json()["response"]["body"]
    except (ValueError, KeyError, TypeError):
        # 잘못된 키는 JSON이 아니라 XML 오류로 온다
        raise _Upstream(ToolError.API_KEY_MISSING if "SERVICE" in r.text.upper()
                        else ToolError.UPSTREAM_TIMEOUT)
    items = body.get("items") or {}
    items = items.get("item", []) if isinstance(items, dict) else []
    if isinstance(items, dict):
        items = [items]
    holidays = {str(i["locdate"]): i["dateName"] for i in items if i.get("isHoliday") == "Y"}
    _cache[(year, month)] = (time.time(), holidays)
    return holidays


@tool_guard("HOLIDAY")
def check_business_day(plan_date: str) -> dict:
    try:
        d = date.fromisoformat(plan_date)
    except (TypeError, ValueError):
        return fail(ToolError.INVALID_INPUT, "HOLIDAY", "날짜는 YYYY-MM-DD 형식이어야 합니다.")
    key = os.getenv("DATA_GO_KR_KEY")
    if not key:
        return fail(ToolError.API_KEY_MISSING, "HOLIDAY")

    holidays: dict[str, str] = {}
    try:
        y, m = d.year, d.month
        for _ in range(3):  # 대안 날짜 탐색을 위해 이후 두 달까지
            holidays.update(_month_holidays(y, m, key))
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    except _Upstream as e:
        return fail(e.code, "HOLIDAY")

    is_biz, reason = classify_day(d, holidays)
    alts = [] if is_biz else [x.isoformat() for x in next_business_days(d, holidays, 2)]
    return ok({"plan_date": plan_date, "is_business_day": is_biz, "reason": reason,
               "alt_dates": alts, "hours_note": "영업시간은 지점에 확인하세요."}, "HOLIDAY")
