"""
API 통합 테스트 (URL → view → serializer → DB 전체 흐름)

- 응답 상태 코드, JSON 키 순서, 중첩 구조, 실제 fixture 데이터 값을 확인한다.
- 생성/수정/삭제는 응답뿐 아니라 DB 상태가 실제로 바뀌었는지(또는 바뀌지 않았는지)도 확인한다.
- AAA(Arrange-Act-Assert) 순서로 작성. 준비가 fixture(loaded_db)뿐이면 Arrange 를 생략했다.
"""
import pytest

from books.models import Book, Comment, Thread

pytestmark = pytest.mark.django_db

BASE = '/api/v1'

BOOK_LIST_KEYS = ['id', 'title', 'author', 'isbn', 'cover']
BOOK_DETAIL_KEYS = [
    'id', 'category', 'threads', 'num_of_threads', 'title', 'description',
    'isbn', 'cover', 'publisher', 'pub_date', 'author', 'customer_review_rank',
]
THREAD_KEYS = ['id', 'book', 'title', 'content', 'reading_date', 'created_at', 'updated_at']
THREAD_DETAIL_KEYS = [
    'id', 'book', 'comments', 'num_of_comments', 'title', 'content',
    'reading_date', 'created_at', 'updated_at',
]
COMMENT_KEYS = ['id', 'thread', 'content', 'created_at', 'updated_at']

THREAD_PAYLOAD = {'title': '새 글', 'content': '새 내용', 'reading_date': '2025-02-12'}


# ===========================================================================
# F807 카테고리 목록
# ===========================================================================
def test_category_list(api_client, loaded_db):
    res = api_client.get(f'{BASE}/categories/')

    assert res.status_code == 200
    assert res['Content-Type'] == 'application/json'
    assert len(res.data) == 7
    assert res.data[0] == {'id': 1, 'name': '소설/시/희곡'}
    assert res.data[-1] == {'id': 7, 'name': '과학'}


def test_category_list_empty(api_client, db):
    # 0 : 데이터가 없으면 빈 리스트
    res = api_client.get(f'{BASE}/categories/')

    assert res.status_code == 200
    assert res.data == []


# ===========================================================================
# F808 도서 목록
# ===========================================================================
def test_book_list(api_client, loaded_db):
    res = api_client.get(f'{BASE}/books/')

    assert res.status_code == 200
    assert len(res.data) == 70
    assert list(res.data[0].keys()) == BOOK_LIST_KEYS
    assert res.data[0] == {
        'id': 1,
        'title': '소년이 온다',
        'author': '한강',
        'isbn': '9788936434120',
        'cover': 'https://image.aladin.co.kr/product/4086/97/coversum/8936434128_2.jpg',
    }


def test_book_list_empty(api_client, db):
    res = api_client.get(f'{BASE}/books/')

    assert res.status_code == 200
    assert res.data == []


# ===========================================================================
# F809 도서 상세 (0-1-N : 게시글 개수)
# ===========================================================================
def test_book_detail_many_threads(api_client, loaded_db):
    res = api_client.get(f'{BASE}/books/1/')

    assert res.status_code == 200
    data = res.data
    assert list(data.keys()) == BOOK_DETAIL_KEYS
    assert data['category'] == {'id': 1, 'name': '소설/시/희곡'}
    assert data['num_of_threads'] == 3
    assert [t['id'] for t in data['threads']] == [1, 2, 3]
    assert list(data['threads'][0].keys()) == ['id', 'title', 'content', 'reading_date']
    assert data['threads'][0]['reading_date'] == '2024-01-01'
    assert data['pub_date'] == '2014-05-19'
    assert data['customer_review_rank'] == 10
    assert isinstance(data['customer_review_rank'], int)


def test_book_detail_zero_threads(api_client, loaded_db):
    res = api_client.get(f'{BASE}/books/2/')

    assert res.status_code == 200
    assert res.data['threads'] == []
    assert res.data['num_of_threads'] == 0


def test_book_detail_one_thread(api_client, loaded_db):
    # Arrange
    api_client.post(f'{BASE}/books/2/threads/', THREAD_PAYLOAD)
    # Act
    res = api_client.get(f'{BASE}/books/2/')
    # Assert
    assert res.data['num_of_threads'] == 1
    assert res.data['threads'][0]['title'] == '새 글'


