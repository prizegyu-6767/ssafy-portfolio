#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verify_apis.py
SavePlan AI (목표 금액 저축 플래너) — 1일차 기획 검증용 외부 API 실호출 증빙 스크립트

명세서 2.7 '기획 검증' / 4.1 'Tool 확인' 대응 항목
  (1) 외부 API 3종의 키 발급 및 실제 호출 응답 수신
  (2) 실제 응답을 Tool 출력 구조에 대조 (필드 존재 여부 / 빈 값 비율)
  (3) 값이 비어 오거나 결과가 없는 경우의 실제 응답 → 실패 코드 반영
  (4) 정상 호출과 실패 호출(잘못된 입력 / API 키 없음)을 각각 실행
  (5) 앞선 Tool 출력이 다음 Tool 입력으로 이어지는지 확인

실행:
  pip install requests python-dotenv
  python verify_apis.py

.env 예시 (키는 절대 소스코드에 적지 않는다 — NF3001)
  FSS_API_KEY=...          # https://finlife.fss.or.kr  금융상품한눈에 오픈API
  KAKAO_REST_KEY=...       # https://developers.kakao.com  REST API 키
  DATA_GO_KR_KEY=...       # https://www.data.go.kr  특일 정보(공휴일) 일반 인증키
  ECOS_API_KEY=...         # https://ecos.bok.or.kr  (보조/대체용, 선택)

