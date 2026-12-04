# SSAFY 16기 프로젝트 포트폴리오

삼성청년SW·AI아카데미(SSAFY) 16기(대전)에서 진행한 프로젝트를 모았습니다.
경영학 전공 비전공자로 시작해 Python·웹·데이터 수집부터 RAG·AI Agent 서비스까지 단계적으로 구현했습니다.

## AI 코어 프로젝트

| 프로젝트 | 내용 | 주요 기술 |
|---|---|---|
| [SavePlan AI](SavePlan_AI) | 목표 금액·기간·월 납입 여력을 대화로 받아 금융감독원 공시 적금 상품의 세후 만기수령액을 계산하고, 영업일·영업점까지 포함한 저축 계획을 만들어 관리하는 Agent 서비스 | LangGraph, FastAPI, 금융감독원·카카오·공공데이터 API, SQLite |
| [CafeScape AI](CafeScape_AI) | 전국 카페 110곳의 등록 데이터와 위키백과 문서를 근거로 질문에 답하고, 답변에 실제 인용한 근거를 표시하는 RAG 서비스 | ChromaDB, LangGraph, Streamlit, FastAPI |

## 페어 프로젝트 ([SSAFY_PJT_01-10](SSAFY_PJT_01-10))

| # | 주제 | 주요 기술 |
|---|---|---|
| 01 | [JSON 도서 데이터 처리·분석](<SSAFY_PJT_01-10/01_Python_0729>) | Python, pathlib, json |
| 02 | [알라딘 Open API 도서 검색](<SSAFY_PJT_01-10/02_Web_API_0904>) | requests, python-dotenv |
| 03 | [반응형 웹 페이지](<SSAFY_PJT_01-10/03_Responsive_Web_Design_1015>) | HTML, CSS, Bootstrap |
| 04 | [회원 인증 페이지](<SSAFY_PJT_01-10/04_Django_Auth_Form>) | Django Auth, Form |
| 05 | [커뮤니티 댓글 수집·전처리·증강·요약](<SSAFY_PJT_01-10/05_Data_Collection>) | Selenium, Django, LLM |
| 06 | [독서 커뮤니티 DB 설계](<SSAFY_PJT_01-10/06_Django_DB>) | Django ORM, 관계형 모델 |
| 07 | [AI 도서 추천 서비스](<SSAFY_PJT_01-10/07_Proxy_Server>) | Django, FastAPI Proxy, Guardrail |
| 08 | [REST API 설계](<SSAFY_PJT_01-10/08_REST_API>) | Django REST Framework, pytest |
| 09 | [도서 목록 화면 (DOM)](<SSAFY_PJT_01-10/09_DOM>) | JavaScript DOM |
| 10 | [독서 커뮤니티 비동기 처리](<SSAFY_PJT_01-10/10_AJAX>) | AJAX, axios, 연관 도서 추천 |

각 폴더의 README에 실행 방법과 실행 결과 화면이 있습니다. API 키는 저장소에 포함하지 않았으며, 각 프로젝트의 `.env.example`을 복사해 키를 넣으면 실행할 수 있습니다.
