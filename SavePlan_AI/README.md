# SavePlan AI

목표 금액 저축(예·적금) 및 가입 상담 일정 플래너 — SSAFY AI 코어 프로젝트 3회차 (Agent 기반 도메인 플래너 서비스)

사용자의 **목표 금액 · 저축 기간 · 월 납입 여력 · 희망 방문 일정**을 대화로 받아, 금융감독원 공시 데이터로 실제 적금 상품의 **세후 만기수령액**을 코드로 계산해 목표 달성 가능 여부를 판단하고, 영업일과 영업점까지 포함한 저축 실행 계획을 만들어 저장·관리합니다.

> ⚠️ 금융 도메인입니다. 모든 응답에 "전문가의 조언을 대신하지 않으며 실제 금리·한도·영업시간은 금융회사에서 확인"하라는 안내가 코드(`finalize()`)에서 강제로 붙습니다.

## 실행 방법

```bash
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env            # 그리고 .env에 키 입력 (아래 "API 키")
uvicorn backend.main:app --reload
```

- 화면: http://localhost:8000 (대화) · http://localhost:8000/plans.html (저장한 계획)
- API 문서: http://localhost:8000/docs
- 테스트: `pytest -q` (외부 호출 없이 mock으로 동작)
- 외부 API 3종 점검: `python verify_apis.py` · LLM 연결 점검: `python verify_llm.py`
- Tool 4종 실호출: `python -m scripts.try_tools`
- 대표 시나리오 7종 실행·검증 기록 생성: `python -m scripts.run_scenarios` → `docs/검증결과.md`

## 기능

### 필수 (F3001~F3019)
| 영역 | 내용 |
|---|---|
| Tool | 외부 API 툴 3종(`search_saving_products`, `search_bank_branches`, `check_business_day`) + 로컬 서버 API 툴 1종(`get_product_detail`, 세션 캐시 조회). 모든 Tool은 예외 대신 `{ok:false, error:{code,message}}` 반환 |
| Agent | LangGraph: analyze → clarify → plan → execute → judge → (replan) → respond. 조건 부족 시 Tool 호출 전 되묻기, 후보 0건일 때만 최대 3회 재계획(캐시만 사용), 대화 맥락 유지 |
| 판단 | 기본금리(`intr_rate`)로만 세후 수령액 계산(15.4%, 10원 절사 근사), 우대금리는 상한만 표기, 우대조건 원문 그대로 표시, 자유적립식은 옵션 단위 제외, 영업점 가입 불가 상품에는 지점 미결합, 영업일 판정 |
| 로깅 | EventBus 발행 → 로깅 서브 Agent가 구독해 SQLite `execution_logs`에 저장 (LLM 미사용). 조회·삭제만 제공, 수정 API 없음 |
| 계획 | 저장·조회·수정·삭제, 같은 날짜 시간 겹침은 저장하되 경고 |
| 서버·화면 | FastAPI(Pydantic 모델, 전역 예외 핸들러) + HTML/CSS/JS 대화·계획 관리 화면, 실행 과정 타임라인(재계획 구분) |

### 심화
선택하지 않음 (필수 기능 완료 후 F3022 RAG 검색 Tool 착수 예정).

## 디렉터리
```
backend/  main.py · routers/(chat, plans, logs) · agent/(graph, nodes, state, calc, eligibility,
          business_day, memory, respond, llm, logging_agent) · tools/ · events/ · db/ · tests/
frontend/ index.html · plans.html · css/ · js/
docs/     마스터_설계서_v2.md · verify_output.txt · 검증결과.md · 검증항목표.md · 실행로그샘플.json
scripts/  try_tools.py · run_scenarios.py
```

## API 키 발급·설정

`.env` 파일(저장소에 올리지 않음, `.gitignore` 등록)에 아래를 넣습니다. 키는 화면·응답·로그에 노출되지 않습니다.

