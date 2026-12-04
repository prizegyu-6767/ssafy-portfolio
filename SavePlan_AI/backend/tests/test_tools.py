import requests

from backend.tools import cache, fss, holiday, kakao, registry
from backend.tools.registry import call_tool

from .conftest import FakeResp, fss_saving_payload


def _patch(monkeypatch, module, fn):
    monkeypatch.setattr(module.requests, "get", fn)


# ---------------- 금감원 ----------------
def test_fss_success_caches_all_options(monkeypatch):
    calls = []
    _patch(monkeypatch, fss, lambda *a, **k: calls.append(1) or FakeResp(200, fss_saving_payload()))
    r = fss.search_saving_products("saving", "s1")
    assert r["ok"] and r["data"]["count"] == 2 and r["meta"]["dcls_month"] == "202610"
    assert r["data"]["products"][0]["fin_co_no"]
    # 재호출은 캐시만 사용 (외부 호출 0회)
    r2 = fss.search_saving_products("saving", "s1")
    assert r2["ok"] and r2["meta"]["cached"] and len(calls) == 1


def test_fss_err_cd_failure_even_with_http_200(monkeypatch):
    _patch(monkeypatch, fss, lambda *a, **k: FakeResp(200, fss_saving_payload("010")))
    r = fss.search_saving_products("saving", "s1")
    assert not r["ok"] and r["error"]["code"] == "API_KEY_MISSING"


def test_fss_invalid_group_and_missing_key(monkeypatch):
    _patch(monkeypatch, fss, lambda *a, **k: FakeResp(200, fss_saving_payload("101")))
    assert fss.search_saving_products("saving", "s1")["error"]["code"] == "INVALID_INPUT"
    monkeypatch.delenv("FSS_API_KEY")
    cache.clear_all()
    assert fss.search_saving_products("saving", "s2")["error"]["code"] == "API_KEY_MISSING"


def test_fss_timeout_becomes_failure_not_exception(monkeypatch):
    def boom(*a, **k):
        raise requests.Timeout()
    _patch(monkeypatch, fss, boom)
    r = fss.search_saving_products("saving", "s1")
    assert not r["ok"] and r["error"]["code"] == "UPSTREAM_TIMEOUT"


def test_fss_bad_product_type():
    assert fss.search_saving_products("loan", "s1")["error"]["code"] == "INVALID_INPUT"


# ---------------- get_product_detail ----------------
def test_get_product_detail_local_only(monkeypatch):
    _patch(monkeypatch, fss, lambda *a, **k: FakeResp(200, fss_saving_payload()))
    fss.search_saving_products("saving", "s1")
    # 이후 requests를 막아도 동작해야 한다 (외부 호출 금지)
    monkeypatch.setattr(requests, "get", lambda *a, **k: (_ for _ in ()).throw(AssertionError("external")))
    r = cache.get_product_detail("s1", "saving", "0010001", "WR0001F", 24)
    assert r["ok"] and len(r["data"]["options"]) == 2 and r["data"]["base"]["max_limit"] is None
    assert cache.get_product_detail("s1", "saving", "0010001", "WR0001F", 6)["error"]["code"] == "NO_TERM_OPTION"
    assert cache.get_product_detail("s1", "saving", "x", "y")["error"]["code"] == "NO_RESULT"
    assert cache.get_product_detail("none", "saving", "x", "y")["error"]["code"] == "NO_RESULT"


# ---------------- 카카오 ----------------
def _kakao_ok(regions=None):
    return {"documents": [{"place_name": "KB국민은행 판교종합금융센터",
                           "road_address_name": "경기 성남시 분당구 판교역로 145",
                           "address_name": "x", "phone": "1588-9999",
                           "place_url": "http://place.map.kakao.com/288211159",
                           "x": "127.1", "y": "37.3"}],
            "meta": {"same_name": {"region": regions or ["경기 성남시 분당구 판교동"]}}}


def test_kakao_success_labels_phone_and_uses_bk9(monkeypatch):
    seen = {}

    def fake(url, headers=None, params=None, timeout=None):
        seen.update(params)
        return FakeResp(200, _kakao_ok())
    _patch(monkeypatch, kakao, fake)
    r = kakao.search_bank_branches("판교", "국민은행")
    assert r["ok"] and seen["category_group_code"] == "BK9"
    b = r["data"]["branches"][0]
    assert b["phone_label"] == "대표번호" and b["road_address_name"]


def test_kakao_no_result_ambiguous_and_key_errors(monkeypatch):
    _patch(monkeypatch, kakao, lambda *a, **k: FakeResp(200, {"documents": [], "meta": {}}))
    assert kakao.search_bank_branches("울릉도", "수협")["error"]["code"] == "NO_RESULT"
    _patch(monkeypatch, kakao, lambda *a, **k: FakeResp(200, _kakao_ok(["서울 중구", "부산 중구"])))
    assert kakao.search_bank_branches("중구", "국민은행")["error"]["code"] == "AMBIGUOUS_REGION"
    for status in (401, 403):
        _patch(monkeypatch, kakao, lambda *a, s=status, **k: FakeResp(s, {"errorType": "x"}))
        assert kakao.search_bank_branches("a", "b")["error"]["code"] == "API_KEY_MISSING"


def test_kakao_missing_args_and_key(monkeypatch):
    assert kakao.search_bank_branches("", "국민은행")["error"]["code"] == "INVALID_INPUT"
    monkeypatch.delenv("KAKAO_REST_KEY")
    assert kakao.search_bank_branches("판교", "국민은행")["error"]["code"] == "API_KEY_MISSING"