def test_book_detail_empty_description(api_client, loaded_db):
    # fixture 에 description 이 "" 인 도서도 정상 조회
    book = Book.objects.filter(description='').first()

    res = api_client.get(f'{BASE}/books/{book.pk}/')

    assert res.status_code == 200
    assert res.data['description'] == ''


def test_book_detail_404(api_client, loaded_db):
    assert api_client.get(f'{BASE}/books/9999/').status_code == 404


# ===========================================================================
# F810 게시글 목록
# ===========================================================================
def test_thread_list(api_client, loaded_db):
    res = api_client.get(f'{BASE}/threads/')

    assert res.status_code == 200
    assert len(res.data) == 9
    assert res.data[0] == {
        'id': 1,
        'title': '감동과 슬픔이 공존하는 이야기',
        'book': {'title': '소년이 온다'},
    }
    # 모든 게시글의 book.title 이 실제 연결된 도서와 일치
    for item in res.data:
        assert item['book']['title'] == Thread.objects.get(pk=item['id']).book.title


# ===========================================================================
# F811 게시글 상세 · 수정 · 삭제
# ===========================================================================
def test_thread_detail_get(api_client, loaded_db):
    res = api_client.get(f'{BASE}/threads/1/')

    assert res.status_code == 200
    data = res.data
    assert list(data.keys()) == THREAD_DETAIL_KEYS
    assert data['book'] == {'title': '소년이 온다'}
    assert data['num_of_comments'] == 2
    assert list(data['comments'][0].keys()) == COMMENT_KEYS
    assert data['comments'][0]['thread'] == {'title': '감동과 슬픔이 공존하는 이야기'}
    assert data['comments'][0]['created_at'] == '2024-01-01T12:00:00Z'
    assert data['created_at'] == '2024-01-01T10:00:00Z'


def test_thread_detail_get_zero_comments(api_client, loaded_db):
    # Arrange
    thread = Thread.objects.create(
        book_id=2, title='댓글 없음', content='c', reading_date='2025-01-01'
    )
    # Act
    res = api_client.get(f'{BASE}/threads/{thread.pk}/')
    # Assert
    assert res.data['comments'] == []
    assert res.data['num_of_comments'] == 0


def test_thread_detail_put(api_client, loaded_db):
    # Arrange
    payload = {'title': '수정 제목', 'content': '수정 내용', 'reading_date': '2025-02-11'}
    # Act
    res = api_client.put(f'{BASE}/threads/1/', payload)
    # Assert : 응답
    assert res.status_code == 200
    assert list(res.data.keys()) == THREAD_DETAIL_KEYS
    assert res.data['title'] == '수정 제목'
    assert res.data['reading_date'] == '2025-02-11'
    assert res.data['book'] == {'title': '소년이 온다'}
    assert res.data['num_of_comments'] == 2
    # Assert : DB
    thread = Thread.objects.get(pk=1)
    assert (thread.title, thread.content) == ('수정 제목', '수정 내용')
    assert thread.book_id == 1
    assert thread.updated_at > thread.created_at


def test_thread_detail_put_json(api_client, loaded_db):
    res = api_client.put(f'{BASE}/threads/1/', THREAD_PAYLOAD, format='json')

    assert res.status_code == 200
    assert res.data['title'] == '새 글'


@pytest.mark.parametrize(
    'payload, error_field',
    [
        ({'title': '제목만'}, 'content'),
        ({**THREAD_PAYLOAD, 'title': ''}, 'title'),
        ({**THREAD_PAYLOAD, 'reading_date': '2025-13-40'}, 'reading_date'),
        ({**THREAD_PAYLOAD, 'title': 'a' * 101}, 'title'),
    ],
)
def test_thread_detail_put_invalid(api_client, loaded_db, payload, error_field):
    # Arrange
    before = Thread.objects.get(pk=1)
    # Act
    res = api_client.put(f'{BASE}/threads/1/', payload)
    # Assert : 400 + 에러 필드, DB 는 그대로
    assert res.status_code == 400
    assert error_field in res.data
    after = Thread.objects.get(pk=1)
    assert (after.title, after.content, after.reading_date) == (
        before.title, before.content, before.reading_date,
    )


