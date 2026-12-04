# 08-pjt : DB 설계를 활용한 REST API 설계

도서 커뮤니티 서비스의 API 서버입니다. 도서·카테고리 정보를 조회하고, 도서에 대한 게시글(독서 기록)과 댓글을 작성·수정·삭제할 수 있습니다.

---

## 1. 프로젝트 팀 구성

| 팀원 | 역할 | 담당 |
|---|---|---|
| **한상규** | 설계·핵심 구현·통합 | 프로젝트 구성과 전체 설계(F801), 모델 설계 및 fixture 분석(F802~F805), Serializer 설계(F806), 게시글 API(F810~F812), 쿼리 최적화, 브랜치 병합 관리, 최종 검수와 README 정리 |
| **장윤영** | 댓글 기능·테스트 | 댓글 API(F813~F814), pytest 테스트(모델·Serializer·API 116개), Postman·브라우저 실행 결과 확인 |
| **천고은** | 도서 기능·검색 | 카테고리·도서 API(F807~F809), 도서 검색(F815), 삭제 응답 등 오류 수정 |

### 협업 원칙 (NF801)

**브랜치 생성 원칙** (GitHub Flow 기반)
- `master`는 항상 실행 가능한 상태만 유지하고, 직접 commit 하지 않습니다.
- 기능 하나마다 `master`에서 브랜치를 만듭니다. 이름은 `종류/요구사항번호-설명` (예: `feat/F811-thread-detail`)
- 작업이 끝나면 GitLab Merge Request 를 만들고, 다른 팀원 1명 이상이 확인한 뒤 병합합니다.
- 충돌이 나면 같은 파일을 수정한 팀원과 함께 원인을 확인한 뒤 해결합니다.

**commit 기록 원칙**
- 형식 : `종류: 내용` (예: `feat: F812 create_thread view 구현`)
- 종류 : `feat`(기능), `fix`(버그 수정), `test`(테스트), `refactor`(구조 개선), `docs`(문서), `chore`(설정)
- 요구사항 하나가 동작하고 `pytest`가 통과했을 때 commit 합니다. 하나의 commit 에는 하나의 목적만 담습니다.
- `venv/`, `db.sqlite3`, `__pycache__/`는 올리지 않습니다.

**사용한 브랜치와 용도**

| 브랜치 | 용도 | 담당 |
|---|---|---|
| `master` | 최종 제출본. Merge Request 로만 병합 | 공통 |
| `feat/F801-project-setup` | 프로젝트·앱 생성, DRF·pytest 설정 | 한상규 |
| `feat/F802-models` | 모델 4종, migration, fixture 로드 확인 | 한상규 |
| `feat/F806-serializers` | 중첩 Serializer, 개수 필드 | 한상규 |
| `feat/F810-thread` | 게시글 목록·상세·수정·삭제·생성 API | 한상규 |
| `refactor/query-optimization` | select_related·prefetch_related 적용 | 한상규 |
| `docs/readme` | README, 검수 보고서 | 천고은 |
| `feat/F813-comment` | 댓글 생성·상세·수정·삭제 API | 장윤영 |
| `test/api-serializers` | 모델·Serializer·API 테스트 | 장윤영 |
| `feat/F807-category-book` | 카테고리 목록, 도서 목록·상세 API | 천고은 |
| `feat/F815-book-search` | 도서 검색 API | 천고은 |
| `fix/delete-204` | 삭제 응답 본문 제거 | 천고은 |

---

## 2. PJT 사용 기술

| 구분 | 기술 | 사용한 곳 |
|---|---|---|
| 언어 | Python 3.11 | 전체 |
| 프레임워크 | Django 5.2 | 모델, ORM, URL, migration |
| API | Django REST Framework 3.18 | Serializer, `@api_view`, Browsable API |
| DB | SQLite | 개발·테스트 DB |
| 테스트 | pytest, pytest-django | 테스트 116개 |
| 도구 | Git / GitLab, Postman | 협업, API 요청 확인 |
| 생성형 AI | Claude / ChatGPT | 검색·테스트·오류 분석, 명세 재검수, README 및 실행 결과 정리 |

프로젝트에 적용한 주요 기술

- **중첩 Serializer** : 게시글 응답에 도서 제목, 도서 응답에 카테고리와 게시글 목록을 함께 담았습니다.
- **SerializerMethodField** : 게시글 수(`num_of_threads`), 댓글 수(`num_of_comments`)를 계산해 응답에 넣었습니다.
- **select_related / prefetch_related** : 상세 조회 쿼리를 4번에서 2번으로 줄였습니다.
- **Q 객체** : 제목 또는 작가로 검색하는 OR 조건을 만들었습니다.
- **`@api_view`, `get_object_or_404`** : 허용되지 않은 메서드는 405, 없는 데이터는 404 로 응답합니다.

