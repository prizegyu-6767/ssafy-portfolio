# SavePlan AI — Claude Code 작업 지침

이 파일은 Claude Code가 매 세션 시작 시 자동으로 읽는다. 여기 적힌 규칙은 모든 작업에 우선 적용한다.

## 프로젝트

- **서비스**: SavePlan AI — 목표 금액 저축(예·적금) 및 가입 상담 일정 플래너
- **과제**: SSAFY AI 코어 프로젝트 3회차, Agent 기반 도메인 플래너 서비스 (3일)
- **팀 역량**: 백엔드·프론트 모두 초보. 코드를 바꿀 때마다 **무엇을 왜 바꿨는지 한국어로 짧게 설명**한다.

## 기준 문서 (작업 전 반드시 참조)

| 파일 | 내용 | 우선순위 |
|---|---|---|
| `docs/AI코어프로젝트_3회차_요구사항정의서.pdf` | 과제 공식 명세 (F3001~F3023, NF3001~NF3007) | **최우선** — 충돌 시 이 문서가 이긴다 |
| `docs/마스터_설계서_v2.md` | 확정 설계 (Tool·계산식·그래프·DB·API) | 구현의 기준 |
| `docs/SavePlanAI_프로젝트_종합보고서.pdf` | 요약·검증 결과·로드맵 | 참고 |
| `docs/verify_output.txt` | 외부 API 실호출 결과 (실제 응답 필드) | 필드명은 여기서 확인 |

설계서와 명세서가 다르면 **임의로 고치지 말고 차이를 알려준 뒤 물어본다.**

## 기술 스택 (버전 고정 — 명세서 1.2 필수 라이브러리)

```
langgraph==1.2.10
langchain==1.3.14
langchain-openai==1.4.3
langchain-core==1.6.0
langchain-text-splitters==1.1.2
openai==2.54.0
python-dotenv==1.2.3
requests==2.34.2
langsmith==0.10.17
typing-extensions==4.16.0
fastapi==0.141.1
uvicorn[standard]==0.52.4
pydantic==2.13.5
chromadb==1.5.9
```

Python 3.10+, SQLite, 프론트는 HTML/CSS/JavaScript (빌드 도구 없이).
LLM은 SSAFY GMS를 OpenAI 호환으로 쓴다: `ChatOpenAI(api_key=OPENAI_API_KEY, base_url=OPENAI_BASE_URL, model=LLM_MODEL)`.

## 디렉터리 구조 (설계서 §8.3)

```
backend/
  main.py                  # FastAPI 앱, 전역 예외 핸들러, CORS
  routers/ chat.py plans.py logs.py
  agent/   graph.py state.py nodes.py calc.py eligibility.py
           business_day.py memory.py respond.py logging_agent.py
  tools/   registry.py schema.py errors.py fss.py kakao.py holiday.py cache.py
  events/  bus.py schema.py
  db/      schema.sql repository.py
  tests/
frontend/  index.html plans.html css/ js/
docs/
```

## 절대 규칙 — 어기면 감점 또는 금융 오안내

### 금리·계산 (F3008)
1. 세후 만기수령액은 **기본금리 `intr_rate`로만** 계산한다. `intr_rate2`(최고우대금리)는 "최대 가능 금리"로 따로 표기만 한다.
2. 우대조건 `spcl_cnd`는 **원문 그대로** 보여준다. 요약·해석·충족 여부 판단 금지.
3. API의 금리는 퍼센트 숫자(`3.5`)다. 계산 전에 **반드시 `/100`**.
4. 계산은 `Decimal`로 한다. 세금 15.4%, 10원 단위 절사, 사용자에게는 "약"을 붙인다.
5. 자유적립식(`rsrv_type == "F"`)은 계산하지 않는다(`FREE_RSRV`). **상품이 아니라 옵션 단위로** 제외한다.
6. `max_limit`이 `None`이면 제외하지 않고 "한도 미공시"로 통과시킨다(`NO_LIMIT_INFO`).
7. 영업시간·창구 대기시간·예약 확정·개인별 우대 적용 결과는 **어떤 API도 주지 않는다. 지어내지 않는다.**