def test_thread_detail_delete(api_client, loaded_db):
    # Arrange
    comment_total = Comment.objects.count()
    # Act
    res = api_client.delete(f'{BASE}/threads/1/')
    # Assert : 204 는 본문이 없어야 한다 (HTTP 표준)
    assert res.status_code == 204
    assert res.content == b''
    assert res.data is None
    # Assert : 게시글 삭제 + 연결된 댓글 2개 CASCADE 삭제, 다른 댓글은 유지
    assert not Thread.objects.filter(pk=1).exists()
    assert not Comment.objects.filter(thread_id=1).exists()
    assert Comment.objects.count() == comment_total - 2
    # Assert : 다시 조회하면 404
    assert api_client.get(f'{BASE}/threads/1/').status_code == 404


@pytest.mark.parametrize('method', ['get', 'put', 'delete'])
def test_thread_detail_404(api_client, loaded_db, method):
    res = getattr(api_client, method)(f'{BASE}/threads/9999/', THREAD_PAYLOAD)

    assert res.status_code == 404


# ===========================================================================
# F812 게시글 생성
# ===========================================================================
def test_create_thread(api_client, loaded_db):
    # Arrange
    count_before = Thread.objects.count()
    # Act
    res = api_client.post(f'{BASE}/books/2/threads/', THREAD_PAYLOAD)
    # Assert : 응답
    assert res.status_code == 201
    assert list(res.data.keys()) == THREAD_KEYS
    assert res.data['book'] == {'title': '작별하지 않는다'}
    assert res.data['title'] == '새 글'
    assert res.data['created_at'].endswith('Z')
    # Assert : DB
    assert Thread.objects.count() == count_before + 1
    created = Thread.objects.get(pk=res.data['id'])
    assert created.book_id == 2
    assert str(created.reading_date) == '2025-02-12'


def test_create_thread_json_body(api_client, loaded_db):
    res = api_client.post(f'{BASE}/books/1/threads/', THREAD_PAYLOAD, format='json')

    assert res.status_code == 201


def test_create_thread_ignores_book_in_body(api_client, loaded_db):
    # body 에 book 을 넣어도 URL 의 book_pk(=3)가 사용된다
    res = api_client.post(
        f'{BASE}/books/3/threads/', {**THREAD_PAYLOAD, 'book': 1}, format='json'
    )

    assert res.status_code == 201
    assert Thread.objects.get(pk=res.data['id']).book_id == 3


@pytest.mark.parametrize(
    'payload, error_field',
    [
        ({'title': '제목'}, 'content'),
        ({**THREAD_PAYLOAD, 'reading_date': '2025-13-40'}, 'reading_date'),
        ({**THREAD_PAYLOAD, 'content': ''}, 'content'),
        ({}, 'title'),
    ],
)
def test_create_thread_invalid(api_client, loaded_db, payload, error_field):
    res = api_client.post(f'{BASE}/books/1/threads/', payload)

    assert res.status_code == 400
    assert error_field in res.data
    assert Thread.objects.count() == 9  # DB 변화 없음


def test_create_thread_book_404(api_client, loaded_db):
    res = api_client.post(f'{BASE}/books/9999/threads/', THREAD_PAYLOAD)

    assert res.status_code == 404
    assert Thread.objects.count() == 9


# ===========================================================================
# F813 댓글 생성
# ===========================================================================
def test_create_comment(api_client, loaded_db):
    # Arrange
    thread = Thread.objects.get(pk=7)
    count_before = thread.comments.count()
    # Act
    res = api_client.post(f'{BASE}/threads/7/comments/', {'content': '공감합니다~'})
    # Assert
    assert res.status_code == 201
    assert list(res.data.keys()) == COMMENT_KEYS
    assert res.data['thread'] == {'title': thread.title}
    assert res.data['content'] == '공감합니다~'
    assert thread.comments.count() == count_before + 1
    assert Comment.objects.get(pk=res.data['id']).thread_id == 7


