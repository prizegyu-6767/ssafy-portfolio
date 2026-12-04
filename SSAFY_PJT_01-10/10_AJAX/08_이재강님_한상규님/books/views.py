from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.utils.text import Truncator
from django.views.decorators.http import (
    require_http_methods,
    require_safe,
    require_POST,
)
from django.contrib.auth.decorators import login_required

from .models import Category
from .models import Book, Thread, Comment
from .forms import ThreadForm, CommentForm
from .recommendations import recommend_with_meta
from .utils import (
    ajax_login_required,
    generate_image_with_openai,
)


# Index 페이지 / F1004 장르별 필터링
def get_selected_category(raw_value):
    """쿼리스트링의 category 값을 Category 객체로 바꾼다.

    빈 값·'all' 은 전체(None). 숫자가 아니면 ValueError, 없는 ID 면 Category.DoesNotExist.
    """
    if raw_value in (None, "", "all"):
        return None
    return Category.objects.get(pk=int(raw_value))


def books_in(category):
    books = Book.objects.select_related("category").order_by("pk")
    return books.filter(category=category) if category else books


@require_safe
def index(request):
    # 첫 접속은 전체 도서. ?category=<id> 로 직접 들어와도 같은 화면을 보여준다(새로고침·북마크 대비).
    try:
        selected = get_selected_category(request.GET.get("category"))
    except (ValueError, Category.DoesNotExist):
        selected = None
    books = books_in(selected)
    context = {
        "books": books,
        "books_count": books.count(),
        "categories": Category.objects.order_by("pk"),
        "selected_category": selected,
    }
    return render(request, "books/index.html", context)


@require_safe
def filter_category(request):
    try:
        category = get_selected_category(request.GET.get("category"))
    except ValueError:
        return JsonResponse({"error": "잘못된 분류 값입니다."}, status=400)
    except Category.DoesNotExist:
        return JsonResponse({"error": "존재하지 않는 분류입니다."}, status=404)

    rows = books_in(category).values("pk", "title", "description", "cover", "author")
    books = [
        {
            "pk": row["pk"],
            "title": row["title"],
            "author": row["author"],
            "cover": row["cover"],
            "description": Truncator(row["description"]).chars(180),
            "detail_url": reverse("books:detail", args=[row["pk"]]),
        }
        for row in rows
    ]
    return JsonResponse({
        "category": (
            {"pk": category.pk, "name": category.name} if category else {"pk": None, "name": "전체"}
        ),
        "count": len(books),
        "books": books,
    })


RECOMMEND_SOURCE_LABELS = {
    "gms": "AI 임베딩(text-embedding-3-small) 유사도",
    "local": "줄거리 키워드(TF-IDF) 유사도",
    "rule": "같은 장르·작가·평점 기준",
}


@require_safe
def detail(request, book_pk):
    book = get_object_or_404(Book.objects.select_related("category"), pk=book_pk)
    # F1005: 추천 실패가 페이지 오류로 번지지 않도록 recommend_with_meta 내부에서 모든 예외를 흡수한다.
    related, source = recommend_with_meta(book, top_n=3)
    context = {
        "book": book,
        "related": related,
        "recommend_source": RECOMMEND_SOURCE_LABELS.get(source, ""),
    }
    return render(request, "books/detail.html", context)

@login_required
@require_http_methods(["GET", "POST"])
def thread_create(request, book_pk):
    book = get_object_or_404(Book, pk=book_pk)
    if request.method == "POST":
        form = ThreadForm(request.POST, request.FILES)
        if form.is_valid():
            thread = form.save(commit=False)
            thread.book = book
            thread.user = request.user
            thread.save()

            generated_image_path = generate_image_with_openai(thread.title, thread.content, book.title, book.author)
            if generated_image_path:
                thread.cover_img = generated_image_path
                thread.save()
                
            return redirect("books:thread_detail", book.pk, thread.pk)
    else:
        form = ThreadForm()
    context = {
        "form": form,
        "book": book,
    }
    return render(request, "books/thread_create.html", context)