### 외부 API (F3001~F3004)
8. 금감원 API는 **실패해도 HTTP 200**이다. 성공 판정은 `result.err_cd == "000"`로 한다. `raise_for_status()`만 믿지 않는다.
9. 금감원 1회 호출로 `baseList`+`optionList` 전 기간 옵션을 **세션 캐시에 적재**하고, 이후 상세 조회·재계획은 캐시만 쓴다(외부 호출 0회).
10. 카카오 검색은 `category_group_code="BK9"` 필수. `phone`은 대표번호이므로 **"대표번호"로 라벨링**한다.
11. `join_way`에 `"영업점"`이 없는 상품에는 **지점 정보를 붙이지 않는다**(F3004 임의 결합 금지).
12. `join_deny == "2"`(서민전용)는 제외, `"3"`(일부제한)은 `join_member` 원문과 함께 경고.
13. 모든 Tool은 **예외를 밖으로 던지지 않는다.** 항상 `{"ok": True, "data":..., "meta":...}` 또는 `{"ok": False, "error": {"code":..., "message":...}}`를 반환한다.
14. 실패 코드는 `tools/errors.py`의 `ToolError` Enum만 쓴다. 새 코드가 필요하면 먼저 물어본다.

### Agent 흐름 (F3005~F3011)
15. 조건(`goal_amount`, `save_trm`, `monthly_capacity`) 중 **1개 이하**면 Tool을 부르기 전에 되묻는다.
16. 추출하지 못한 조건은 **임의로 채우지 않고 `None`**으로 둔다.
17. 재계획은 **후보가 0건일 때만**, **최대 3회**. `API_KEY_MISSING`/`UPSTREAM_TIMEOUT`/`RATE_LIMITED`는 재계획하지 않고 바로 안내한다.
18. 모든 최종 응답은 `agent/respond.py`의 **`finalize()`를 통과**한다. 면책 문구를 LLM 프롬프트에 맡기지 않는다.
19. Tool 원본 JSON은 대화 맥락(Memory)과 `AgentState`에 넣지 않는다. 요약만 남긴다.
20. "추천" 대신 "조건에 맞는 상품 조회 결과"라고 쓴다. 금액에는 세전/세후, 기본금리 기준, 공시 기준월(`dcls_month`)을 붙인다.

### 로깅 (F3012~F3014)
21. `EventBus.publish()`는 구독자 유무를 모르고, 구독자 예외를 삼킨다. 로깅 Agent를 꺼도 대화는 정상 동작해야 한다.
22. **`logging_agent.py`에서는 LLM을 import하지도 호출하지도 않는다.**
23. 실행 로그 API는 **GET·DELETE만**. PUT/PATCH 라우트를 만들지 않는다.

### 보안 (NF3001, NF3002)
24. API 키는 `.env`에서만 읽는다. 소스·테스트·로그·커밋에 키를 적지 않는다. `.env`는 `.gitignore`에 있어야 한다.
25. 사용자 화면·API 응답에 스택 트레이스와 키를 노출하지 않는다. 전역 예외 핸들러가 `{"ok": false, "error": {...}}`로 바꾼다.
26. 카카오 등 외부 API는 **백엔드에서만** 호출한다. 프론트에서 직접 부르지 않는다.

## 작업 방식

- 한 번에 한 단계만 한다. 단계가 끝나면 **바뀐 파일 목록, 실행 방법, 확인 방법**을 알려준다.
- 새 코드에는 `backend/tests/`에 pytest를 함께 만든다. 단계 끝에 `pytest -q`를 돌려 결과를 보여준다.
- 외부 API를 부르는 테스트는 실제 호출 대신 `docs/verify_output.txt`의 실제 응답 형태로 만든 가짜 응답(mock)을 쓴다.
- 요구사항에 없는 기능을 먼저 추가하지 않는다(명세서 3장: "구현 범위를 정한 뒤에는 새 기능을 추가하지 않는다").
- 확실하지 않은 API 동작은 추측하지 말고 짧은 확인 스크립트를 먼저 돌려 본다.
- 커밋은 내가 요청할 때만 한다.

## 자주 쓰는 명령

```bash
pip install -r requirements.txt
uvicorn backend.main:app --reload        # http://localhost:8000/docs
pytest -q
python verify_apis.py                    # 외부 API 3종 점검
```