@pytest.mark.parametrize('payload', [{}, {'content': ''}])
def test_create_comment_invalid(api_client, loaded_db, payload):
    res = api_client.post(f'{BASE}/threads/1/comments/', payload)

    assert res.status_code == 400
    assert 'content' in res.data
    assert Comment.objects.count() == 18


def test_create_comment_thread_404(api_client, loaded_db):
    res = api_client.post(f'{BASE}/threads/9999/comments/', {'content': 'x'})

    assert res.status_code == 404
    assert Comment.objects.count() == 18


# ===========================================================================
# F814 댓글 상세 · 수정 · 삭제
# ===========================================================================
def test_comment_detail_get(api_client, loaded_db):
    res = api_client.get(f'{BASE}/comments/1/')

    assert res.status_code == 200
    assert list(res.data.keys()) == COMMENT_KEYS
    assert res.data['id'] == 1
    assert res.data['thread'] == {'title': '감동과 슬픔이 공존하는 이야기'}


def test_comment_detail_put(api_client, loaded_db):
    res = api_client.put(f'{BASE}/comments/1/', {'content': '수정된 댓글'})

    assert res.status_code == 200
    assert res.data['content'] == '수정된 댓글'
    comment = Comment.objects.get(pk=1)
    assert comment.content == '수정된 댓글'
    assert comment.thread_id == 1
    assert comment.updated_at > comment.created_at


@pytest.mark.parametrize('payload', [{}, {'content': ''}])
def test_comment_detail_put_invalid(api_client, loaded_db, payload):
    # Arrange
    before = Comment.objects.get(pk=1).content
    # Act
    res = api_client.put(f'{BASE}/comments/1/', payload)
    # Assert
    assert res.status_code == 400
    assert Comment.objects.get(pk=1).content == before


def test_comment_detail_delete(api_client, loaded_db):
    res = api_client.delete(f'{BASE}/comments/1/')

    assert res.status_code == 204
    assert res.content == b''
    assert not Comment.objects.filter(pk=1).exists()
    assert Thread.objects.filter(pk=1).exists()  # 댓글을 지워도 게시글은 유지
    assert Comment.objects.count() == 17


@pytest.mark.parametrize('method', ['get', 'put', 'delete'])
def test_comment_detail_404(api_client, loaded_db, method):
    res = getattr(api_client, method)(f'{BASE}/comments/9999/', {'content': 'x'})

    assert res.status_code == 404


# ===========================================================================
# F815 도서 검색
# ===========================================================================
def search(api_client, **params):
    return api_client.get(f'{BASE}/books/search/', params)


def test_search_by_title(api_client, loaded_db):
    res = search(api_client, q='데미안')

    assert res.status_code == 200
    assert len(res.data) == 1
    assert res.data[0]['title'] == '데미안'
    assert list(res.data[0].keys()) == BOOK_LIST_KEYS


def test_search_by_author(api_client, loaded_db):
    res = search(api_client, q='한강')

    assert res.status_code == 200
    assert len(res.data) == 7
    assert all(book['author'] == '한강' for book in res.data)


def test_search_partial_match(api_client, loaded_db):
    # 제목 일부('소년이')만으로도 검색
    res = search(api_client, q='소년이')

    assert [b['id'] for b in res.data] == [1]


@pytest.mark.parametrize('keyword', ['david cho', 'DAVID CHO', 'David Cho'])
def test_search_case_insensitive(api_client, loaded_db, keyword):
    res = search(api_client, q=keyword)

    assert sorted(b['id'] for b in res.data) == [23, 34]


def test_search_strips_whitespace(api_client, loaded_db):
    res = search(api_client, q='  데미안  ')

    assert [b['title'] for b in res.data] == ['데미안']


def test_search_title_or_author_no_duplicates(api_client, loaded_db):
    # 도서 22 는 제목과 작가 모두 'ETS' 를 포함 → OR 조건이어도 한 번만 나와야 한다
    res = search(api_client, q='ETS')

    ids = [b['id'] for b in res.data]
    assert 22 in ids
    assert len(ids) == len(set(ids))
    expected = Book.objects.filter(title__icontains='ets') | Book.objects.filter(
        author__icontains='ets'
    )
    assert sorted(ids) == sorted(expected.values_list('pk', flat=True))


