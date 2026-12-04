"""영업일 판정 (설계서 §3.4). 주말·공휴일이면 가장 가까운 평일 k개를 제안한다."""
from datetime import date, timedelta


def classify_day(d: date, holidays: dict[str, str]) -> tuple[bool, str]:
    if d.weekday() >= 5:
        return False, "주말"
    name = holidays.get(d.strftime("%Y%m%d"))
    if name:
        return False, f"공휴일({name})"
    return True, "영업일"


def next_business_days(d: date, holidays: dict[str, str], k: int = 2) -> list[date]:
    found: list[date] = []
    offset = 1
    while len(found) < k and offset <= 40:
        cand = d + timedelta(days=offset)
        if classify_day(cand, holidays)[0]:
            found.append(cand)
        offset += 1
    return found
