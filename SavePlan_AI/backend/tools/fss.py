"""search_saving_products — 금융감독원 금융상품한눈에 (외부 API 툴, F3002).

주의: 이 API는 실패해도 HTTP 200이다. 성공 판정은 result.err_cd == "000" (규칙 8).
한 번 호출로 baseList+optionList(전 기간)를 세션 캐시에 적재한다 (규칙 9).
약관 제9조 ③: 세션을 넘는 전역 캐시·디스크 저장은 하지 않는다 (tools/cache.py).
"""
import os
from datetime import date

import requests

from . import cache
from .errors import ToolError
from .schema import fail, ok, tool_guard

HOSTS = ["https://finlife.fss.or.kr/finlifeapi", "http://finlife.fss.or.kr/finlifeapi"]
ENDPOINTS = {"saving": "savingProductsSearch.json", "deposit": "depositProductsSearch.json"}
TIMEOUT = 10
MAX_PAGES = 30

# err_cd -> ToolError (금감원 오픈API 오류 코드)
ERR_MAP = {
    "010": ToolError.API_KEY_MISSING, "011": ToolError.API_KEY_MISSING,
    "012": ToolError.API_KEY_MISSING, "020": ToolError.RATE_LIMITED,
    "021": ToolError.RATE_LIMITED, "100": ToolError.INVALID_INPUT,
    "101": ToolError.INVALID_INPUT,
}


def _get(endpoint: str, params: dict) -> requests.Response:
    last: Exception | None = None
    for host in HOSTS:
        try:
            return requests.get(f"{host}/{endpoint}", params=params, timeout=TIMEOUT)
        except requests.Timeout:
            raise
        except requests.ConnectionError as e:  # https 실패 시 http로 1회 폴백
            last = e
    raise last  # type: ignore[misc]


def _summary(entry: dict) -> list[dict]:
    return [{"fin_co_no": b["fin_co_no"], "fin_prdt_cd": b["fin_prdt_cd"],
             "kor_co_nm": b.get("kor_co_nm"), "fin_prdt_nm": b.get("fin_prdt_nm")}
            for b in entry["base"].values()]


def _meta(entry: dict, cached: bool) -> dict:
    dcls = entry["dcls_month"]
    this_month = date.today().strftime("%Y%m")
    estimated = bool(dcls) and dcls != this_month
    reason = (f"공시 기준월({dcls})은 조회월({this_month})과 다르며 "
              "실제 적용 금리와 다를 수 있습니다.") if estimated else None
    return {"dcls_month": dcls, "cached": cached, "estimated": estimated,
            "estimated_reason": reason}


def _result(product_type: str, entry: dict, cached: bool) -> dict:
    return ok({"product_type": product_type, "count": len(entry["base"]),
               "products": _summary(entry)}, "FSS", **_meta(entry, cached))


@tool_guard("FSS")
def search_saving_products(product_type: str = "saving", session_id: str = "default",
                           top_fin_grp_no: str = "020000") -> dict:
    if product_type not in ENDPOINTS:
        return fail(ToolError.INVALID_INPUT, "FSS", "상품 유형은 saving 또는 deposit 이어야 합니다.")

    # 1) 이 대화의 세션 캐시 -> 2) 외부 호출
    entry = cache.get_product_entry(session_id, product_type)
    if entry:
        return _result(product_type, entry, True)

    key = os.getenv("FSS_API_KEY")
    if not key:
        return fail(ToolError.API_KEY_MISSING, "FSS")

    base_list: list[dict] = []
    option_list: list[dict] = []
    page, max_page = 1, 1
    while page <= max_page and page <= MAX_PAGES:
        r = _get(ENDPOINTS[product_type],
                 {"auth": key, "topFinGrpNo": top_fin_grp_no, "pageNo": page})
        try:
            res = (r.json() or {}).get("result") or {}
        except ValueError:
            return fail(ToolError.UPSTREAM_TIMEOUT, "FSS")
        err = str(res.get("err_cd"))
        if err != "000":  # HTTP 200이어도 err_cd로 실패를 판정한다
            return fail(ERR_MAP.get(err, ToolError.INVALID_INPUT), "FSS")
        base_list += res.get("baseList") or []
        option_list += res.get("optionList") or []
        max_page = int(res.get("max_page_no") or 1)
        page += 1

    if not base_list:
        return fail(ToolError.NO_RESULT, "FSS")

    entry = cache.make_entry(base_list, option_list)
    cache.put_session_entry(session_id, product_type, entry)
    return _result(product_type, entry, False)
