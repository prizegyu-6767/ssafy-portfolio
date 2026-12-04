# SavePlan AI — Claude Code 단계별 프롬프트

> 사용법: **한 단계 = 한 프롬프트.** 단계가 끝나면 결과를 확인하고 커밋한 뒤 `/clear`로 대화를 비우고 다음 단계로 넘어간다.
> `CLAUDE.md`에 규칙이 다 들어 있으므로 프롬프트에서 규칙을 반복하지 않아도 된다.
> 큰 단계(2·4·5·6)는 **Shift+Tab으로 Plan 모드**를 켜고 계획부터 받은 뒤 승인하면 실수가 줄어든다.

---

## 0단계 — 준비 (사람이 직접)

1. 저장소 루트에 다음을 둔다.
   ```
   CLAUDE.md
   PROMPTS.md
   verify_apis.py
   verify_llm.py
   .env                         # 키 5개 (FSS, KAKAO, DATA_GO_KR, OPENAI_API_KEY, OPENAI_BASE_URL, LLM_MODEL)
   docs/요구사항명세서.pdf
   docs/종합보고서.pdf
   docs/마스터_설계서_v2.md
   docs/verify_output.txt
   ```
2. `.gitignore`에 `.env`, `__pycache__/`, `*.db`, `.venv/`를 넣고 첫 커밋한다.
3. 터미널에서 `claude` 실행.

---

## 1단계 — 문서 숙지 + 뼈대 (약 20분)

```
docs/ 폴더의 요구사항명세서.pdf, 마스터_설계서_v2.md, verify_output.txt를 읽어줘.
아직 기능 코드는 쓰지 말고 아래만 해줘.

1. 설계서와 명세서를 비교해서 서로 어긋나거나 설계서에 빠진 필수 요구사항(F3001~F3019, NF3001~NF3007)이 있으면 목록으로 알려줘.
2. CLAUDE.md의 디렉터리 구조대로 빈 파일과 __init__.py를 만들어줘.
3. CLAUDE.md의 버전 그대로 requirements.txt를 만들고 pytest도 추가해줘.
4. .env.example을 만들어줘 (값은 비우고 키 이름만).
5. backend/main.py에 GET /api/health 하나만 만들어서 uvicorn으로 뜨는지 확인해줘.

끝나면 만든 파일 목록과 실행 방법을 알려줘.
```

**확인**: `uvicorn backend.main:app --reload` → `http://localhost:8000/docs`에서 health가 보이면 통과.

---

## 2단계 — Tool 4종 + 공통 스키마 (F3001~F3004)

```
설계서 §2(Tool 아키텍처) 전체를 구현해줘.

- tools/schema.py: 공통 응답 형식 ok/data/meta/error를 만드는 헬퍼 함수
- tools/errors.py: 설계서 §2.6의 ToolError Enum과 사용자 노출 메시지
- tools/fss.py: search_saving_products — 금감원 정기예금/적금 조회.
  max_page_no까지 순회, err_cd로 성공 판정, baseList+optionList를 세션 캐시에 적재,
  meta에 dcls_month와 "공시 기준월이 조회일과 다를 수 있음" 추정 고지를 담아줘.
- tools/cache.py: get_product_detail — 로컬 서버 API 툴. 캐시에서 (fin_co_no, fin_prdt_cd, save_trm)으로 옵션을 찾음. 외부 호출 금지.
- tools/kakao.py: search_bank_branches — BK9 필수, 결과 없음은 NO_RESULT, meta.same_name.region이 2개 이상이면 AMBIGUOUS_REGION, 401/403은 API_KEY_MISSING.
- tools/holiday.py: check_business_day — 특일정보 API로 공휴일을 받아 주말·공휴일 판정. 공휴일 없는 달 0건은 정상.
- tools/registry.py: 이름·설명·입력 스키마로 등록. 설명은 "언제 쓰는지"로 적어줘 (설계서 §2.1 표).

테스트는 docs/verify_output.txt의 실제 응답 모양으로 mock을 만들어서
각 Tool의 정상/실패(잘못된 키, 결과 없음, 빈 값) 케이스를 pytest로 작성해줘.
마지막에 실제 키로 Tool 4개를 한 번씩 호출하는 scripts/try_tools.py도 만들어줘.
```

**확인**: `pytest -q` 통과 + `python scripts/try_tools.py`에서 4개 모두 `ok: True`.

---

## 3단계 — 계산·게이트·영업일 (F3008)

```
설계서 §3을 구현해줘.

- agent/calc.py: calc_maturity, required_monthly, achievable_goal (설계서 코드 그대로 출발)
- agent/eligibility.py: gate() — join_deny 2/3 처리, join_way 영업점 게이트
- agent/business_day.py: classify_day, next_business_days

테스트로 설계서 §3.3 검산표 4줄(적금 단리 437,500 / 월복리 447,441 / 예금 단리 840,000 / 월복리 868,786)과
역산 왕복(목표 1,200만원/24개월/3.5% → 485,040원 → 다시 계산하면 12,000,010원)을 그대로 검증해줘.
intr_rate None, rsrv_type F, max_limit None, join_deny 2/3, 영업점 없는 join_way 케이스도 넣어줘.
```