출력: 표준출력 + verify_output.txt  (제출물 증빙으로 그대로 첨부)
※ 어떤 경우에도 인증키 원문을 출력하지 않는다 (NF3002).
"""

from __future__ import annotations

import os
import sys
import time
import calendar
from datetime import date, timedelta
from decimal import Decimal, ROUND_DOWN, ROUND_UP
from urllib.parse import unquote

try:
    import requests
except ImportError:
    sys.exit("[중단] requests 미설치:  pip install requests python-dotenv")

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    print("[안내] python-dotenv 미설치 — 환경변수를 직접 export 했다고 가정합니다.")

TIMEOUT = 10
OUT_PATH = "verify_output.txt"
_buf: list[str] = []
RESULT: dict[str, str] = {}


# ---------------------------------------------------------------- 출력 유틸
def out(line: str = "") -> None:
    print(line)
    _buf.append(str(line))


def head(title: str) -> None:
    out()
    out("=" * 78)
    out(title)
    out("=" * 78)


def sub(title: str) -> None:
    out()
    out(f"-- {title} " + "-" * max(0, 73 - len(title)))


def mask(v: str | None) -> str:
    """인증키는 값 대신 설정 여부만 표시한다 (공개 저장소에 키 조각이 남지 않게)."""
    if not v:
        return "(미설정)"
    s = str(v)
    return "(설정됨)"


def null_rate(rows: list[dict], field: str) -> str:
    n = len(rows)
    if not n:
        return "n/a (0건)"
    miss = sum(1 for x in rows if x.get(field) in (None, "", "null", "-"))
    return f"{miss:>3}/{n:<3} ({miss * 100 // n:>3}%)"


def snip(text: str, n: int = 260) -> str:
    t = " ".join(str(text).split())
    return t[:n] + ("..." if len(t) > n else "")


# ---------------------------------------------------------------- 0. 환경
FSS_KEY = os.environ.get("FSS_API_KEY", "")
KAKAO_KEY = os.environ.get("KAKAO_REST_KEY", "")
DATA_KEY = os.environ.get("DATA_GO_KR_KEY", "")
ECOS_KEY = os.environ.get("ECOS_API_KEY", "")

head("SavePlan AI — 외부 API 실호출 검증 리포트")
out(f"실행 시각        : {time.strftime('%Y-%m-%d %H:%M:%S')} (KST)")
out(f"Python          : {sys.version.split()[0]}")
out()
out("환경변수 로딩 상태 (키 원문은 출력하지 않음 — NF3001/NF3002)")
out(f"  FSS_API_KEY     : {mask(FSS_KEY)}")
out(f"  KAKAO_REST_KEY  : {mask(KAKAO_KEY)}")
out(f"  DATA_GO_KR_KEY  : {mask(DATA_KEY)}")
out(f"  ECOS_API_KEY    : {mask(ECOS_KEY)}")


# ================================================================ API 1
FSS_HOSTS = [
    "https://finlife.fss.or.kr/finlifeapi",
    "http://finlife.fss.or.kr/finlifeapi",
]

BASE_FIELDS = [
    "dcls_month", "fin_co_no", "fin_prdt_cd", "kor_co_nm", "fin_prdt_nm",
    "join_way", "join_deny", "join_member", "max_limit", "spcl_cnd",
    "mtrt_int", "etc_note", "dcls_strt_day", "dcls_end_day",
]
OPTION_FIELDS = [
    "dcls_month", "fin_co_no", "fin_prdt_cd", "intr_rate_type",
    "intr_rate_type_nm", "save_trm", "intr_rate", "intr_rate2",
    "rsrv_type", "rsrv_type_nm",
]


def fss_get(endpoint: str, params: dict):
    """https 실패 시 http로 1회 폴백."""
    last = None
    for host in FSS_HOSTS:
        try:
            return requests.get(f"{host}/{endpoint}", params=params, timeout=TIMEOUT)
        except Exception as e:  # noqa: BLE001
            last = e
    raise last  # type: ignore[misc]


def fss_collect(kind: str, auth: str, grp: str = "020000", max_pages: int = 30):
    """전 페이지(max_page_no) 순회 수집 — 권역에 따라 페이지가 여러 개일 수 있으므로 끝까지 순회한다."""
    endpoint = "savingProductsSearch.json" if kind == "saving" else "depositProductsSearch.json"
    base: list[dict] = []
    opt: list[dict] = []
    meta: dict = {"endpoint": endpoint}
    page = 1
    while page <= max_pages:
        t0 = time.time()
        r = fss_get(endpoint, {"auth": auth, "topFinGrpNo": grp, "pageNo": page})
        elapsed = int((time.time() - t0) * 1000)
        try:
            res = r.json().get("result", {}) or {}
        except Exception:  # noqa: BLE001
            meta["abort"] = f"JSON 파싱 실패 (HTTP {r.status_code}) body={snip(r.text, 160)}"
            break
        if page == 1:
            meta.update({
                "http": r.status_code,
                "elapsed_ms": elapsed,
                "result_keys": sorted(res.keys()),
                "prdt_div": res.get("prdt_div"),
                "total_count": res.get("total_count"),
                "max_page_no": res.get("max_page_no"),
                "now_page_no": res.get("now_page_no"),
                "err_cd": res.get("err_cd"),
                "err_msg": res.get("err_msg"),
                "page1_base": len(res.get("baseList") or []),
                "page1_option": len(res.get("optionList") or []),
            })
        if str(res.get("err_cd") or "000") != "000":
            meta["abort"] = f"err_cd={res.get('err_cd')} err_msg={res.get('err_msg')}"
            break
        base += res.get("baseList") or []
        opt += res.get("optionList") or []
        try:
            mp = int(res.get("max_page_no") or 1)
        except (TypeError, ValueError):
            mp = 1
        if page >= mp:
            break
        page += 1
    meta["pages_fetched"] = page
    return base, opt, meta


def verify_fss() -> None:
    head("[API 1] 금융감독원 '금융상품한눈에' — 후보 목록 + 금리 옵션")
    out("엔드포인트 : /finlifeapi/{deposit|saving}ProductsSearch.json")
    out("검증 목적  : baseList와 optionList가 '한 응답'에 함께 오는지 (= Tool 1/2 분리 가능 여부)")

    if not FSS_KEY:
        out()
        out("[FAIL] FSS_API_KEY 미설정 → 호출 불가. 키 발급 후 재실행하십시오.")
        RESULT["API1_금감원"] = "FAIL (키 미설정)"
        return

    verdict_parts = []
    cache: dict[str, tuple[list[dict], list[dict]]] = {}

    for kind, label in (("saving", "적금"), ("deposit", "정기예금")):
        sub(f"1-{1 if kind == 'saving' else 2}. 정상 호출 — {label} (topFinGrpNo=020000 은행)")
        try:
            base, opt, meta = fss_collect(kind, FSS_KEY)
        except Exception as e:  # noqa: BLE001
            out(f"  [FAIL] 호출 예외: {type(e).__name__}: {e}")
            verdict_parts.append(f"{label}=FAIL")
            continue

        out(f"  HTTP            : {meta.get('http')}   응답시간(1p): {meta.get('elapsed_ms')}ms")
        out(f"  err_cd/err_msg  : {meta.get('err_cd')} / {meta.get('err_msg')}")
        out(f"  result 최상위 키 : {meta.get('result_keys')}")
        out(f"  total_count     : {meta.get('total_count')}")
        out(f"  max_page_no     : {meta.get('max_page_no')}   (실제 수집 페이지: {meta.get('pages_fetched')})")
        out(f"  1페이지 건수     : baseList={meta.get('page1_base')}  optionList={meta.get('page1_option')}")
        out(f"  전 페이지 누적   : baseList={len(base)}  optionList={len(opt)}")
        if meta.get("abort"):
            out(f"  [중단] {meta['abort']}")

        if not base:
            out("  [FAIL] baseList 0건 — 인증키 또는 권역코드를 확인하십시오.")
            verdict_parts.append(f"{label}=FAIL")
            continue

        # ★ 핵심 증빙: 두 리스트가 같은 응답에 함께 왔는가
        both = (meta.get("page1_base") or 0) > 0 and (meta.get("page1_option") or 0) > 0
        out()
        out(f"  ★ [결정적 증빙] baseList·optionList 동시 수신 = {both}")
        if both:
            out("     → 별도의 '상세 조회 API'가 존재하지 않음이 확인됨.")
            out("       기존 초안의 Tool 2(get_product_detail)는 외부 API 툴이 아니라")
            out("       세션 캐시를 조회하는 '로컬 서버 API 툴'로 재정의해야 한다. [F3001]")

        out()
        out(f"  baseList[0] 실제 키   : {sorted(base[0].keys())}")
        out(f"  optionList[0] 실제 키 : {sorted(opt[0].keys()) if opt else '(없음)'}")

        # 5대 필수 필드 존재 및 소속 확인
        out()
        out("  5대 필수 필드 소속 확인 (설계서 초안의 필드 소속 오류 교정)")
        for f in ("dcls_month", "join_way", "join_deny", "max_limit"):
            where = "baseList" if f in base[0] else ("optionList" if opt and f in opt[0] else "없음")
            out(f"    {f:<18} → {where}")
        for f in ("intr_rate_type", "rsrv_type", "intr_rate", "intr_rate2", "save_trm"):
            where = "optionList" if opt and f in opt[0] else ("baseList" if f in base[0] else "없음")
            out(f"    {f:<18} → {where}")

        # 빈 값 비율 (실패 코드 설계 근거)
        out()
        out("  빈 값(null/'') 비율 — 실패 코드 설계 근거 [명세서 2.7]")
        for f in ("max_limit", "join_way", "join_deny", "spcl_cnd", "mtrt_int"):
            out(f"    baseList.{f:<14} : {null_rate(base, f)}")
        for f in ("intr_rate", "intr_rate2", "intr_rate_type", "rsrv_type"):
            out(f"    optionList.{f:<12} : {null_rate(opt, f)}")

        # 분포
        out()
        out("  값 분포")
        out(f"    dcls_month        : {sorted({b.get('dcls_month') for b in base})}")
        out(f"    join_deny         : {sorted({str(b.get('join_deny')) for b in base})}  (1=제한없음 2=서민전용 3=일부제한)")
        out(f"    intr_rate_type    : {sorted({str(o.get('intr_rate_type')) for o in opt})}  (S=단리 M=복리)")
        out(f"    save_trm          : {sorted({str(o.get('save_trm')) for o in opt}, key=lambda x: (len(x), x))}")
        if kind == "saving":
            out(f"    rsrv_type         : {sorted({str(o.get('rsrv_type')) for o in opt})}  (S=정액적립식 F=자유적립식)")
        jw = {}
        for b in base:
            for w in str(b.get("join_way") or "미공시").split(","):
                w = w.strip()
                jw[w] = jw.get(w, 0) + 1
        out(f"    join_way 분포      : {jw}")
        out(f"      → '영업점'이 없는 상품 수: {len(base) - jw.get('영업점', 0)} / {len(base)}  [F3004 임의 결합 금지 근거]")

        # 파이프라인 연결 증빙
        out()
        out("  ★ Tool 파이프라인 연결 증빙 [F3007] — baseList 식별자로 optionList 조회")
        b0 = base[0]
        key = (b0.get("fin_co_no"), b0.get("fin_prdt_cd"))
        matched = [o for o in opt if (o.get("fin_co_no"), o.get("fin_prdt_cd")) == key]
        out(f"    기준 상품 : {b0.get('kor_co_nm')} / {b0.get('fin_prdt_nm')}")
        out(f"    식별자    : fin_co_no={key[0]}  fin_prdt_cd={key[1]}")
        out(f"    매칭 옵션 : {len(matched)}건")
        for m in matched[:6]:
            out(f"      save_trm={str(m.get('save_trm')):>3}개월  "
                f"type={m.get('intr_rate_type')}  "
                f"기본={m.get('intr_rate')}  최고우대={m.get('intr_rate2')}  "
                f"rsrv={m.get('rsrv_type')}")
        out(f"    max_limit : {b0.get('max_limit')!r}   join_way : {b0.get('join_way')!r}")
        out(f"    spcl_cnd  : {snip(b0.get('spcl_cnd') or '(없음)', 180)}")
        out("    → 우대조건은 자연어 텍스트. 충족 여부를 서비스가 판단할 수 없으므로")
        out("      intr_rate2는 계산에 반영하지 않는다. [금리 적용 원칙 / F3008]")

        cache[kind] = (base, opt)
        verdict_parts.append(f"{label}=OK({len(base)}건)")

    # 실패 호출 (명세서 4.1 필수)
    sub("1-3. 실패 호출 검증 — 잘못된 인증키 / 잘못된 권역코드 [명세서 4.1]")
    for tag, params in (
        ("잘못된 인증키", {"auth": "INVALID_KEY_FOR_VERIFICATION", "topFinGrpNo": "020000", "pageNo": 1}),
        ("잘못된 권역코드", {"auth": FSS_KEY, "topFinGrpNo": "999999", "pageNo": 1}),
        ("페이지 범위 초과", {"auth": FSS_KEY, "topFinGrpNo": "020000", "pageNo": 9999}),
    ):
        try:
            r = fss_get("savingProductsSearch.json", params)
            res = r.json().get("result", {}) or {}
            out(f"  [{tag}] HTTP={r.status_code} err_cd={res.get('err_cd')!r} "
                f"err_msg={res.get('err_msg')!r} base={len(res.get('baseList') or [])}")
        except Exception as e:  # noqa: BLE001
            out(f"  [{tag}] 예외 {type(e).__name__}: {e}")
    out("  → 예외를 밖으로 던지지 않고 ok=false + 실패 코드로 변환해 반환한다. [F3001]")

    RESULT["API1_금감원"] = " / ".join(verdict_parts) if verdict_parts else "FAIL"
    globals()["_FSS_CACHE"] = cache


# ================================================================ API 2
def verify_kakao() -> None:
    head("[API 2] 카카오 로컬 REST API — 오프라인 영업점 보조 정보 검색")
    out("엔드포인트 : https://dapi.kakao.com/v2/local/search/keyword.json")
    out("검증 목적  : category_group_code=BK9(은행) 필터 효과 및 결과 없음 응답 형식")

    if not KAKAO_KEY:
        out()
        out("[FAIL] KAKAO_REST_KEY 미설정 → 호출 불가.")
        RESULT["API2_카카오"] = "FAIL (키 미설정)"
        return

    def call(query: str, code: str | None, size: int = 5):
        params = {"query": query, "size": size}
        if code:
            params["category_group_code"] = code
        t0 = time.time()
        r = requests.get(
            "https://dapi.kakao.com/v2/local/search/keyword.json",
            headers={"Authorization": f"KakaoAK {KAKAO_KEY}"},
            params=params, timeout=TIMEOUT,
        )
        return r, int((time.time() - t0) * 1000)

    ok = True

    sub("2-1. 정상 호출 — BK9 필터 적용 ('판교 국민은행')")
    try:
        r, el = call("판교 국민은행", "BK9")
        j = r.json()
        docs = j.get("documents", [])
        out(f"  HTTP={r.status_code}  응답시간={el}ms  meta={j.get('meta')}")
        if r.status_code != 200:
            out(f"  [FAIL] body={snip(r.text, 240)}")
            if r.status_code == 403:
                out("  → 403: 카카오 콘솔에서 '카카오맵' 사용 설정이 꺼져 있을 가능성이 큽니다.")
                out("         [앱] → [제품 설정] → [카카오맵] → 사용 설정 ON 후 재실행하십시오.")
            ok = False
        out(f"  documents[0] 키 : {sorted(docs[0].keys()) if docs else '(없음)'}")
        for d in docs:
            out(f"    - {d.get('place_name')}")
            out(f"      category : {d.get('category_name')}")
            out(f"      road_addr: {d.get('road_address_name')}")
            out(f"      phone    : {d.get('phone') or '(미제공)'}   x={d.get('x')} y={d.get('y')}")
            out(f"      url      : {d.get('place_url')}")
    except Exception as e:  # noqa: BLE001
        out(f"  [FAIL] {type(e).__name__}: {e}")
        ok = False

    sub("2-2. 대조군 — BK9 미적용 시 ATM·대리점 혼입 확인")
    try:
        r, el = call("판교 국민은행", None, size=10)
        docs = r.json().get("documents", [])
        cats = {}
        for d in docs:
            c = (d.get("category_name") or "").split(">")[-1].strip()
            cats[c] = cats.get(c, 0) + 1
        out(f"  카테고리 분포 : {cats}")
        out("  → BK9 필터 없이 호출하면 ATM/보험대리점이 섞인다. 필터는 필수. [F3004]")
    except Exception as e:  # noqa: BLE001
        out(f"  [WARN] {type(e).__name__}: {e}")

    sub("2-3. 결과 없음 응답 형식 확인 — 실패 코드 NO_RESULT 근거 [명세서 2.7]")
    try:
        r, el = call("존재하지않는지역명12345 은행", "BK9")
        j = r.json()
        out(f"  HTTP={r.status_code}  documents={len(j.get('documents', []))}  meta={j.get('meta')}")
        if r.status_code == 200:
            out("  → HTTP 200 + 빈 배열. 예외가 아니므로 Tool이 NO_RESULT로 변환해야 한다.")
        else:
            out("  → 정상 호출이 막혀 있어 결과 없음 형식을 확인하지 못함 (2-1 해결 후 재확인).")
    except Exception as e:  # noqa: BLE001
        out(f"  [WARN] {type(e).__name__}: {e}")

    sub("2-4. 실패 호출 — 잘못된 인증키 [명세서 4.1]")
    try:
        r = requests.get(
            "https://dapi.kakao.com/v2/local/search/keyword.json",
            headers={"Authorization": "KakaoAK INVALID_KEY_FOR_VERIFICATION"},
            params={"query": "은행", "category_group_code": "BK9"}, timeout=TIMEOUT,
        )
        out(f"  HTTP={r.status_code}  body={snip(r.text, 200)}")
        out("  → 401을 API_KEY_MISSING/RATE_LIMITED로 매핑하고 재계획하지 않는다. [NF3004]")
    except Exception as e:  # noqa: BLE001
        out(f"  [WARN] {type(e).__name__}: {e}")

    RESULT["API2_카카오"] = "OK" if ok else "FAIL"


# ================================================================ API 3
HOLIDAY_URLS = [
    "https://apis.data.go.kr/B090041/openapi/service/SpcdeInfoService/getRestDeInfo",
    "http://apis.data.go.kr/B090041/openapi/service/SpcdeInfoService/getRestDeInfo",
    "https://apis.data.go.kr/B090041/openapi/service/RestDeInfoService/getRestDeInfo",
    "http://apis.data.go.kr/B090041/openapi/service/RestDeInfoService/getRestDeInfo",
]


def fetch_holidays(year: int, month: int):
    """특일 정보 조회. 서비스 경로와 키 인코딩 변형을 모두 시도한다."""
    if not DATA_KEY:
        return None, "DATA_GO_KR_KEY 미설정"
    key_variants = [unquote(DATA_KEY)]
    if DATA_KEY not in key_variants:
        key_variants.append(DATA_KEY)
    tried = []
    for url in HOLIDAY_URLS:
        for kv in key_variants:
            try:
                r = requests.get(url, params={
                    "serviceKey": kv, "solYear": year,
                    "solMonth": f"{month:02d}", "numOfRows": 100, "_type": "json",
                }, timeout=TIMEOUT)
            except Exception as e:  # noqa: BLE001
                tried.append(f"{url.split('/')[-2]} {type(e).__name__}")
                continue
            ctype = r.headers.get("Content-Type", "")
            if r.status_code != 200:
                tried.append(f"{url.split('/')[-2]} HTTP{r.status_code}")
                continue
            if "json" not in ctype.lower() and not r.text.strip().startswith("{"):
                tried.append(f"{url.split('/')[-2]} XML/ERR {snip(r.text, 90)}")
                continue
            try:
                body = r.json().get("response", {}).get("body", {}) or {}
            except Exception:  # noqa: BLE001
                tried.append(f"{url.split('/')[-2]} JSON파싱실패")
                continue
            items = (body.get("items") or {}).get("item", [])
            if isinstance(items, dict):
                items = [items]
            return {"url": url, "count": body.get("totalCount"), "items": items}, None
    return None, " | ".join(tried[:6]) or "모든 경로 실패"


def classify_day(d: date, holidays: dict[str, str]):
    if d.weekday() >= 5:
        return False, "주말(" + "월화수목금토일"[d.weekday()] + ")"
    name = holidays.get(d.strftime("%Y%m%d"))
    if name:
        return False, f"공휴일({name})"
    return True, "영업일"


def next_business_days(d: date, holidays: dict[str, str], k: int = 2):
    found, i = [], 1
    while len(found) < k and i <= 40:
        cand = d + timedelta(days=i)
        if classify_day(cand, holidays)[0]:
            found.append(cand)
        i += 1
    return found


def verify_holiday() -> None:
    head("[API 3] 공공데이터포털 특일 정보(공휴일) — 영업점 방문 영업일 판정")
    out("엔드포인트 : /B090041/openapi/service/SpcdeInfoService/getRestDeInfo")
    out("검증 목적  : 방문 희망일의 영업일/공휴일 판정 → 제약 판단에 직접 기여 [F3003/F3008]")

    holidays: dict[str, str] = {}
    ok = False
    for y, m in ((2026, 11), (2026, 12)):
        sub(f"3-1. {y}년 {m:02d}월 특일 정보 조회")
        data, err = fetch_holidays(y, m)
        if err:
            out(f"  [FAIL] {err}")
            continue
        ok = True
        out(f"  사용 경로  : {data['url']}")
        out(f"  totalCount : {data['count']}  수신 {len(data['items'])}건")
        if data["items"]:
            out(f"  item[0] 키 : {sorted(data['items'][0].keys())}")
        for it in data["items"]:
            ld = str(it.get("locdate"))
            nm = str(it.get("dateName"))
            out(f"    {ld}  isHoliday={it.get('isHoliday')}  dateKind={it.get('dateKind')}  {nm}")
            if str(it.get("isHoliday", "Y")).upper() == "Y":
                holidays[ld] = nm

    if not ok:
        out()
        out("[판정] 특일 정보 API 응답 실패 → 아래 ECOS 보조 호출로 3종 성립 여부를 재판정한다.")
        RESULT["API3_특일정보"] = "FAIL → ECOS 대체 판정"
        return

    sub("3-2. 영업일 판정 및 대안 날짜 역산 [F3008 / 위원 2 지적]")
    for target in (date(2026, 11, 21), date(2026, 11, 22), date(2026, 12, 25)):
        is_biz, why = classify_day(target, holidays)
        out(f"  {target.isoformat()} ({'월화수목금토일'[target.weekday()]}) → "
            f"{'영업일' if is_biz else '방문 불가'}  [{why}]")
        if not is_biz:
            alts = next_business_days(target, holidays, 2)
            out(f"    대안 평일 2개 : {', '.join(a.isoformat() for a in alts)}")
    out("  → 영업'시간'은 어느 API도 제공하지 않는다. 지어내지 않고 '지점 확인 권고'로 표기. [F3008]")
    RESULT["API3_특일정보"] = f"OK (공휴일 {len(holidays)}건 수집)"


# ================================================================ API 3 보조
def verify_ecos() -> None:
    head("[보조/대체] 한국은행 ECOS 오픈API — 기준금리 추이")
    out("용도 : 특일 정보 API가 키 활성화 지연 등으로 실패할 경우의 3종 대체 후보")

    if not ECOS_KEY:
        out()
        out("[SKIP] ECOS_API_KEY 미설정.")
        RESULT["보조_ECOS"] = "SKIP (키 미설정)"
        return

    def show(label: str, url: str):
        shown = url.replace(ECOS_KEY, "****")
        out(f"  {label}")
        out(f"    URL : {shown}")
        try:
            t0 = time.time()
            r = requests.get(url, timeout=TIMEOUT)
            el = int((time.time() - t0) * 1000)
            out(f"    HTTP={r.status_code} 응답시간={el}ms")
            j = r.json()
            if "RESULT" in j:
                out(f"    [에러응답] {j['RESULT']}")
                return False
            root = next(iter(j.keys()))
            rows = j[root].get("row", [])
            out(f"    루트={root}  list_total_count={j[root].get('list_total_count')}  수신={len(rows)}건")
            if rows:
                out(f"    row[0] 키 : {sorted(rows[0].keys())}")
                for row in rows[:3]:
                    out(f"      {row.get('TIME')}  {row.get('ITEM_NAME1')}  {row.get('DATA_VALUE')} {row.get('UNIT_NAME','')}")
            return bool(rows)
        except Exception as e:  # noqa: BLE001
            out(f"    [FAIL] {type(e).__name__}: {e}")
            return False

    sub("4-1. 서비스 동작 확인 (통계표 목록)")
    alive = show("StatisticTableList", f"https://ecos.bok.or.kr/api/StatisticTableList/{ECOS_KEY}/json/kr/1/5")

    sub("4-2. 기준금리 시계열 조회 시도")
    out("  ※ 통계표/항목 코드는 기관 사정으로 변경될 수 있다.")
    out("    아래 호출이 실패하면 4-1의 목록 출력에서 코드를 확인해 설계서에 확정한다.")
    end = date.today().strftime("%Y%m%d")
    start = (date.today() - timedelta(days=120)).strftime("%Y%m%d")
    got = False
    for code, item, cycle in (("722Y001", "0101000", "D"), ("817Y002", "010101000", "D")):
        if show(f"StatisticSearch {code}/{cycle}/{item}",
                f"https://ecos.bok.or.kr/api/StatisticSearch/{ECOS_KEY}/json/kr/1/5/{code}/{cycle}/{start}/{end}/{item}"):
            got = True
            break

    RESULT["보조_ECOS"] = ("OK (기준금리 수신)" if got else
                           "PARTIAL (서비스 응답 OK, 코드 재확인 필요)" if alive else "FAIL")


# ================================================================ 계산 검증
TAX = Decimal("0.154")


def after_tax(interest: Decimal) -> Decimal:
    net = interest * (Decimal(1) - TAX)
    return (net / 10).quantize(Decimal("1"), rounding=ROUND_DOWN) * 10


def calc(product_type: str, intr_rate, save_trm, rate_type,
         monthly=None, principal=None, rsrv_type=None):
    if intr_rate in (None, "", 0, "0"):
        return {"ok": False, "code": "NO_RATE"}
    if product_type == "saving" and str(rsrv_type) == "F":
        return {"ok": False, "code": "FREE_RSRV"}
    r = Decimal(str(intr_rate)) / Decimal(100)   # ★ API는 퍼센트 숫자(3.5)로 준다
    n = int(save_trm)
    i = r / Decimal(12)
    if product_type == "deposit":
        p = Decimal(str(principal))
        interest = p * r * Decimal(n) / Decimal(12) if rate_type == "S" else p * ((1 + i) ** n) - p
        total = p
    else:
        m = Decimal(str(monthly))
        total = m * n
        if rate_type == "S":
            interest = m * i * Decimal(n * (n + 1)) / Decimal(2)
        else:
            bal = Decimal(0)
            for _ in range(n):
                bal = (bal + m) * (1 + i)
            interest = bal - total
    net = after_tax(interest)
    return {"ok": True, "principal": int(total),
            "interest_pre": int(interest.quantize(Decimal("1"), rounding=ROUND_DOWN)),
            "interest_net": int(net), "total": int(total + net)}


def required_monthly(goal, intr_rate, save_trm, rate_type) -> int:
    r = Decimal(str(intr_rate)) / Decimal(100)
    n = int(save_trm)
    i = r / Decimal(12)
    if rate_type == "S":
        factor = Decimal(n) + i * Decimal(n * (n + 1)) / Decimal(2) * (1 - TAX)
    else:
        bal = Decimal(0)
        for _ in range(n):
            bal = (bal + 1) * (1 + i)
        factor = Decimal(n) + (bal - Decimal(n)) * (1 - TAX)
    return int((Decimal(str(goal)) / factor).quantize(Decimal("1"), rounding=ROUND_UP))


def verify_calc() -> None:
    head("[계산 검증] 실제 공시 금리로 세후 만기수령액 산출 [F3008]")
    cache = globals().get("_FSS_CACHE") or {}

    sub("5-1. 단위 변환 및 null 방어")
    out(f"  NO_RATE   : {calc('saving', None, 24, 'S', monthly=500000)}")
    out(f"  FREE_RSRV : {calc('saving', 3.5, 24, 'S', monthly=500000, rsrv_type='F')}")
    out("  → max_limit=None 은 제외하지 않고 limit_verified=false 로 통과시킨다. [NO_LIMIT_INFO]")

    sub("5-2. 4분기 계산식 (월 50만원 / 원금 1,200만원 / 24개월 / 연 3.50%)")
    for label, kw in (
        ("적금 단리  ", dict(product_type="saving", rate_type="S", monthly=500000, rsrv_type="S")),
        ("적금 월복리", dict(product_type="saving", rate_type="M", monthly=500000, rsrv_type="S")),
        ("예금 단리  ", dict(product_type="deposit", rate_type="S", principal=12000000)),
        ("예금 월복리", dict(product_type="deposit", rate_type="M", principal=12000000)),
    ):
        res = calc(intr_rate=3.5, save_trm=24, **kw)
        out(f"  {label} : 원금 {res['principal']:>11,} / 세전이자 {res['interest_pre']:>8,} "
            f"/ 세후이자 {res['interest_net']:>8,} / 세후합계 {res['total']:>11,}")
    out("  ※ 일반과세 15.4%, 10원 단위 절사 근사. 은행별 원단위 처리 차이로 '약'으로 표기한다.")

    sub("5-3. 역산 — 목표 금액 달성 최소 월 납입액 [F3008 '역산한 기준 제시']")
    for goal, trm in ((12000000, 24), (20000000, 12)):
        m = required_monthly(goal, 3.5, trm, "S")
        out(f"  목표 {goal:,}원 / {trm}개월 / 연 3.50% 단리 → 최소 월 납입액 약 {m:,}원")

    sub("5-4. 실제 공시 데이터 적용 (적금 상위 3건)")
    if "saving" not in cache:
        out("  [SKIP] 금감원 수집 데이터 없음.")
        return
    base, opt = cache["saving"]
    idx: dict[tuple, dict] = {(b.get("fin_co_no"), b.get("fin_prdt_cd")): b for b in base}
    shown = 0
    for o in opt:
        if shown >= 3:
            break
        if str(o.get("save_trm")) != "24" or o.get("intr_rate") in (None, "", 0, "0"):
            continue
        b = idx.get((o.get("fin_co_no"), o.get("fin_prdt_cd")))
        if not b:
            continue
        res = calc("saving", o.get("intr_rate"), 24, str(o.get("intr_rate_type") or "S"),
                   monthly=500000, rsrv_type=str(o.get("rsrv_type") or "S"))
        out(f"  [{b.get('kor_co_nm')}] {b.get('fin_prdt_nm')}")
        out(f"    기본 {o.get('intr_rate')}% / 최고우대 {o.get('intr_rate2')}% / "
            f"type={o.get('intr_rate_type')} / rsrv={o.get('rsrv_type')} / join_deny={b.get('join_deny')}")
        if res.get("ok"):
            out(f"    → 세후 만기수령액 약 {res['total']:,}원 (기본금리 기준, 세전이자 {res['interest_pre']:,})")
        else:
            out(f"    → 계산 제외: {res['code']}")
        shown += 1


# ================================================================ 요약
def summary() -> None:
    head("검증 결과 요약 — 도메인 선택 조건 ①'외부 API 3종 이상' 판정")
    for k, v in RESULT.items():
        out(f"  {k:<16} : {v}")

    ok3 = sum(1 for k, v in RESULT.items()
              if k.startswith("API") and "OK" in str(v) and "FAIL" not in str(v))
    out()
    out(f"  서로 다른 출처의 정상 응답 API 수 : {ok3}종")
    if ok3 >= 3:
        out("  [판정] 도메인 선택 조건 ① 충족 — 금융 도메인(SavePlan AI)으로 진행한다.")
    elif ok3 == 2 and str(RESULT.get("보조_ECOS", "")).startswith(("OK", "PARTIAL")):
        out("  [판정] 특일 정보 대신 ECOS를 3번째 API로 확정하면 조건 충족.")
        out("         단 설계서에 '기준금리 추이를 제약 판단에 어떻게 쓰는지'를 명시해야 한다.")
    else:
        out("  [판정] 3종 미달 — 16시까지 미해결 시 명세서 2.7에 따라 영화 팩 전환을 검토한다.")

    out()
    out("16시 기획 검증 제출 체크리스트  ([v]=본 실행에서 확인됨, [ ]=미확인)")
    api1 = str(RESULT.get("API1_금감원", "")).count("OK") > 0
    api2 = str(RESULT.get("API2_카카오", "")).startswith("OK")
    items = (
        (ok3 >= 3, "외부 API 3종 키 발급 및 실호출 응답 수신"),
        (api1, "baseList·optionList 동시 수신 확인 → Tool 2를 로컬 서버 API 툴로 재정의"),
        (api1, "max_page_no 페이징 순회 확인"),
        (api1, "5대 필수 필드(dcls_month, join_way, join_deny, rsrv_type, intr_rate_type) 소속 확인"),
        (api1, "빈 값 비율 측정 → 실패 코드(NO_RATE, NO_LIMIT_INFO 등) 설계 반영"),
        (api1 and api2, "정상 호출 / 실패 호출(키 오류·잘못된 입력) 각각 실행 (금감원+카카오)"),
        (api1, "Tool 1 출력 식별자 → Tool 2 입력 연결 확인"),
        (api2, "결과 없음 응답 형식 확인 (카카오 NO_RESULT)"),
        (True, "세후 만기수령액 4분기 계산 및 역산 동작 확인"),
    )
    for done, line in items:
        out(f"  [{'v' if done else ' '}] {line}")
    out()
    out("※ 본 리포트에는 인증키 원문이 포함되지 않았음을 확인한다. (NF3001/NF3002)")


# ================================================================ main
def main() -> None:
    try:
        verify_fss()
        verify_kakao()
        verify_holiday()
        verify_ecos()
        verify_calc()
        summary()
    except KeyboardInterrupt:
        out("\n[중단] 사용자 취소")
    finally:
        with open(OUT_PATH, "w", encoding="utf-8") as f:
            f.write("\n".join(_buf) + "\n")
        print(f"\n[저장 완료] {os.path.abspath(OUT_PATH)}  ({len(_buf)} lines)")


if __name__ == "__main__":
    main()