---

## 3. 무슨 기능 또는 서비스를 개발했는가?

책을 읽은 사람들이 독서 기록을 남기고 서로 댓글로 이야기하는 **도서 커뮤니티 서비스의 백엔드(API 서버)** 를 만들었습니다. 화면(프론트엔드)이 이 서버에 요청을 보내면 JSON 데이터를 돌려줍니다.

### 사용자가 할 수 있는 일

| 사용자 입장 | 기능 | Method | URL (`/api/v1/` 뒤) | 번호 |
|---|---|---|---|---|
| 어떤 분야의 책이 있는지 본다 | 카테고리 목록 | GET | `categories/` | F807 |
| 책 목록을 본다 | 도서 목록 | GET | `books/` | F808 |
| 제목이나 작가로 책을 찾는다 | 도서 검색 | GET | `books/search/?q=검색어` | F815 |
| 책 한 권의 정보와 그 책의 독서 기록을 본다 | 도서 상세 | GET | `books/<book_pk>/` | F809 |
| 책에 대한 독서 기록을 남긴다 | 게시글 생성 | POST | `books/<book_pk>/threads/` | F812 |
| 사람들이 남긴 독서 기록을 둘러본다 | 게시글 목록 | GET | `threads/` | F810 |
| 독서 기록과 댓글을 읽고, 고치고, 지운다 | 게시글 상세·수정·삭제 | GET / PUT / DELETE | `threads/<thread_pk>/` | F811 |
| 독서 기록에 댓글을 단다 | 댓글 생성 | POST | `threads/<thread_pk>/comments/` | F813 |
| 댓글을 보고, 고치고, 지운다 | 댓글 상세·수정·삭제 | GET / PUT / DELETE | `comments/<comment_pk>/` | F814 |

### 데이터 구조

| 상위 모델 | 하위 모델 | 관계 |
|---|---|---|
| Category | Book | 1:N |
| Book | Thread | 1:N |
| Thread | Comment | 1:N |

도서를 지우면 그 도서의 게시글이, 게시글을 지우면 그 댓글이 함께 지워집니다. 초기 데이터로 카테고리 7개, 도서 70권, 게시글 9개, 댓글 18개가 들어 있습니다.

### 응답 예시

도서 상세 `GET /api/v1/books/1/`
```json
{
  "id": 1,
  "category": {"id": 1, "name": "소설/시/희곡"},
  "threads": [{"id": 1, "title": "감동과 슬픔이 공존하는 이야기", "content": "...", "reading_date": "2024-01-01"}],
  "num_of_threads": 3,
  "title": "소년이 온다", "description": "...", "isbn": "9788936434120",
  "cover": "https://...", "publisher": "창비", "pub_date": "2014-05-19",
  "author": "한강", "customer_review_rank": 10
}
```

게시글 상세 `GET /api/v1/threads/1/`
```json
{
  "id": 1,
  "book": {"title": "소년이 온다"},
  "comments": [{"id": 1, "thread": {"title": "감동과 슬픔이 공존하는 이야기"}, "content": "...",
                "created_at": "2024-01-01T12:00:00Z", "updated_at": "2024-01-01T12:00:00Z"}],
  "num_of_comments": 2,
  "title": "감동과 슬픔이 공존하는 이야기", "content": "...", "reading_date": "2024-01-01",
  "created_at": "2024-01-01T10:00:00Z", "updated_at": "2024-01-01T10:00:00Z"
}
```

### 서비스 규칙

| 상황 | 응답 |
|---|---|
| 조회·수정 성공 | 200 |
| 게시글·댓글 생성 성공 | 201 + 생성된 데이터 |
| 삭제 성공 | 204 (본문 없음) |
| 필수 값 누락, 잘못된 날짜 등 | 400 + `{"content": ["이 필드는 필수 항목입니다."]}` |
| 없는 도서·게시글·댓글 | 404 |
| 허용되지 않은 요청 방식 (NF803) | 405 |
| 검색어 없이 검색 | 200 + `{"message": "검색어를 입력해주세요."}` |

- 브라우저로 접속하면 DRF 화면(HTML), Postman 으로 요청하면 JSON 이 나옵니다.
- 검색은 제목 또는 작가에 검색어가 포함되면 찾아 주고, 영문 대소문자와 앞뒤 공백은 무시합니다. 파라미터는 `q`가 기본이고 `search`, `keyword`도 받습니다.
- 게시글 생성·수정에는 `title`, `content`, `reading_date`가, 댓글에는 `content`가 필요합니다.

### 실행 방법