**확인**: 검산표 숫자가 테스트에서 정확히 일치.

---

## 4단계 — 이벤트 + 로깅 Agent + 로그 저장 (F3012~F3014)

```
설계서 §6을 구현해줘.

- events/bus.py: EventBus — session별 seq 증가, 구독자 예외는 삼키고 경고 로그만
- events/schema.py: 이벤트 타입 NODE_ENTER/NODE_EXIT/TOOL_CALL/TOOL_RESULT/LLM_DECISION/REPLAN/ERROR
- agent/logging_agent.py: 이벤트를 받아 SQLite execution_logs에 그대로 저장. LLM import 금지.
- db/schema.sql, db/repository.py: execution_logs 테이블 (PK: session_id, seq)
- TOOL_CALL의 args에서 auth/serviceKey/Authorization 값은 마스킹

테스트:
1. 구독자가 없어도 publish가 에러 없이 끝나는지
2. 구독자가 예외를 던져도 publish가 에러 없이 끝나는지
3. 두 세션의 로그가 섞이지 않고 seq 순으로 저장되는지
4. logging_agent.py 파일 안에 openai/langchain 문자열이 없는지
```

---

## 5단계 — LangGraph 메인 Agent (F3005~F3011)

> Plan 모드 권장

```
설계서 §5를 구현해줘. 이 단계가 제일 크니까 먼저 계획을 보여주고 내가 승인하면 진행해줘.

- agent/state.py: AgentState, Conditions (설계서 §5.2)
- agent/nodes.py: analyze / clarify / plan / execute / judge / replan / respond
  - analyze: LLM으로 조건 추출 + 의도 분류. 결과와 이유를 LLM_DECISION 이벤트로 발행
  - clarify: 조건 1개 이하면 되묻기
  - plan: 필요한 Tool과 순서 결정. 인사/개념 질문은 Tool 없이 바로 respond
  - execute: Tool 호출, 실패해도 tool_failures에 기록하고 계속
  - judge: gate → calc_maturity → 제약 비교, 제외 사유를 excluded에 기록
  - replan: 후보 0건일 때만, 캐시만 써서 1차 기간 확장 → 2차 필요 월납입 역산 → 3차 달성 가능액 역산. 상한 3회
  - respond: 설계서 §3.6 응답 포맷 + finalize()
- agent/respond.py: finalize() 면책 문구 강제
- agent/graph.py: 노드와 조건부 엣지 연결, 그래프 구조를 출력하는 함수도 만들어줘 (명세서 4.2 캡처용)
- 모든 노드 진입/종료에 이벤트 발행

scripts/run_scenarios.py를 만들어서 설계서 §4의 대표 요청 6개를 순서대로 실행하고
각 요청의 최종 응답, Tool 호출 순서, 재계획 횟수를 출력해줘.
```

**확인**: 요청 2는 재계획 발생, 요청 3은 상한 3회 도달 후 중단, 요청 5는 Tool 0회, 요청 6은 되묻기.

---

## 6단계 — 대화 맥락 유지 (F3010)

```
설계서 §5.5를 구현해줘. agent/memory.py에 세션별 대화 맥락을 보관하고,
후속 요청에서 바뀐 조건만 갱신하게 해줘. Tool 원본 JSON은 보관하지 마.

테스트 시나리오:
1. "2년 안에 1,200만원, 월 50만원, 강남에서 상담" 실행
2. "지역만 판교로 바꿔줘" 실행
→ 목표·기간·월납입은 유지, region만 판교, 금감원은 캐시 사용(외부 재호출 0회), 카카오만 다시 호출되는지 확인
```

---

## 7단계 — FastAPI (F3015~F3017, NF3002)

```
설계서 §7, §8을 구현해줘.

- routers/chat.py: POST /api/chat — 응답에 reply, steps, tool_calls, replan_count, replan_trace, candidates, excluded 포함
- routers/plans.py: GET 목록 / POST 저장 / GET 상세 / PUT 수정 / DELETE 삭제
  저장·수정 시 같은 날 시간 겹침이면 저장은 하고 conflict_warning 반환, 영업일 아니면 business_day_warning 반환
- routers/logs.py: GET 목록 / GET 세션 상세 / DELETE 만. PUT·PATCH 절대 만들지 마
- main.py: 전역 예외 핸들러 2개(Exception, RequestValidationError), CORS, /api/health는 키 존재 여부만 true/false
- 요청·응답은 모두 Pydantic 모델

pytest로: 시간 겹치는 계획 저장 시 200 + conflict_warning, 로그 PUT 요청 시 405,
서버 내부 에러 시 응답 본문에 Traceback 문자열이 없는지 확인해줘.
```

