"""
books 앱 Serializer

- Model 인스턴스 → JSON(dict) 변환, 요청 데이터 → 유효성 검사 → Model 저장을 담당한다.
- 중첩 Serializer(book, category, threads, comments, thread)는 모두 read_only 이다.
  응답에는 보여주지만, 요청 body 로는 받지 않는다. (대상 도서/게시글은 URL 의 pk 로 정함)
- 쓰기 가능한 필드 : Thread → title, content, reading_date / Comment → content
"""

from rest_framework import serializers

from .models import Book, Category, Comment, Thread


# ---------------------------------------------------------------------------
# 중첩 표현용 (read only)
# ---------------------------------------------------------------------------
class BookTitleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Book
        fields = ('title',)


class ThreadTitleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Thread
        fields = ('title',)


# ---------------------------------------------------------------------------
# F807 카테고리
# ---------------------------------------------------------------------------
class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ('id', 'name')


# ---------------------------------------------------------------------------
# F808 / F815 도서 목록 · 검색
# ---------------------------------------------------------------------------
class BookListSerializer(serializers.ModelSerializer):
    class Meta:
        model = Book
        fields = ('id', 'title', 'author', 'isbn', 'cover')


# ---------------------------------------------------------------------------
# F809 도서 상세
# ---------------------------------------------------------------------------
class BookDetailSerializer(serializers.ModelSerializer):
    class ThreadInBookSerializer(serializers.ModelSerializer):
        class Meta:
            model = Thread
            fields = ('id', 'title', 'content', 'reading_date')

    category = CategorySerializer(read_only=True)
    threads = ThreadInBookSerializer(many=True, read_only=True)
    # SerializerMethodField : 값을 get_<필드명>() 메서드의 반환값으로 계산 (항상 읽기 전용)
    num_of_threads = serializers.SerializerMethodField()

    class Meta:
        model = Book
        fields = (
            'id',
            'category',
            'threads',
            'num_of_threads',
            'title',
            'description',
            'isbn',
            'cover',
            'publisher',
            'pub_date',
            'author',
            'customer_review_rank',
        )

    def get_num_of_threads(self, obj):
        # prefetch가 없으면 .count()는 COUNT 쿼리를 보낸다. prefetch 캐시가 있으면 count()도 캐시를 쓴다.
        # view 에서 prefetch_related('threads') 로 이미 가져온 목록의 길이를 세면 추가 쿼리가 없다.
        return len(obj.threads.all())


# ---------------------------------------------------------------------------
# F810 게시글 목록
# ---------------------------------------------------------------------------
class ThreadListSerializer(serializers.ModelSerializer):
    book = BookTitleSerializer(read_only=True)

    class Meta:
        model = Thread
        fields = ('id', 'title', 'book')


# ---------------------------------------------------------------------------
# F813 / F814 댓글
# ---------------------------------------------------------------------------
class CommentSerializer(serializers.ModelSerializer):
    thread = ThreadTitleSerializer(read_only=True)

    class Meta:
        model = Comment
        fields = ('id', 'thread', 'content', 'created_at', 'updated_at')


# ---------------------------------------------------------------------------
# F812 게시글 생성
# ---------------------------------------------------------------------------
class ThreadSerializer(serializers.ModelSerializer):
    book = BookTitleSerializer(read_only=True)

    class Meta:
        model = Thread
        fields = (
            'id',
            'book',
            'title',
            'content',
            'reading_date',
            'created_at',
            'updated_at',
        )


# ---------------------------------------------------------------------------
# F811 게시글 상세 (조회 · 수정)
# ---------------------------------------------------------------------------
class ThreadDetailSerializer(serializers.ModelSerializer):
    book = BookTitleSerializer(read_only=True)
    comments = CommentSerializer(many=True, read_only=True)
    num_of_comments = serializers.SerializerMethodField()

    class Meta:
        model = Thread
        fields = (
            'id',
            'book',
            'comments',
            'num_of_comments',
            'title',
            'content',
            'reading_date',
            'created_at',
            'updated_at',
        )

    def get_num_of_comments(self, obj):
        # prefetch_related('comments') 로 가져온 목록을 재사용 (추가 쿼리 없음)
        return len(obj.comments.all())
