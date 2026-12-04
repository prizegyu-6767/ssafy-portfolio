# ThRead : 04-pjt 인증 페이지 구현

> 팀원 : **이신혁** · **한상규**

> Python 3.11 · Django 5.2 · Bootstrap 5.3 · SSAFY GMS (gpt-5-nano)

AI 기반 도서 분석과 창작 지원 통합 솔루션 서비스 **ThRead** 의 인증 시스템 단계입니다.
누구나 도서 목록과 상세 정보를 볼 수 있고, 회원만 도서를 등록 · 수정 · 삭제할 수 있습니다.
회원은 가입할 때 독서 성향(독서 시간, 독서량, 관심 장르)을 함께 입력하고, 내 프로필에서 정보를 관리합니다.

## 목차

1. [실행 방법](#1-실행-방법)
2. [프로젝트 구조](#2-프로젝트-구조)
3. [주요 기능](#3-주요-기능)
4. [데이터 설계](#4-데이터-설계)
5. [작가 정보 생성 흐름 (F417)](#5-작가-정보-생성-흐름-f417)
6. [구현 포인트](#6-구현-포인트)
7. [실행 결과](#7-실행-결과)
8. [학습 내용 · 느낀 점 - 이신혁](#8-학습-내용--느낀-점---이신혁)
9. [학습 내용 · 느낀 점 - 한상규](#9-학습-내용--느낀-점---한상규)

---

## 1. 실행 방법

```bash
python -m venv venv
source venv/Scripts/activate      # macOS/Linux : source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env              # GMS_KEY 입력 (심화 F417 사용 시)
python manage.py migrate
python manage.py runserver
```

- 접속 주소 : http://127.0.0.1:8000/ (자동으로 `/books/` 로 이동)
- `.env` 가 없거나 키가 비어 있어도 서비스는 정상 동작하며, 작가 정보만 비어 있는 채로 저장됩니다.

## 2. 프로젝트 구조

```
04-pjt/
├── mypjt/        프로젝트 설정 (settings · 루트 urls)
├── accounts/     회원 앱 : 커스텀 User, 인증 view 6개 + 프로필
├── books/        도서 앱 : Book 모델, CRUD view 5개, utils.py (작가 정보 생성)
├── templates/    base.html (공통 Navbar), form_fields.html (폼 공통 출력 조각)
└── images/       요구사항별 실행 결과 캡처
```

---

## 3. 주요 기능

### 3-1. 화면 구성

| 구분 | Navbar | 이용 가능한 기능 |
|---|---|---|
| 비회원 | `INDEX` `LOGIN` `SIGNUP` | 도서 목록 · 상세 조회, 로그인, 회원가입 |
| 회원 | `INDEX` `CREATE` `MY PROFILE` `LOGOUT` | 위 기능 + 도서 등록 · 수정 · 삭제, 프로필 · 회원정보 수정 · 비밀번호 변경 · 탈퇴 |

- 비회원에게는 도서 등록 링크와 상세 페이지의 수정 · 삭제 버튼이 보이지 않습니다.
- 회원정보 수정 · 회원탈퇴는 Navbar 대신 **내 프로필** 페이지에서 사용합니다. (F419)

### 3-2. 필수 기능

| 번호 | 기능 | URL | 허용 Method | 구현 내용 |
|---|---|---|---|---|
| F401 | 프로젝트 구성 | - | - | `mypjt` 프로젝트, `books` · `accounts` 앱, 모든 페이지 공통 Navbar |
| F402 | User 모델 | - | - | `AbstractUser` 상속, `AUTH_USER_MODEL = 'accounts.User'` |
| F403 | 회원 Form | - | - | `AuthenticationForm` · `UserCreationForm` · `UserChangeForm` · `PasswordChangeForm` 상속 |
| F404 | Book 모델 | - | - | 제목 · 설명 · 회원 리뷰 평점(0~10) · 저자 |
| F405 | BookForm | - | - | `ModelForm` 으로 검증 · 저장 · 에러 메시지 처리 |
| F406 | login | `/accounts/login/` | GET, POST | 실패 시 오류 표시, 성공 시 홈으로 이동 · Navbar 변경 |
| F407 | logout | `/accounts/logout/` | POST | 로그아웃 후 홈으로 이동 |
| F408 | signup | `/accounts/signup/` | GET, POST | 가입과 동시에 로그인 후 홈으로 이동 |
| F409 | update | `/accounts/update/` | GET, POST | 권한 필드(is_staff 등) · 비밀번호 칸 미노출 |
| F410 | delete | `/accounts/delete/` | POST | 확인 창 → 회원 삭제 후 로그아웃 |
| F411 | change_password | `/accounts/password/` | GET, POST | 회원정보 수정 화면의 링크로 이동, 변경 후에도 로그인 유지 |
| F412 | index | `/books/` | GET | 전체 도서 카드 목록 + Detail 링크 |
| F413 | create | `/books/create/` | GET, POST | 로그인 필요, 저장 후 상세 페이지로 이동 |
| F414 | detail | `/books/<pk>/` | GET | UPDATE · DELETE (로그인 시) · BACK |
| F415 | update | `/books/<pk>/update/` | GET, POST | 로그인 필요, 기존 데이터가 채워진 폼 |
| F416 | delete | `/books/<pk>/delete/` | POST | 로그인 필요, 확인 창 → 삭제 후 홈으로 이동 |
| NF401 | URL 구성 | - | - | `app_name` + URL `name` 으로만 참조 |
| NF402 | HTTP Method | - | - | `require_http_methods` · `require_POST` 로 허용 Method 외 405 응답 |

### 3-3. 심화 기능

| 번호 | 기능 | 구현 내용 |
|---|---|---|
| F417 | AI 작가 정보 | 저자 이름으로 위키백과 검색 → GMS 에 JSON 응답 요청 → 작가 소개 · 대표작 · 사진 저장, 상세 페이지에 AI 안내 문구와 함께 출력 |
| F418 | User 모델 커스텀 | 성별 · 나이 · 주간 평균 독서 시간 · 연간 독서량 · 관심 장르 추가, 관심 장르는 체크박스로 복수 선택 |
| F419 | 개인 프로필 | `/accounts/profile/<username>/` 에 아이디 · 이메일 · 이름(성+이름) · 추가 정보 출력, 수정 · 탈퇴 버튼은 본인에게만 표시 |

---

## 4. 데이터 설계

**User** (`accounts.User`, AbstractUser 상속)

| 필드 | 타입 | 규칙 |
|---|---|---|
| gender | CharField (choices) | 남성 / 여성 |
| age | PositiveIntegerField | 1 이상 (`MinValueValidator(1)`) |
| weekly_avg_reading_time | PositiveIntegerField | 1 이상, 단위 : 시간 |
| annual_reading_amount | PositiveIntegerField | 1 이상, 단위 : 권 |
| interested_genres | CharField (max_length=600) | `'NOVEL,SCIENCE'` 처럼 코드값을 콤마로 연결 |

**Book** (`books.Book`)

| 필드 | 입력 주체 | 설명 |
|---|---|---|
| title · description · author | 사용자 | BookForm 으로 입력 |
| customer_review_rank | 사용자 | 0 ~ 10 정수 |
| author_info · author_works · author_image | 서버 | 위키백과 + GMS 결과 저장, 폼에는 노출하지 않음 |

## 5. 작가 정보 생성 흐름 (F417)

```
BookForm 저장 요청 (books/views.py)
 └─ fill_author_info() (books/utils.py)
     ├─ 위키백과 검색 API : 저자 이름을 쿼리(gsrsearch)로 전달 → 소개 요약 + 프로필 사진 주소
     └─ GMS gpt-5-nano : 도서 정보 + 위키백과 요약 전달, JSON 으로 응답 요청
         └─ {"author_info": "...", "author_works": ["...", "..."]} → Book 에 저장
```

- 프롬프트에서 대표작은 국내 출간 한국어 제목으로 답하도록 지정했습니다.
- 응답이 코드블록으로 감싸져 와도 JSON 부분만 꺼내 파싱합니다.
- 키가 없거나 API 오류가 나면 위키백과 요약만 저장하고, 도서 등록은 그대로 진행됩니다.

## 6. 구현 포인트

- **URL 은 이름으로만 참조 (NF401)** : 템플릿은 `{% url 'books:detail' book.pk %}`, 뷰는 `redirect('books:index')` 를 사용해 주소 문자열을 직접 쓰는 곳이 없습니다.
- **허용 Method 를 데코레이터로 명시 (NF402)** : 조회는 `GET`, 폼 화면은 `GET` · `POST`, 상태를 바꾸는 동작(로그아웃 · 탈퇴 · 삭제)은 `POST` 만 허용합니다.
- **POST 전용 view 의 로그인 확인** : 탈퇴 · 도서 삭제는 `@login_required` 대신 함수 안에서 `request.user.is_authenticated` 로 확인합니다. (이유는 [8. 이신혁 - 느낀 점](#8-학습-내용--느낀-점---이신혁) 참고)
- **폼 출력은 한 곳에서** : `templates/form_fields.html` 하나로 모든 폼의 라벨 · 입력칸 · 에러 · 도움말 · 체크박스 그룹을 그립니다.
- **명세서 화면 순서에 맞춘 필드 배치** : `order_fields()` 로 회원가입은 아이디 → 비밀번호 → 추가 정보, 회원정보 수정은 성 → 이름 → 이메일 순서로 맞췄습니다.
- **AI 호출은 필요할 때만** : 도서 등록 시 1회, 수정 시에는 저자가 바뀐 경우에만 호출합니다. 작가 정보 카드는 내용이 있을 때만 표시합니다.
- **API 키는 코드 밖으로** : `GMS_KEY` 는 `.env` 에서 읽고 `.gitignore` 로 제출 대상에서 제외했습니다.

---

## 7. 실행 결과

> 이미지 원본은 `images/` 폴더에 요구사항 번호 순으로 저장되어 있습니다.

### 7-1. 회원 (accounts)

**<그림 1> F406 · 로그인 페이지**

![로그인 페이지](images/F406_01_login.png)

**<그림 2> F406 · 유효하지 않은 정보 입력 시 오류 표시**

![유효하지 않은 정보 입력 시 오류 표시](images/F406_02_login_invalid.png)

**<그림 3> F406 · 로그인 전후 링크 변경**

![로그인 전후 링크 변경](images/F406_03_navbar_change.png)

**<그림 4> F407 · 로그아웃 후 홈페이지**

![로그아웃 후 홈페이지](images/F407_logout.png)

**<그림 5> F408 · F418 · 회원가입 페이지**

![회원가입 페이지](images/F408_F418_01_signup.png)

**<그림 6> F408 · 회원가입 후 로그인 상태로 홈페이지 이동**

![회원가입 후 로그인 상태로 홈페이지 이동](images/F408_02_signup_result.png)

**<그림 7> F409 · F418 · 회원정보 수정 페이지**

![회원정보 수정 페이지](images/F409_F418_user_update.png)

**<그림 8> F410 · 회원탈퇴 확인**

![회원탈퇴 확인](images/F410_01_delete_confirm.png)

**<그림 9> F410 · 탈퇴 후 홈페이지 (로그아웃 상태)**

![탈퇴 후 홈페이지 (로그아웃 상태)](images/F410_02_delete_result.png)

**<그림 10> F411 · 비밀번호 변경 페이지**

![비밀번호 변경 페이지](images/F411_01_change_password.png)

**<그림 11> F411 · 변경 후 로그인 유지**

![변경 후 로그인 유지](images/F411_02_change_password_result.png)

**<그림 20> F419 · 개인 프로필 페이지**

![개인 프로필 페이지](images/F419_profile.png)

### 7-2. 도서 (books)

**<그림 12> F412 · 메인 페이지**

![메인 페이지](images/F412_index.png)

**<그림 13> F413 · 도서 등록 페이지**

![도서 등록 페이지](images/F413_create.png)

**<그림 14> F414 · F417 · 도서 상세 페이지**

![도서 상세 페이지](images/F414_F417_01_detail.png)

**<그림 15> F415 · 도서 수정 페이지**

![도서 수정 페이지](images/F415_update.png)

**<그림 16> F416 · 도서 삭제 확인**

![도서 삭제 확인](images/F416_01_delete_confirm.png)

**<그림 17> F416 · 삭제 후 홈페이지**

![삭제 후 홈페이지](images/F416_02_delete_result.png)

**<그림 18> F417 · AI 작가 정보 (어니스트 헤밍웨이)**

![AI 작가 정보 (어니스트 헤밍웨이)](images/F417_02_detail_hemingway.png)

**<그림 19> F417 · AI 작가 정보 (주제 사라마구)**

![AI 작가 정보 (주제 사라마구)](images/F417_03_detail_saramago.png)

---

## 8. 학습 내용 · 느낀 점 - 이신혁

### 학습 내용

- **커스텀 User 는 첫 migrate 전에** : `AUTH_USER_MODEL` 은 프로젝트 시작 시 정해야 하며, 코드에서는 `User` 를 직접 import 하지 않고 `get_user_model()` 로 참조한다.
- **Django 기본 인증 Form 의 인자 순서 차이** : `AuthenticationForm(request, data)`, `PasswordChangeForm(user, data)` 는 첫 인자가 data 가 아니다.
- **`UserCreationForm` 의 Meta.model 교체** : 부모 Meta 는 기본 User 를 가리키므로 `class Meta(UserCreationForm.Meta)` 로 상속 후 `model` 만 바꿔야 한다.
- **세션과 비밀번호** : 세션에는 비밀번호 해시 기반 값이 들어 있어 비밀번호가 바뀌면 세션이 무효가 된다 → `update_session_auth_hash()` 로 갱신.
- **상태를 바꾸는 요청은 POST** : 로그아웃 · 탈퇴 · 삭제를 GET 링크로 만들면 주소 입력만으로 실행될 수 있어 `require_POST` 와 `{% csrf_token %}` 폼으로 처리했다.
- **POST 전용 view 와 `@login_required` 는 함께 쓰지 않는다** : 비로그인 상태로 삭제를 누르면 `?next=/books/1/delete/` 로 로그인 후 GET 이동 → 405 에러. 그래서 탈퇴 · 도서 삭제는 함수 안에서 `request.user.is_authenticated` 로 직접 확인했다.
- **모델 필드와 폼 필드는 다르게 둘 수 있다** : DB 에는 문자열 하나(`'NOVEL,SCIENCE'`), 폼에서는 같은 이름의 `MultipleChoiceField` 로 바꿔 끼워 리스트로 다룬다.
- **`form.save(commit=False)`** : 사용자가 입력하지 않는 값(관심 장르 문자열, AI 작가 정보)을 채운 뒤 직접 `save()` 한다.
- **외부 API 는 실패를 전제로** : 타임아웃 · 예외 처리, API 키는 `.env` 로 분리하고 `.gitignore` 로 제출에서 제외.

### 느낀 점

- 로그인 · 회원가입 같은 기능을 처음부터 만들면 해야 할 일이 많은데, Django 가 제공하는 인증 Form 과 함수(`login`, `logout`, `update_session_auth_hash`)를 상속 · 조합하는 것만으로 안전한 흐름을 만들 수 있다는 점이 인상적이었다. 비밀번호를 변경한 뒤에도 로그인이 유지되는 것을 확인하면서, 세션이 비밀번호 정보를 바탕으로 사용자를 확인한다는 점도 이해할 수 있었다.
- 요구사항을 다시 검토하는 과정에서, 로그인하지 않은 상태로 도서 삭제 · 회원탈퇴를 누르면 로그인 후 405 에러 페이지가 뜨는 문제를 발견했다. `@login_required` 와 `@require_POST` 를 같이 쓰면 로그인 후 `?next=` 주소로 GET 이동하기 때문이었다. 각각은 맞는 코드여도 함께 쓸 때 생기는 문제가 있다는 것, 정상 흐름뿐 아니라 비로그인 같은 예외 상황도 직접 눌러 봐야 한다는 것을 배웠다.
- 테스트용으로 저자를 "나" 로 등록했더니, AI 가 존재하지 않는 작가의 대표작과 소개를 그럴듯하게 지어냈다. 명세서에서 "AI가 생성한 정보로, 정확하지 않을 수 있습니다" 라는 안내 문구를 요구한 이유를 직접 체감했고, AI 결과는 그대로 믿기보다 출처(위키백과 검색 결과 등)와 함께 쓰고 사용자에게 한계를 알려야 한다고 느꼈다.
- 주제 사라마구의 대표작이 포르투갈어 원제로 나와 다른 작가와 표기가 맞지 않았는데, 프롬프트에 "국내 출간 한국어 제목으로" 라는 조건을 추가해 개선했다. 프롬프트의 작은 조건 하나가 결과의 일관성을 크게 바꾼다는 점이 흥미로웠다.
- 관심 장르처럼 여러 값을 콤마 문자열로 저장하는 방식은 구현이 간단한 대신, 특정 장르를 가진 회원을 찾거나 장르별로 집계하기에는 불편하다는 한계도 함께 확인했다.

---

## 9. 학습 내용 · 느낀 점 - 한상규

### 학습 내용

1. **ModelForm 과 일반 Form 의 차이** : `BookForm` 처럼 모델과 연결된 폼은 `save()` 한 번으로 저장되지만, `AuthenticationForm` 은 모델과 무관한 폼이라 `get_user()` 로 사용자를 꺼내 `login()` 에 넘겨야 합니다.
2. **Meta 상속** : `class Meta(UserCreationForm.Meta)` 처럼 부모 Meta 를 이어받고 `model` · `fields` · `labels` · `widgets` 만 바꾸면 부모 폼의 검증 로직(비밀번호 일치, 비밀번호 규칙)을 그대로 쓸 수 있습니다.
3. **폼 필드로 모델 필드 덮어쓰기** : 모델은 문자열(`interested_genres`) 인데 폼에서 같은 이름의 `MultipleChoiceField` 를 선언하면 화면에서는 체크박스, `cleaned_data` 에서는 리스트로 다룰 수 있습니다. 수정 화면에서는 `initial` 로 다시 리스트를 넘겨야 체크 상태가 복원됩니다.
4. **`get_object_or_404`** : 없는 도서 번호로 접근했을 때 서버 에러(500) 대신 404 를 돌려줍니다.
5. **`messages` 프레임워크** : 리다이렉트 직후 한 번만 보여 줄 알림(등록 · 수정 · 비밀번호 변경 완료)을 세션에 담아 다음 페이지에서 출력합니다.
6. **안전한 `next` 처리** : 로그인 후 원래 페이지로 돌려보낼 때 `url_has_allowed_host_and_scheme()` 으로 우리 사이트 주소인지 확인해야 외부 사이트로 보내는 공격을 막을 수 있습니다.
7. **AI 응답 형식 고정** : `response_format={'type': 'json_object'}` 와 프롬프트의 JSON 예시를 함께 주면 응답을 바로 `json.loads()` 로 파싱할 수 있습니다. 그래도 코드블록으로 감싸 오는 경우를 대비해 JSON 부분만 꺼내는 처리를 두었습니다.

### 느낀 점

- **명세서를 기준으로 화면을 맞추는 연습** : 처음엔 기능이 동작하는 것에만 집중했는데, 명세서 예시 그림과 나란히 놓고 보니 입력칸 순서, 버튼 문구, Navbar 구성처럼 작은 차이가 꽤 많았습니다. 요구사항 번호별로 하나씩 대조하면서 고치니 빠뜨린 부분을 줄일 수 있었습니다.
- **캡처하면서 보인 것들** : 요구사항마다 실행 화면을 캡처하다 보니, 알림 메시지가 본문보다 넓게 나오는 것처럼 개발할 때는 지나쳤던 레이아웃 문제가 눈에 띄었습니다. 결과물을 남기는 과정 자체가 하나의 테스트가 된다는 걸 느꼈습니다.
- **외부 API 는 언제든 실패할 수 있다** : 키가 없거나 네트워크가 막혀도 도서 등록이 멈추지 않도록 만들면서, 핵심 기능과 부가 기능을 분리해서 설계하는 것이 중요하다는 것을 배웠습니다. 또 수정할 때마다 AI 를 다시 부르지 않도록 해서 응답 시간과 호출 횟수도 줄였습니다.
