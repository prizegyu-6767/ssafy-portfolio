"""
Serializer 단위 테스트

HTTP 요청 없이 Serializer 만 직접 호출해서
1) Model → JSON 변환 결과(키, 중첩 구조, 개수 계산)
2) 요청 데이터 유효성 검사(필수 필드, 날짜 형식, 길이 제한, 읽기 전용 필드)
를 확인한다. 모든 테스트는 AAA(Arrange-Act-Assert) 순서로 작성했다.
"""
import pytest

from books.models import Book, Comment, Thread
from books.serializers import (
    BookDetailSerializer,
    CommentSerializer,
    ThreadDetailSerializer,
    ThreadSerializer,
)

pytestmark = pytest.mark.django_db


def make_thread(book, title='제목'):
    return Thread.objects.create(
        book=book, title=title, content='내용', reading_date='2025-01-01'
    )


# ---------------------------------------------------------------------------
# 출력(직렬화) : num_of_threads 0-1-N
# ---------------------------------------------------------------------------
class TestNumOfThreads:
    def test_zero(self, loaded_db):
        # Arrange
        book = Book.objects.get(pk=2)  # fixture 상 게시글이 없는 도서
        # Act
        data = BookDetailSerializer(book).data
        # Assert
        assert data['num_of_threads'] == 0
        assert data['threads'] == []

    def test_one(self, loaded_db):
        book = Book.objects.get(pk=2)
        make_thread(book)

        data = BookDetailSerializer(book).data

        assert data['num_of_threads'] == 1
        assert len(data['threads']) == 1

    def test_many(self, loaded_db):
        book = Book.objects.get(pk=1)  # fixture 상 게시글 3개

        data = BookDetailSerializer(book).data

        assert data['num_of_threads'] == 3
        assert [t['id'] for t in data['threads']] == [1, 2, 3]

    def test_count_matches_list_length(self, loaded_db):
        for book in Book.objects.all():
            data = BookDetailSerializer(book).data
            assert data['num_of_threads'] == len(data['threads']) == book.threads.count()


# ---------------------------------------------------------------------------
# 출력(직렬화) : num_of_comments 0-1-N
# ---------------------------------------------------------------------------
class TestNumOfComments:
    def test_zero(self, loaded_db):
        thread = make_thread(Book.objects.get(pk=2))

        data = ThreadDetailSerializer(thread).data

        assert data['num_of_comments'] == 0
        assert data['comments'] == []

    def test_one(self, loaded_db):
        thread = make_thread(Book.objects.get(pk=2))
        Comment.objects.create(thread=thread, content='하나')

        data = ThreadDetailSerializer(thread).data

        assert data['num_of_comments'] == 1
        assert data['comments'][0]['content'] == '하나'
        assert data['comments'][0]['thread'] == {'title': thread.title}

    def test_many(self, loaded_db):
        thread = Thread.objects.get(pk=1)  # fixture 상 댓글 2개

        data = ThreadDetailSerializer(thread).data

        assert data['num_of_comments'] == 2
        assert [c['id'] for c in data['comments']] == [1, 2]


# ---------------------------------------------------------------------------
# 입력(역직렬화) : 유효성 검사
# ---------------------------------------------------------------------------
VALID_THREAD = {'title': '제목', 'content': '내용', 'reading_date': '2025-02-12'}


class TestThreadValidation:
    def test_valid(self):
        serializer = ThreadSerializer(data=VALID_THREAD)

        assert serializer.is_valid(), serializer.errors

    @pytest.mark.parametrize('missing', ['title', 'content', 'reading_date'])
    def test_required_field_missing(self, missing):
        data = {k: v for k, v in VALID_THREAD.items() if k != missing}

        serializer = ThreadSerializer(data=data)

        assert not serializer.is_valid()
        assert list(serializer.errors) == [missing]

    @pytest.mark.parametrize('field', ['title', 'content'])
    def test_blank_not_allowed(self, field):
        serializer = ThreadSerializer(data={**VALID_THREAD, field: ''})

        assert not serializer.is_valid()
        assert field in serializer.errors

    @pytest.mark.parametrize('bad_date', ['2025-13-01', '2025-02-30', '2025/02/12', 'abc', ''])
    def test_invalid_date(self, bad_date):
        serializer = ThreadSerializer(data={**VALID_THREAD, 'reading_date': bad_date})

        assert not serializer.is_valid()
        assert 'reading_date' in serializer.errors

    def test_title_max_length_boundary(self):
        # 경계값 : max_length=100 → 100자 통과, 101자 실패
        ok = ThreadSerializer(data={**VALID_THREAD, 'title': 'a' * 100})
        too_long = ThreadSerializer(data={**VALID_THREAD, 'title': 'a' * 101})

        assert ok.is_valid()
        assert not too_long.is_valid()
        assert 'title' in too_long.errors

    def test_read_only_fields_are_ignored(self, loaded_db):
        # 요청 body 에 book / id / created_at 을 넣어도 무시되어야 한다.
        book = Book.objects.get(pk=2)
        data = {
            **VALID_THREAD,
            'id': 999,
            'book': {'title': '해킹'},
            'created_at': '2000-01-01T00:00:00Z',
        }

        serializer = ThreadSerializer(data=data)
        assert serializer.is_valid(), serializer.errors
        thread = serializer.save(book=book)

        assert thread.pk != 999
        assert thread.book_id == 2
        assert thread.created_at.year != 2000

    def test_detail_serializer_update_keeps_book(self, loaded_db):
        thread = Thread.objects.get(pk=1)

        serializer = ThreadDetailSerializer(thread, data=VALID_THREAD)
        assert serializer.is_valid(), serializer.errors
        serializer.save()

        thread.refresh_from_db()
        assert thread.title == '제목'
        assert thread.book_id == 1


class TestCommentValidation:
    def test_valid(self):
        assert CommentSerializer(data={'content': '댓글'}).is_valid()

    @pytest.mark.parametrize('data', [{}, {'content': ''}])
    def test_content_required(self, data):
        serializer = CommentSerializer(data=data)

        assert not serializer.is_valid()
        assert 'content' in serializer.errors

    def test_thread_is_read_only(self, loaded_db):
        # body 로 thread 를 바꿀 수 없다 (대상 게시글은 URL 로 결정)
        comment = Comment.objects.get(pk=1)

        serializer = CommentSerializer(comment, data={'content': '수정', 'thread': 5})
        assert serializer.is_valid()
        serializer.save()

        comment.refresh_from_db()
        assert comment.thread_id == 1
        assert comment.content == '수정'
