"""search_bank_branches — 카카오 로컬 키워드 검색 (외부 API 툴, F3004).

BK9(은행) 필터 필수(규칙 10). phone은 지점 직통이 아니라 대표번호이므로 라벨을 붙인다.
영업시간·대기시간·예약 가능 여부는 이 API가 주지 않는다 -> 지어내지 않는다.
카카오 호출은 백엔드에서만 한다 (규칙 26).
카카오맵 이용 정책: 로컬 API 결과는 실시간 호출로만 쓰고 따로 저장하지 않는다.
그래서 결과 캐시를 두지 않고, 계획에도 지점 정보를 저장하지 않는다 (계획 화면에서 다시 조회).
"""
import os

import requests

from .errors import ToolError
from .schema import fail, ok, tool_guard

URL = "https://dapi.kakao.com/v2/local/search/keyword.json"
TIMEOUT = 10


# 금감원 공시의 정식 금융사명 -> 카카오맵에서 쓰는 통용 명칭 (실제 공시 목록 기준)
BANK_ALIASES = {
    "한국스탠다드차타드은행": ["SC제일은행"],
    "한국산업은행": ["KDB산업은행"],
    "중소기업은행": ["IBK기업은행", "기업은행"],
    "농협은행주식회사": ["NH농협은행", "농협은행"],
    "국민은행": ["KB국민은행"],
    "수협은행": ["Sh수협은행"],
    "아이엠뱅크": ["iM뱅크", "대구은행"],
    "주식회사 하나은행": ["하나은행"],
    "주식회사 카카오뱅크": ["카카오뱅크"],
    "주식회사 케이뱅크": ["케이뱅크"],
    "토스뱅크 주식회사": ["토스뱅크"],
}


def name_variants(bank_name: str) -> list[str]:
    """정식명 -> 통용명 순서로 검색어 후보를 만든다. 앞의 것에서 결과가 없을 때만 다음을 시도한다."""
    out = [bank_name]
    out += BANK_ALIASES.get(bank_name, [])
    stripped = bank_name.replace("주식회사", "").strip()
    if stripped and stripped not in out:
        out.append(stripped)
    return out


def _is_branch(d: dict) -> bool:
    return "ATM" not in (d.get("place_name") or "").upper()  # ATM 기기는 지점이 아니다


def _branch(d: dict) -> dict:
    return {"place_name": d.get("place_name"),
            "road_address_name": d.get("road_address_name") or d.get("address_name"),
            "phone": d.get("phone") or None,
            "phone_label": "대표번호",
            "place_url": d.get("place_url"),
            "x": d.get("x"), "y": d.get("y")}


@tool_guard("KAKAO")
def search_bank_branches(region: str, bank_name: str, size: int = 5) -> dict:
    if not region or not bank_name:
        return fail(ToolError.INVALID_INPUT, "KAKAO", "지역과 은행 이름이 필요합니다.")
    key = os.getenv("KAKAO_REST_KEY")
    if not key:
        return fail(ToolError.API_KEY_MISSING, "KAKAO")

    body, docs = {}, []
    for variant in name_variants(bank_name):
        r = requests.get(URL, headers={"Authorization": f"KakaoAK {key}"},
                         params={"query": f"{region} {variant}", "size": size,
                                 "category_group_code": "BK9"}, timeout=TIMEOUT)
        if r.status_code in (401, 403):  # 잘못된 키 / 카카오맵 사용 설정 OFF
            return fail(ToolError.API_KEY_MISSING, "KAKAO")
        if r.status_code == 429:
            return fail(ToolError.RATE_LIMITED, "KAKAO")
        if r.status_code != 200:
            return fail(ToolError.UPSTREAM_TIMEOUT, "KAKAO")
        body = r.json()
        docs = [d for d in (body.get("documents") or []) if _is_branch(d)]
        if docs:
            break
    if not docs:  # HTTP 200 + 빈 배열 = 예외가 아니라 NO_RESULT
        return fail(ToolError.NO_RESULT, "KAKAO", "해당 지역에서 영업점을 찾지 못했습니다.")
    regions = ((body.get("meta") or {}).get("same_name") or {}).get("region") or []
    if len(regions) >= 2:
        return fail(ToolError.AMBIGUOUS_REGION, "KAKAO", regions=regions)

    return ok({"branches": [_branch(d) for d in docs]}, "KAKAO")