**확인**: `/docs` 화면 캡처 (명세서 4.5 증빙).

---

## 8단계 — 프론트엔드 (F3018~F3019)

```
설계서 §9를 구현해줘. HTML/CSS/JavaScript만, 빌드 도구 없이.

- frontend/index.html: 대화 화면. 왼쪽 채팅, 오른쪽 실행 과정 타임라인.
  타임라인은 단계·Tool 호출을 순서대로, 재계획 지점은 🔄 와 배경색으로 구분, 처리 중엔 스피너.
  Tool 실패는 ❌ + 코드, /api/health에서 키가 없으면 상단에 설정 안내 배너.
  후보 카드에 "이 계획 저장" 버튼.
- frontend/plans.html: 계획 목록(날짜순), 상세, 수정 폼, 삭제, 충돌 경고 배지. 수정·삭제 후 목록 즉시 갱신.
- js/api.js에 fetch 래퍼 하나로 모으고, 에러는 사용자용 문구만 보여줘.
- 금액은 천 단위 콤마, 세후 금액 앞에 "약", 공시 기준월 표시.

백엔드에서 frontend 폴더를 정적 파일로 서빙하게 해줘.
```

---

## 9단계 — 대표 시나리오 검증 기록 (명세서 4.7)

```
scripts/run_scenarios.py를 실제 키로 돌려서 docs/검증결과.md를 만들어줘.
요청마다: 최종 응답 / 실행 로그(단계·Tool 호출·재계획 여부) / 기대 동작 / 실제 동작 / 차이와 원인.
대표 요청 1건의 전체 실행 로그와 재계획 사례 1건은 docs/실행로그샘플.json으로 따로 저장해줘.
그리고 명세서 4.1~4.8 확인 항목을 표로 만들어서 각 항목을 어떤 테스트·스크립트·캡처로 증명하는지 적어줘.
```

---

## 10단계 — README + 제출 점검 (명세서 6장)

```
README.md를 명세서 6장 8) 항목대로 작성해줘:
프로젝트 개요, 실행 방법, 필수/심화 기능 구분, API 키 발급 절차
(금감원 finlife 개인 신청 / 카카오 REST API 키 + 카카오맵 사용 설정 ON / 공공데이터포털 특일정보 Decoding 키 / GMS),
외부 API 출처와 이용 조건.

그다음 제출 전 점검을 해줘:
- 저장소 전체에서 API 키처럼 보이는 문자열 검색 (git grep)
- .env가 커밋 이력에 있는지 확인
- 명세서 4.9 제출 전 점검 목록과 6장 산출물 목록 대비 빠진 것
```

---

## 11단계 — 심화 F3022 RAG 검색 Tool (필수 전부 끝난 뒤에만)

```
F3001~F3019가 모두 동작하는 걸 확인했어. 심화로 F3022를 하자.
2회차에서 만든 Chroma Vector DB(금융 문서) 경로는 ○○○이야.

- tools/rag.py: search_finance_docs — 로컬 서버 API 툴. 색인 없으면 NO_INDEX.
- Tool 설명은 "금리·상품 조회가 아니라 금융 개념·제도 질문(예금자보호, 비과세, 단리/복리 차이 등)일 때"로.
- 응답에 근거 문서와 출처를 함께 표시.
- 기존 필수 기능 결과가 바뀌지 않는지 run_scenarios.py로 전후 비교해줘.
```

---

## 막혔을 때 쓰는 프롬프트

**에러가 났을 때**
```
아래 에러가 났어. 원인을 먼저 설명하고, 고치기 전에 어떻게 고칠지 알려줘.
[에러 메시지 전체 붙여넣기]
```

**결과가 이상할 때**
```
"[입력한 요청]"을 넣었더니 [실제 결과]가 나왔는데 [기대 결과]여야 해.
실행 로그(GET /api/logs/{session_id})를 보고 어느 노드에서 틀어졌는지 먼저 찾아줘.
```

**코드를 이해하고 싶을 때**
```
agent/nodes.py의 judge 노드가 어떻게 동작하는지 초보자도 알 수 있게 설명해줘. 코드는 고치지 마.
```

**명세 위반 점검**
```
지금까지 만든 코드를 CLAUDE.md의 절대 규칙 26개 기준으로 점검해서, 어긴 곳을 파일:줄번호로 알려줘. 고치지는 말고 목록만.
```

---

## 팀 작업 팁

- 단계마다 브랜치를 따고, 끝나면 `pytest -q` 통과 확인 후 머지한다.
- Claude가 만든 diff는 반드시 읽고 승인한다. 특히 `calc.py`, `respond.py`, `routers/logs.py`.
- 2~3단계는 서로 독립이라 두 사람이 나눠 진행할 수 있다. 5단계부터는 순서대로.
- 대화가 길어져 Claude가 앞의 규칙을 잊는 것 같으면 `/clear` 후 "CLAUDE.md 다시 읽고 이어서 해줘"로 재시작한다.