@login_required
@require_safe
def thread_detail(request, book_pk, thread_pk):
    book = get_object_or_404(Book, pk=book_pk)
    thread = get_object_or_404(Thread, pk=thread_pk, book_id=book_pk)
    comment_form = CommentForm()
    context = {
        "book" : book,
        "thread": thread,
        "comment_form" : comment_form,
        "comments": thread.comments.select_related("user").order_by("created_at", "pk"),
        "is_liked": thread.likes.filter(pk=request.user.pk).exists(),
    }
    return render(request, "books/thread_detail.html", context)



@login_required
@require_http_methods(["GET", "POST"])
def thread_update(request, book_pk, thread_pk):
    book = get_object_or_404(Book, pk=book_pk)
    thread = get_object_or_404(Thread, pk=thread_pk, book_id=book_pk)
    comment_form = CommentForm(request.POST)
    if thread.user == request.user:
        if request.method == "POST":
            form = ThreadForm(request.POST, request.FILES, instance=thread)
            if form.is_valid():
                form.save()  
                return redirect('books:thread_detail', book_pk=book.pk, thread_pk=thread.pk)
        else:
            form = ThreadForm(instance=thread)
    else :
        return redirect('books:index') 
    context = {
        "form": form,
        "book": book,
        "comment_form" : comment_form,
    }
    return render(request, "books/thread_update.html", context)


@login_required
@require_POST
def thread_delete(request, book_pk, thread_pk):
    thread = get_object_or_404(Thread, pk=thread_pk, book_id=book_pk)
    if thread.user == request.user:
        thread.delete()
    return redirect("books:detail", book_pk)


# F1002 쓰레드 좋아요 (비동기)
@ajax_login_required
@require_POST
def likes(request, book_pk, thread_pk):
    thread = get_object_or_404(Thread, pk=thread_pk, book_id=book_pk)
    if thread.likes.filter(pk=request.user.pk).exists():
        thread.likes.remove(request.user)
        is_liked = False
    else:
        thread.likes.add(request.user)
        is_liked = True
    return JsonResponse({
        "is_liked": is_liked,
        "likes_count": thread.likes.count(),
    })


# F1003 쓰레드 댓글 생성 / 삭제 (비동기)
def serialize_comment(comment, book_pk):
    return {
        "comment_pk": comment.pk,
        "content": comment.content,
        "username": comment.user.username,
        "profile_url": reverse("accounts:profile", args=[comment.user.username]),
        "created_at": timezone.localtime(comment.created_at).strftime("%Y.%m.%d %H:%M"),
        "delete_url": reverse("books:delete_comment", args=[book_pk, comment.pk]),
    }


@ajax_login_required
@require_POST
def create_comment(request, book_pk, thread_pk):
    thread = get_object_or_404(Thread, pk=thread_pk, book_id=book_pk)
    form = CommentForm(request.POST)
    if not form.is_valid():
        return JsonResponse({"error": "댓글을 1~100자로 입력하세요."}, status=400)
    comment = form.save(commit=False)
    comment.thread = thread
    comment.user = request.user
    comment.save()
    return JsonResponse({
        "comment": serialize_comment(comment, book_pk),
        "comments_count": thread.comments.count(),
    }, status=201)


@ajax_login_required
@require_POST
def delete_comment(request, book_pk, comment_pk):
    comment = get_object_or_404(Comment, pk=comment_pk, thread__book_id=book_pk)
    # 화면에서 버튼을 숨기는 것과 별개로, 서버에서 작성자 본인인지 다시 검사한다.
    if comment.user_id != request.user.pk:
        return JsonResponse({"error": "작성자만 삭제할 수 있습니다."}, status=403)
    thread = comment.thread
    comment.delete()
    return JsonResponse({
        "comment_pk": comment_pk,
        "comments_count": thread.comments.count(),
    })
