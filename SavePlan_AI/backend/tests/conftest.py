"""테스트 공통 설정: 가짜 키, 캐시 초기화, requests.get mock 헬퍼."""
import pytest

from backend.tools import cache, holiday


class FakeResp:
    def __init__(self, status=200, json_data=None, text=""):
        self.status_code = status
        self._json = json_data
        self.text = text or ("" if json_data is None else str(json_data))

    def json(self):
        if self._json is None:
            raise ValueError("no json")
        return self._json


@pytest.fixture(autouse=True)
def _env_and_caches(monkeypatch):
    monkeypatch.setenv("FSS_API_KEY", "fake-fss")
    monkeypatch.setenv("KAKAO_REST_KEY", "fake-kakao")
    monkeypatch.setenv("DATA_GO_KR_KEY", "fake-data")
    cache.clear_all()
    holiday.clear_cache()
    yield


@pytest.fixture
def fake_http(monkeypatch):
    """requests.get을 URL별로 가로채는 가짜 서버. 호출 횟수를 센다."""
    import requests
    state = {"fss": 0, "kakao": 0, "holiday": 0, "kakao_json": None}

    def fake_get(url, *a, **k):
        if "finlife" in url:
            state["fss"] += 1
            return FakeResp(200, fss_saving_payload())
        if "kakao" in url:
            state["kakao"] += 1
            doc = {"place_name": "우리은행 판교점", "road_address_name": "경기 성남시 분당구 판교역로 1",
                   "address_name": "x", "phone": "1588-5000", "place_url": "http://place.map.kakao.com/1",
                   "x": "127.1", "y": "37.4"}
            return FakeResp(200, state["kakao_json"] or {"documents": [doc], "meta": {"same_name": {"region": []}}})
        state["holiday"] += 1
        return FakeResp(200, {"response": {"body": {"totalCount": 0, "items": ""}}})

    monkeypatch.setattr(requests, "get", fake_get)
    return state


# verify_output.txt에서 확인된 실제 응답 형태 (적금: 한 상품에 정액·자유 옵션 공존)
def fss_saving_payload(err_cd="000"):
    if err_cd != "000":
        return {"result": {"err_cd": err_cd, "err_msg": "x"}}
    base = [
        {"dcls_month": "202610", "fin_co_no": "0010001", "fin_prdt_cd": "WR0001F",
         "kor_co_nm": "우리은행", "fin_prdt_nm": "우리SUPER주거래적금",
         "join_way": "영업점,인터넷,스마트폰,전화(텔레뱅킹)", "join_deny": "1",
         "join_member": "실명의 개인", "max_limit": None, "spcl_cnd": "1.우리은행 입출식 계좌에서 ..."},
        {"dcls_month": "202610", "fin_co_no": "0010002", "fin_prdt_cd": "NB0001",
         "kor_co_nm": "넷은행", "fin_prdt_nm": "넷적금", "join_way": "인터넷,스마트폰",
         "join_deny": "1", "join_member": "개인", "max_limit": 1000000, "spcl_cnd": "해당사항 없음"},
    ]
    opts = [
        {"dcls_month": "202610", "fin_co_no": "0010001", "fin_prdt_cd": "WR0001F",
         "intr_rate_type": "S", "save_trm": "24", "intr_rate": 2.4, "intr_rate2": 3.8, "rsrv_type": "S"},
        {"dcls_month": "202610", "fin_co_no": "0010001", "fin_prdt_cd": "WR0001F",
         "intr_rate_type": "S", "save_trm": "24", "intr_rate": 2.4, "intr_rate2": 3.8, "rsrv_type": "F"},
        {"dcls_month": "202610", "fin_co_no": "0010002", "fin_prdt_cd": "NB0001",
         "intr_rate_type": "S", "save_trm": "12", "intr_rate": 3.0, "intr_rate2": 3.0, "rsrv_type": "S"},
    ]
    return {"result": {"err_cd": "000", "err_msg": "정상", "max_page_no": 1, "now_page_no": 1,
                       "baseList": base, "optionList": opts}}