def test_search_no_result(api_client, loaded_db):
    res = search(api_client, q='존재하지않는검색어')

    assert res.status_code == 200
    assert res.data == []


@pytest.mark.parametrize('params', [{}, {'q': ''}, {'q': '   '}])
def test_search_without_keyword(api_client, loaded_db, params):
    res = search(api_client, **params)

    assert res.status_code == 200
    assert res.data == {'message': '검색어를 입력해주세요.'}


@pytest.mark.parametrize('param', ['search', 'keyword'])
def test_search_param_alias(api_client, loaded_db, param):
    res = search(api_client, **{param: '데미안'})

    assert [b['title'] for b in res.data] == ['데미안']


def test_search_q_has_priority_over_alias(api_client, loaded_db):
    res = search(api_client, q='데미안', search='한강')

    assert [b['title'] for b in res.data] == ['데미안']


def test_search_does_not_change_db(api_client, loaded_db):
    search(api_client, q='한강')

    assert Book.objects.count() == 70


# ===========================================================================
# 허용되지 않은 HTTP Method → 405
# ===========================================================================
@pytest.mark.parametrize(
    'method, url',
    [
        ('post', '/categories/'),
        ('delete', '/categories/'),
        ('post', '/books/'),
        ('put', '/books/1/'),
        ('delete', '/books/1/'),
        ('post', '/books/search/'),
        ('post', '/threads/'),
        ('post', '/threads/1/'),
        ('patch', '/threads/1/'),
        ('get', '/books/1/threads/'),
        ('put', '/books/1/threads/'),
        ('get', '/threads/1/comments/'),
        ('delete', '/threads/1/comments/'),
        ('post', '/comments/1/'),
        ('patch', '/comments/1/'),
    ],
)
def test_method_not_allowed(api_client, loaded_db, method, url):
    res = getattr(api_client, method)(f'{BASE}{url}')

    assert res.status_code == 405
    assert 'detail' in res.data


def test_method_not_allowed_does_not_change_db(api_client, loaded_db):
    api_client.delete(f'{BASE}/books/1/')

    assert Book.objects.filter(pk=1).exists()


# ===========================================================================
# 브라우저(HTML) / API 클라이언트(JSON) 응답 분기
# ===========================================================================
def test_browsable_api_for_browser(api_client, loaded_db):
    res = api_client.get(f'{BASE}/books/', HTTP_ACCEPT='text/html')

    assert res.status_code == 200
    assert res['Content-Type'].startswith('text/html')
    assert b'Django REST framework' in res.content


def test_json_for_api_client(api_client, loaded_db):
    res = api_client.get(f'{BASE}/books/', HTTP_ACCEPT='application/json')

    assert res['Content-Type'] == 'application/json'


# ===========================================================================
# 쿼리 수 (N+1 방지 회귀 테스트)
# 데이터가 늘어나도 쿼리 수가 일정해야 한다.
# ===========================================================================
@pytest.mark.parametrize(
    'url, expected',
    [
        ('/categories/', 1),
        ('/books/', 1),
        ('/books/1/', 2),          # book+category JOIN, threads prefetch
        ('/threads/', 1),          # thread+book JOIN
        ('/threads/1/', 2),        # thread+book JOIN, comments prefetch
        ('/comments/1/', 1),       # comment+thread JOIN
        ('/books/search/?q=한강', 1),
    ],
)
def test_query_count(api_client, loaded_db, django_assert_num_queries, url, expected):
    with django_assert_num_queries(expected):
        res = api_client.get(f'{BASE}{url}')
    assert res.status_code == 200


def test_thread_list_query_count_constant(api_client, loaded_db, django_assert_num_queries):
    # Arrange : 게시글을 20개 더 만들어도
    Thread.objects.bulk_create(
        Thread(book_id=pk, title='t', content='c', reading_date='2025-01-01')
        for pk in range(1, 21)
    )
    # Act / Assert : 쿼리는 여전히 1번
    with django_assert_num_queries(1):
        res = api_client.get(f'{BASE}/threads/')
    assert len(res.data) == 29
