"""
books 앱 API view

데이터 흐름: URL(urls.py) → view(이 파일) → ORM 으로 Model 조회/저장
            → Serializer 로 JSON 변환·유효성 검사 → Response

- 허용 메서드는 @api_view([...]) 로 제한한다. 그 외 메서드는 DRF 가 405 를 반환한다.
- 없는 pk 는 get_object_or_404 로 404 를 반환한다.
- 잘못된 입력은 is_valid(raise_exception=True) 로 400 과 에러 내용을 반환한다.
"""
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import Book, Category, Comment, Thread
from .serializers import (
    BookDetailSerializer,
    BookListSerializer,
    CategorySerializer,
    CommentSerializer,
    ThreadDetailSerializer,
    ThreadListSerializer,
    ThreadSerializer,
)

# F815 검색어로 받을 쿼리 파라미터 이름. 앞에 있는 이름이 우선한다. (?q= 가 기본)
SEARCH_PARAMS = ('q', 'search', 'keyword')


# F807 카테고리 목록
@api_view(['GET'])
def category_list(request):
    categories = Category.objects.all()
    serializer = CategorySerializer(categories, many=True)
    return Response(serializer.data)


# F808 도서 목록
@api_view(['GET'])
def book_list(request):
    books = Book.objects.all()
    serializer = BookListSerializer(books, many=True)
    return Response(serializer.data)


# F809 도서 상세
@api_view(['GET'])
def book_detail(request, book_pk):
    # category(정참조, 1개) → select_related : JOIN 으로 한 번에 조회
    # threads(역참조, N개)  → prefetch_related : 쿼리 1번으로 모아서 조회
    queryset = Book.objects.select_related('category').prefetch_related('threads')
    book = get_object_or_404(queryset, pk=book_pk)
    serializer = BookDetailSerializer(book)
    return Response(serializer.data)


# F815 도서 검색 (제목 또는 작가, 부분 일치, 대소문자 무시)
@api_view(['GET'])
def book_search(request):
    keyword = ''
    for param in SEARCH_PARAMS:
        keyword = request.GET.get(param, '').strip()
        if keyword:
            break

    if not keyword:
        return Response({'message': '검색어를 입력해주세요.'})

    # Q 객체의 | 는 SQL 의 OR.
    # 같은 테이블의 두 컬럼만 비교하므로(JOIN 없음) 한 도서가 중복으로 나오지 않는다.
    books = Book.objects.filter(
        Q(title__icontains=keyword) | Q(author__icontains=keyword)
    )
    serializer = BookListSerializer(books, many=True)
    return Response(serializer.data)


# F810 게시글 목록
@api_view(['GET'])
def thread_list(request):
    # 각 게시글의 book.title 을 출력하므로 JOIN 으로 함께 가져와 N+1 쿼리를 막는다.
    threads = Thread.objects.select_related('book')
    serializer = ThreadListSerializer(threads, many=True)
    return Response(serializer.data)


# F811 게시글 상세 · 수정 · 삭제
@api_view(['GET', 'PUT', 'DELETE'])
def thread_detail(request, thread_pk):
    queryset = Thread.objects.select_related('book').prefetch_related('comments')
    thread = get_object_or_404(queryset, pk=thread_pk)

    if request.method == 'GET':
        serializer = ThreadDetailSerializer(thread)
        return Response(serializer.data)

    if request.method == 'PUT':
        serializer = ThreadDetailSerializer(thread, data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    # DELETE : 204 No Content 는 HTTP 표준상 본문을 보내지 않는다.
    thread.delete()  # 연결된 댓글은 on_delete=CASCADE 로 함께 삭제
    return Response(status=status.HTTP_204_NO_CONTENT)


# F812 게시글 생성
@api_view(['POST'])
def create_thread(request, book_pk):
    book = get_object_or_404(Book, pk=book_pk)
    serializer = ThreadSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    # 대상 도서는 요청 body 가 아니라 URL 의 book_pk 로 정한다.
    serializer.save(book=book)
    return Response(serializer.data, status=status.HTTP_201_CREATED)


# F813 댓글 생성
@api_view(['POST'])
def create_comment(request, thread_pk):
    thread = get_object_or_404(Thread, pk=thread_pk)
    serializer = CommentSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    # 대상 게시글은 URL 의 thread_pk 로 정한다.
    serializer.save(thread=thread)
    return Response(serializer.data, status=status.HTTP_201_CREATED)


# F814 댓글 상세 · 수정 · 삭제
@api_view(['GET', 'PUT', 'DELETE'])
def comment_detail(request, comment_pk):
    # 응답에 thread.title 이 들어가므로 JOIN 으로 함께 가져온다.
    queryset = Comment.objects.select_related('thread')
    comment = get_object_or_404(queryset, pk=comment_pk)

    if request.method == 'GET':
        serializer = CommentSerializer(comment)
        return Response(serializer.data)

    if request.method == 'PUT':
        serializer = CommentSerializer(comment, data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    comment.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)