```bash
python -m venv venv
source venv/Scripts/activate          # Windows Git Bash (PowerShell: .\venv\Scripts\Activate.ps1)
pip install -r requirements.txt
python manage.py migrate
python manage.py loaddata categories books threads comments
python manage.py runserver            # http://127.0.0.1:8000/api/v1/books/
pytest                                # 테스트 116개
```

### 실행 결과 이미지

파일명은 `요구사항번호_HTTP메서드_기능.png` 형식으로 통일했습니다. 

#### F807 · 카테고리 목록

![카테고리 목록](images/F807_GET_categories.png)

#### F808 · 도서 목록

![도서 목록](images/F808_GET_books.png)

#### F809 · 도서 상세

![도서 상세](images/F809_GET_book_detail.png)

#### F810 · 게시글 목록

![게시글 목록](images/F810_GET_threads.png)

#### F811 · 게시글 상세

![게시글 상세 1](images/F811_GET_thread_detail_01.png)
![게시글 상세 2](images/F811_GET_thread_detail_02.png)

#### F811 · 게시글 수정

![게시글 수정 1](images/F811_PUT_thread_01.png)
![게시글 수정 2](images/F811_PUT_thread_02.png)

#### F812 · 게시글 생성

![게시글 생성 1](images/F812_POST_thread_01.png)
![게시글 생성 2](images/F812_POST_thread_02.png)

#### F813 · 댓글 생성

![댓글 생성](images/F813_POST_comment.png)

#### F814 · 댓글 삭제

![댓글 삭제](images/F814_DELETE_comment.png)

#### F814 · 댓글 상세

![댓글 상세](images/F814_GET_comment_detail.png)

#### F814 · 댓글 수정

![댓글 수정](images/F814_PUT_comment.png)


---

## 4. 겪었던 어려움은 무엇?

1. **모델 필드 타입을 무엇으로 할지 정하기 어려웠습니다.** 명세서에는 평점(`customer_review_rank`)이 정수인지 실수인지 나와 있지 않았고, 설명(`description`)이 비어 있는 도서도 있었습니다.
2. **응답 키 이름과 구조를 명세서와 똑같이 맞추는 것이 까다로웠습니다.** 도서 안에 게시글 목록, 게시글 안에 댓글 목록과 도서 제목이 들어가는 중첩 구조였고, 생성할 때 어느 도서의 게시글인지를 어디서 받아야 하는지 헷갈렸습니다.
3. **테스트가 한 사람의 PC 에서만 실패했습니다.** 게시글을 수정하면 수정 시각이 바뀌는지 확인하는 테스트가 Windows 에서만 실패했습니다.
4. **삭제 응답의 메시지가 실제 서버에서는 보이지 않았습니다.** 테스트에서는 `{"message": "thread 1 is deleted."}`가 확인됐는데 실제 요청에서는 빈 응답만 왔습니다.
5. **상세 조회 한 번에 쿼리가 4번씩 나갔습니다.** 동작은 맞았지만 필요 이상으로 DB 를 조회하고 있었습니다.
6. **세 명이 같은 파일을 수정해 병합 충돌이 났습니다.** `views.py`, `urls.py`, `serializers.py`를 모두가 고쳤기 때문입니다.
7. **실행 환경 문제도 있었습니다.** `http://127.0.0.1:8000/`에 접속하면 404 가 나왔고, Postman 웹 버전에서는 요청이 아예 보내지지 않았습니다.

---

## 5. 어려움의 극복 방법

| 어려움 | 원인 | 극복 방법 |
|---|---|---|
| 1. 모델 필드 타입 | 명세서만 보고 정하려 함 | 모델을 만들기 전에 fixture 4개를 먼저 분석했습니다. 평점 70건이 모두 정수라 `IntegerField`로, 빈 설명이 3건 있어 `blank=True`로 정했습니다. 그 결과 `loaddata` 104건이 한 번에 들어갔습니다. |
| 2. 중첩 응답 구조 | Serializer 가 "보여 주는 값"과 "받는 값"을 구분하지 않음 | 중첩 Serializer 는 `read_only`로 응답에만 쓰고, 대상 도서·게시글은 URL 의 pk 로 view 에서 `serializer.save(book=book)`처럼 넘겼습니다. `related_name`을 `threads`, `comments`로 정해 응답 키와 이름을 맞췄습니다. |
| 3. Windows 에서만 실패하는 테스트 | Windows 는 시계 단위가 커서 생성 직후 수정하면 같은 시각이 기록됨 | 수정 전 시각을 하루 전으로 돌려 놓고 비교하도록 테스트를 바꿨습니다. 환경에 따라 결과가 달라지지 않는 테스트를 쓰는 법을 배웠습니다. |
| 4. 삭제 응답 메시지 | `204 No Content`는 본문을 보내지 않는 상태 코드 | 표준에 맞게 본문 없이 204 만 응답하도록 고치고, 실제 서버에서 `Content-Length: 0`을 확인했습니다. 테스트 통과만 믿지 않고 직접 요청을 보내 확인하게 됐습니다. |
| 5. 쿼리 4번 | 연결된 데이터를 필요할 때마다 따로 조회 | 쿼리 수를 직접 세어 본 뒤 `select_related`(도서, 카테고리)와 `prefetch_related`(게시글, 댓글)를 적용해 2번으로 줄였습니다. 다시 늘어나지 않도록 쿼리 수 테스트를 추가했습니다. |
| 6. 병합 충돌 | 브랜치는 기능별로 나눴지만 수정하는 파일은 같았음 | 충돌 부분이 서로 다른 함수였기 때문에 양쪽 코드를 모두 남겨 해결했습니다. 이후에는 Merge Request 전에 `master`를 먼저 받아 오기로 했습니다. |
| 7. 실행 환경 | 메인 페이지가 없는 API 서버 / Postman 웹 버전은 내 PC 에 접근 불가 | `/api/v1/...` 주소로 접속하고, Postman 은 데스크톱 앱을 사용했습니다. |

