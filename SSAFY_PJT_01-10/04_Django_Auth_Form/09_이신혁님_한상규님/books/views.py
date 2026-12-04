from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from .forms import BookForm
from .models import Book
from .utils import fill_author_info


# F412 : 전체 도서 조회 (누구나 볼 수 있음)
@require_http_methods(['GET'])
def index(request):
    books = Book.objects.order_by('-pk')
    context = {'books': books}
    return render(request, 'books/index.html', context)


# F413 · F417 : 도서 생성 (로그인 사용자만)
@login_required
@require_http_methods(['GET', 'POST'])
def create(request):
    if request.method == 'POST':
        form = BookForm(request.POST)
        if form.is_valid():
            book = form.save(commit=False)
            # 심화 F417 : 저자 이름으로 작가 정보 생성 후 함께 저장
            fill_author_info(book)
            book.save()
            messages.success(request, f"'{book.title}' 도서를 등록했습니다.")
            return redirect('books:detail', book.pk)
    else:
        form = BookForm()
    context = {'form': form}
    return render(request, 'books/create.html', context)


# F414 : 단일 도서 조회
@require_http_methods(['GET'])
def detail(request, pk):
    book = get_object_or_404(Book, pk=pk)
    context = {'book': book}
    return render(request, 'books/detail.html', context)


# F415 : 도서 수정 (로그인 사용자만)
@login_required
@require_http_methods(['GET', 'POST'])
def update(request, pk):
    book = get_object_or_404(Book, pk=pk)
    old_author = book.author
    if request.method == 'POST':
        form = BookForm(request.POST, instance=book)
        if form.is_valid():
            book = form.save(commit=False)
            # 저자가 바뀐 경우에만 작가 정보를 다시 생성
            if book.author != old_author:
                fill_author_info(book)
            book.save()
            messages.success(request, '도서 정보를 수정했습니다.')
            return redirect('books:detail', book.pk)
    else:
        form = BookForm(instance=book)
    context = {'form': form, 'book': book}
    return render(request, 'books/update.html', context)


# F416 : 도서 삭제 (로그인 사용자 + POST 요청만)
# ※ @login_required 를 쓰면 비로그인 사용자가 로그인 화면(?next=/books/1/delete/)으로 갔다가
#   로그인 후 삭제 주소로 GET 이동 -> 405 에러가 남. 그래서 함수 안에서 직접 로그인 여부 확인
@require_POST
def delete(request, pk):
    if not request.user.is_authenticated:
        return redirect('accounts:login')
    book = get_object_or_404(Book, pk=pk)
    book.delete()
    return redirect('books:index')