# ---------------- 특일 정보 ----------------
def _holiday_resp(items):
    body = {"totalCount": len(items), "items": {"item": items} if items else ""}
    return FakeResp(200, {"response": {"body": body}})


def test_holiday_weekend_gives_alternatives(monkeypatch):
    _patch(monkeypatch, holiday, lambda *a, **k: _holiday_resp([]))  # 공휴일 없는 달(0건)도 정상
    r = holiday.check_business_day("2026-11-21")  # 토요일
    assert r["ok"] and not r["data"]["is_business_day"] and r["data"]["reason"] == "주말"
    assert r["data"]["alt_dates"] == ["2026-11-23", "2026-11-24"]


def test_holiday_public_holiday_and_business_day(monkeypatch):
    item = {"dateKind": "01", "dateName": "기독탄신일", "isHoliday": "Y", "locdate": 20261225, "seq": 1}
    _patch(monkeypatch, holiday, lambda *a, **k: _holiday_resp([item]))
    r = holiday.check_business_day("2026-12-25")
    assert r["data"]["reason"] == "공휴일(기독탄신일)"
    assert r["data"]["alt_dates"] == ["2026-12-28", "2026-12-29"]
    assert holiday.check_business_day("2026-12-24")["data"]["is_business_day"]


def test_holiday_errors(monkeypatch):
    assert holiday.check_business_day("내일")["error"]["code"] == "INVALID_INPUT"
    _patch(monkeypatch, holiday, lambda *a, **k: FakeResp(200, None, "SERVICE KEY IS NOT REGISTERED"))
    assert holiday.check_business_day("2026-11-20")["error"]["code"] == "API_KEY_MISSING"
    monkeypatch.delenv("DATA_GO_KR_KEY")
    assert holiday.check_business_day("2026-11-20")["error"]["code"] == "API_KEY_MISSING"


# ---------------- 레지스트리 ----------------
def test_registry_specs_and_safe_call():
    names = {s["function"]["name"] for s in registry.tool_specs()}
    assert names == {"search_saving_products", "get_product_detail",
                     "search_bank_branches", "check_business_day"}
    assert all("fn" not in s["function"] for s in registry.tool_specs())
    kinds = {t["name"]: t["kind"] for t in registry.list_tools()}
    assert kinds["get_product_detail"] == "local" and kinds["search_saving_products"] == "external"
    assert call_tool("nope", {})["error"]["code"] == "INVALID_INPUT"
    assert call_tool("check_business_day", {"wrong_arg": 1})["error"]["code"] == "INVALID_INPUT"


# ---------------- 카카오: 은행 명칭 별칭 ----------------
def test_kakao_retries_with_common_bank_name_and_skips_atm(monkeypatch):
    queries = []

    def fake(url, headers=None, params=None, timeout=None):
        queries.append(params["query"])
        if "SC제일은행" in params["query"]:
            return FakeResp(200, {"documents": [
                {"place_name": "SC제일은행 판교역 ATM", "road_address_name": "a", "phone": ""},
                {"place_name": "SC제일은행 판교역지점", "road_address_name": "경기 성남시 분당구 판교역로 1",
                 "phone": "1588-1599", "place_url": "u", "x": "1", "y": "2"}],
                "meta": {"same_name": {"region": []}}})
        return FakeResp(200, {"documents": [], "meta": {}})
    _patch(monkeypatch, kakao, fake)
    r = kakao.search_bank_branches("판교", "한국스탠다드차타드은행")
    assert r["ok"] and queries == ["판교 한국스탠다드차타드은행", "판교 SC제일은행"]
    assert [b["place_name"] for b in r["data"]["branches"]] == ["SC제일은행 판교역지점"]  # ATM 제외


def test_kakao_no_result_after_all_variants(monkeypatch):
    _patch(monkeypatch, kakao, lambda *a, **k: FakeResp(200, {"documents": [], "meta": {}}))
    assert kakao.search_bank_branches("울릉도", "수협은행")["error"]["code"] == "NO_RESULT"


# ---------------- 약관 준수: 저장하지 않는다 ----------------
def test_fss_cache_is_per_session_only_and_expires(monkeypatch):
    """금감원 약관 제9조 ③: 세션을 넘어 공유하는 캐시가 없다. 같은 세션 안에서만 재사용하고 1시간 뒤 버린다."""
    calls = []
    _patch(monkeypatch, fss, lambda *a, **k: calls.append(1) or FakeResp(200, fss_saving_payload()))
    assert fss.search_saving_products("saving", "s1")["ok"]
    assert fss.search_saving_products("saving", "s1")["meta"]["cached"] and len(calls) == 1  # 같은 대화: 재사용
    assert not fss.search_saving_products("saving", "s2")["meta"]["cached"] and len(calls) == 2  # 다른 대화: 다시 조회
    monkeypatch.setattr(cache.time, "time", lambda: 10**12)  # 1시간이 훨씬 지난 시점
    assert cache.get_product_entry("s1", "saving") is None and cache.session_cache == {}


def test_kakao_results_are_not_cached(monkeypatch):
    """카카오맵 이용 정책: 로컬 API 결과는 실시간 호출로만 쓴다. 같은 요청도 매번 다시 부른다."""
    calls = []
    _patch(monkeypatch, kakao, lambda *a, **k: calls.append(1) or FakeResp(200, _kakao_ok()))
    kakao.search_bank_branches("판교", "국민은행")
    r = kakao.search_bank_branches("판교", "국민은행")
    assert len(calls) == 2 and r["meta"]["cached"] is False