생성형 AI(Claude)는 검색 기능 구현, 테스트 작성, 오류 원인 분석에 활용했습니다. AI 가 만든 코드도 그대로 쓰지 않고 `pytest`와 실제 요청으로 확인했습니다. 3번 문제의 테스트가 바로 AI 가 작성한 것이었고, 직접 실행해 보지 않았다면 발견하지 못했을 것입니다.

---

## 6. 이후의 포부 및 기타 소감

### 이후의 포부

- **회원 기능 추가** : 지금은 누가 쓴 글인지 구분하지 않습니다. 로그인과 권한을 붙여 본인 글만 수정·삭제할 수 있게 만들고 싶습니다.
- **프론트엔드 연결** : 이 API 서버에 화면을 붙여 실제로 쓸 수 있는 도서 커뮤니티 서비스로 완성하고 싶습니다.
- **목록 기능 보완** : 도서가 많아져도 쓸 수 있도록 페이지 나누기와 정렬을 추가하고 싶습니다.
- **테스트 먼저 쓰기** : 다음 프로젝트에서는 기능을 만든 뒤 테스트를 붙이지 않고, 요구사항을 테스트로 먼저 적어 두고 구현해 보겠습니다.
- **협업 방식 개선** : 응답 구조와 파일별 담당을 먼저 합의하고 시작해 병합 충돌을 줄이겠습니다.

### 소감

| 팀원 | 소감 |
|---|---|
| **한상규** | 모델부터 Serializer, 게시글 API 까지 프로젝트의 뼈대를 맡으면서 설계 순서가 얼마나 중요한지 배웠습니다. fixture 를 먼저 분석하고 모델을 만든 덕분에 데이터가 한 번에 들어갔고, 제가 잡은 Serializer 구조에 맞춰 팀원들의 댓글·도서 API 가 같은 방식으로 완성되는 것을 보며 책임감을 느꼈습니다. 쿼리 수를 직접 세어 4번을 2번으로 줄인 과정과, 세 명의 코드를 병합하며 충돌 원인을 찾아 해결한 경험이 가장 기억에 남습니다. 다음에는 응답 구조를 문서로 먼저 정리해 팀원들이 기다리지 않고 동시에 작업할 수 있게 하고 싶습니다. |
| **장윤영** | 댓글 API 와 테스트를 맡으면서 "동작한다"와 "증명됐다"가 다르다는 것을 배웠습니다. 같은 테스트가 Windows 에서만 실패했을 때 처음에는 코드가 틀린 줄 알았지만 원인은 시계 단위였고, 환경에 흔들리지 않는 테스트를 쓰는 방법을 알게 됐습니다. 0개·1개·여러 개를 나눠 확인하고, 실패한 요청 뒤에 DB 가 그대로인지까지 보는 습관이 생겼습니다. 다음에는 테스트를 먼저 쓰고 구현하는 방식에 도전하고 싶습니다. |
| **천고은** | 도서 API 와 검색 기능을 만들면서 URL 의 각 요소가 하는 일을 이해했습니다. 어떤 도서인지는 경로(`books/1/`)로, 검색어는 쿼리 스트링(`?q=`)으로 받는 이유를 알게 됐고, `Q` 객체로 제목 또는 작가를 한 번에 검색하는 방법을 익혔습니다. 삭제 응답에서 204 와 메시지를 같이 보내면 실제로는 메시지가 사라지는 것을 확인하고 고치면서, 상태 코드의 의미를 정확히 알고 써야 한다고 느꼈습니다. 다음에는 검색 결과 정렬과 페이지 나누기까지 구현해 보고 싶습니다. |