| 변수 | 발급처 | 비고 |
|---|---|---|
| `FSS_API_KEY` | https://finlife.fss.or.kr → 오픈API 인증키 신청 | 금융감독원 금융상품한눈에 |
| `KAKAO_REST_KEY` | https://developers.kakao.com → 내 애플리케이션 → 앱 → 플랫폼 키 → REST API 키 | **반드시 "카카오맵 사용 설정"을 ON** (OFF면 403) |
| `DATA_GO_KR_KEY` | https://www.data.go.kr/data/15012690/openapi.do → 활용신청 → 마이페이지 → 일반 인증키 **Decoding** | 한국천문연구원 특일 정보 |
| `OPENAI_API_KEY` / `OPENAI_BASE_URL` / `LLM_MODEL` | SSAFY GMS (https://gms.ssafy.io/web/) | OpenAI 호환. 예: `gpt-4o-mini` |

키가 비어 있으면 서버는 뜨지만 대화 화면 상단에 설정 안내 배너가 표시됩니다 (`GET /api/health`는 키 존재 여부 true/false만 반환).

## 외부 API 출처와 이용 조건 (NF3007)

| API | 운영 기관 | 제공 정보 | 일일 호출 한도 | 약관 |
|---|---|---|---|---|
| 금융상품한눈에 (정기예금·적금) | 금융감독원 | 상품 목록, 금리, 기간, 한도, 가입 조건, 우대 조건 | 개인 이용형태 **1일 10,000건** (약관 제7조 ④, 1회 100건씩 페이징) | [오픈API 이용약관 (인증키 신청 화면)](https://finlife.fss.or.kr/finlife/api/finlifeApiKey/list.do?menuNo=700034) |
| 로컬 (키워드 장소 검색) | 카카오 | 영업점명, 도로명 주소, 대표번호, 카카오맵 URL, 좌표 | 무료 **일 100,000건** (전체 API 월 3,000,000건, 계정의 첫 번째 카카오맵 활성화 앱에만 무료) — [쿼터 문서](https://developers.kakao.com/docs/latest/ko/getting-started/quota) | https://developers.kakao.com/terms |
| 특일 정보 | 한국천문연구원 / 공공데이터포털 | 공휴일 날짜·명칭·공휴일 여부 | 개발계정 **10,000건** (운영계정은 활용사례 등록 후 증량 신청) | [API 상세](https://www.data.go.kr/data/15012690/openapi.do) — 이용허락범위 제한 없음, 무료 · 공공데이터포털 이용약관 |

> 한도·약관은 2026-11-19 각 기관 공식 문서 기준입니다. 한도는 바뀔 수 있으므로 실제 사용량은 각 콘솔(카카오 [통계]>[쿼터], 공공데이터포털 마이페이지)에서 확인합니다.

**캐시와 저장 정책 (약관 준수)**
- 금감원 상품 목록: 대화(세션)별 메모리 캐시만 쓰고 1시간 뒤 버립니다. 재계획·후속 요청은 이 캐시만 써서 외부 호출 0회입니다. 약관 제9조 ③(정보 복제·저장 금지)에 따라 대화를 넘어 공유하는 캐시나 디스크 저장은 하지 않습니다.
- 카카오 지점 검색: 카카오맵 이용 정책(결과 데이터 별도 저장 금지)에 따라 캐시하지 않고 매번 실시간으로 호출합니다. 계획에는 지점 정보 대신 사용자가 말한 **방문 지역**만 저장하고, 지점은 계획 화면의 "지점 찾기" 버튼으로 그때그때 다시 조회합니다.
- 공휴일: 월 단위 30일 캐시 (이용허락범위 제한 없음).
- 저장한 계획에는 사용자가 고른 상품의 금리·공시월을 근거로 함께 남깁니다. 공시 데이터를 복제하는 것이 아니라 사용자 본인의 계획 기록이며, 화면에 공시 기준월과 출처를 표시합니다.

**데이터 표기 의무**: 금융상품한눈에는 공시 자료이므로 모든 응답에 공시 기준월(`dcls_month`)을 표기합니다. 금감원 약관 제9조 ④에 따라 화면에는 "금융상품통합비교공시시스템(금융감독원) 금융회사 상품정보"를 사용한 결과임을 밝힙니다. 카카오 `phone`은 지점 직통이 아닌 **대표번호**로 라벨링합니다.

## 산출물 위치

요구사항 정의서 · Agent 설계 문서 · Tool 정의서 · API 명세서는 `docs/마스터_설계서_v2.md` 한 파일에 장(§)별로 들어 있습니다. 아래 표에서 각 산출물이 있는 곳을 찾을 수 있습니다.

| # | 산출물 (명세서 6장) | 위치 |
|---|---|---|
| 1 | 요구사항 정의서 | `docs/마스터_설계서_v2.md` §1 도메인 확정·선택 조건 충족 근거(외부 API 목록, 제약 있는 요청 예시, 저장할 결과물) · §11 비기능 요구사항 · §13 요구사항 추적표(F3001~F3019, NF3001~NF3007) |
| 1-1 | 기획 검증 결과 | `docs/마스터_설계서_v2.md` §12 (외부 API 호출 확인, Tool 출력 구조 대조, 설계 시험) · `docs/verify_output.txt` · `verify_llm_output.txt` · 설계 변경 내역: `docs/검증항목표.md` 하단 "설계서와 달라진 점" |
| 2 | Agent 설계 문서 | `docs/마스터_설계서_v2.md` §5 LangGraph 실행 흐름(노드·`AgentState`·되묻기·재계획 조건과 상한·Memory 범위) · §3 제약 판단 계산 · §6 로깅 서브 Agent와 이벤트 흐름 |
| 3 | Tool 정의서 | `docs/마스터_설계서_v2.md` §2 (2.1 Tool 목록·구분, 2.2 입출력 연결, 2.5 공통 응답 형식, 2.6 실패 코드) · 등록·확장 방법: 아래 "Tool 등록·확장 방법" |
| 4 | API 명세서 | `docs/마스터_설계서_v2.md` §8.1 · 서버 실행 후 http://localhost:8000/docs · `docs/screenshots/02_API문서_docs.png` |
| 5 | 검증 결과 | `docs/검증항목표.md`(명세서 4장 항목별 증명) · `docs/검증결과.md`(대표 시나리오 7종) · `docs/scenario_results.json` · `docs/screenshots/` |
| 5-1 | 실행 로그 샘플 | `docs/실행로그샘플.json` (`sample_full_run`: 대표 요청 1건 전체, `sample_replan`: 재계획 사례) |
| 7 | 구현 소스코드 | `backend/`(FastAPI·Agent·Tool·이벤트·DB·테스트) · `frontend/`(HTML/CSS/JS) · `scripts/` |
| 8 | README.md | 이 파일 |

> 심화 기능은 선택하지 않았습니다(필수 기능 F3001~F3019만 구현).

## Tool 등록·확장 방법

Tool은 `backend/tools/registry.py`의 `TOOLS` 딕셔너리에 이름을 키로 등록합니다.

```python
"tool_name": {
    "kind": "external",            # 외부 API 툴: external / 로컬 서버 API 툴: local
    "fn": module.function,          # 실제 실행 함수 (LLM에는 넘기지 않음)
    "description": "언제 쓰는지",   # 기능이 아니라 사용 시점을 적는다 (명세서 2.3)
    "parameters": {...},            # JSON Schema 입력 스키마
}
```

- LLM에는 `tool_specs()`로 이름·설명·입력 스키마만 넘기고, 실행은 `call_tool()`이 맡습니다.
- 새 Tool의 실행 함수는 예외를 밖으로 던지지 않고 `tools/schema.py`의 `ok()` / `fail()` 공통 응답 형식으로 반환해야 합니다. 실패 코드는 `tools/errors.py`의 `ToolError`에서 고릅니다. 등록되지 않은 이름이나 잘못된 인자(`TypeError`)는 `call_tool()`이 `INVALID_INPUT` 실패 응답으로 바꿉니다.
- API 키는 `os.getenv`로만 읽고 `.env.example`에 변수 이름을 추가합니다.
- `session_id`처럼 LLM이 정하면 안 되는 값은 스키마에 넣지 않고 `call_tool()`에서 주입합니다(`_NEEDS_SESSION`).
- 추가한 뒤 `backend/tests/test_tools.py`에 정상 호출 1건과 실패 호출(잘못된 입력, 키 없음) 테스트를 추가합니다.

## 보안 점검 (NF3001)

- 저장소에는 `.env`, `.venv/`, `saveplan.db`, `.pytest_cache/`, `__pycache__/`를 넣지 않습니다(`.gitignore` 등록). 키는 `.env.example`을 복사해 각자 채웁니다.
- 점검 명령: `git grep -nE "(auth=|KakaoAK |serviceKey=|sk-)[A-Za-z0-9]{10,}"` → 결과 0건이어야 합니다.

## 설계 문서
- 설계: `docs/마스터_설계서_v2.md` · 구현 중 달라진 점: `docs/검증항목표.md` 하단
- 검증: `docs/검증결과.md`(대표 시나리오 7종 실행 결과), `docs/실행로그샘플.json`(전체 실행 로그 + 재계획 사례), `docs/검증항목표.md`(명세서 4장 항목별 증명)
