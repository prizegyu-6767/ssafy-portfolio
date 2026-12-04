from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods, require_POST, require_safe
from django.http import HttpResponseForbidden
from accounts.models import Category
from .models import Book, Thread, Comment
from .forms import BookForm, ThreadForm, CommentForm

@require_safe
def index(request):
    category_id = request.GET.get('category')
    categories = Category.objects.all()
    if category_id:
        books = Book.objects.filter(category_id=category_id).select_related('user', 'category')
    else:
        books = Book.objects.all().select_related('user', 'category')
    context = {
        'books': books,
        'categories': categories,
        'selected_category': category_id,
    }
    return render(request, 'books/index.html', context)

@login_required
@require_http_methods(['GET', 'POST'])
def create(request):
    if request.method == 'POST':
        form = BookForm(request.POST)
        if form.is_valid():
            book = form.save(commit=False)
            book.user = request.user
            book.save()
            return redirect('books:detail', book.pk)
    else:
        form = BookForm()
    context = {
        'form': form,
    }
    return render(request, 'books/create.html', context)

@require_safe
def detail(request, book_pk):
    book = get_object_or_404(Book.objects.select_related('user', 'category'), pk=book_pk)
    threads = book.threads.select_related('user').all()
    context = {
        'book': book,
        'threads': threads,
    }
    return render(request, 'books/detail.html', context)

@login_required
@require_http_methods(['GET', 'POST'])
def update(request, book_pk):
    book = get_object_or_404(Book, pk=book_pk)
    if book.user != request.user:
        return HttpResponseForbidden("도서 수정 권한이 없습니다.")
    if request.method == 'POST':
        form = BookForm(request.POST, instance=book)
        if form.is_valid():
            form.save()
            return redirect('books:detail', book.pk)
    else:
        form = BookForm(instance=book)
    context = {
        'form': form,
        'book': book,
    }
    return render(request, 'books/update.html', context)

@login_required
@require_POST
def delete(request, book_pk):
    book = get_object_or_404(Book, pk=book_pk)
    if book.user != request.user:
        return HttpResponseForbidden("도서 삭제 권한이 없습니다.")
    book.delete()
    return redirect('books:index')

@login_required
@require_http_methods(['GET', 'POST'])
def thread_create(request, book_pk):
    book = get_object_or_404(Book, pk=book_pk)
    if request.method == 'POST':
        form = ThreadForm(request.POST, request.FILES)
        if form.is_valid():
            thread = form.save(commit=False)
            thread.book = book
            thread.user = request.user
            thread.save()
            return redirect('books:thread_detail', thread.pk)
    else:
        form = ThreadForm()
    context = {
        'form': form,
        'book': book,
    }
    return render(request, 'books/thread_create.html', context)

@require_safe
def thread_detail(request, thread_pk):
    thread = get_object_or_404(
        Thread.objects.select_related('book', 'user').prefetch_related('like_users'),
        pk=thread_pk
    )
    comments = thread.comments.select_related('user').all()
    comment_form = CommentForm()
    context = {
        'thread': thread,
        'comments': comments,
        'comment_form': comment_form,
    }
    return render(request, 'books/thread_detail.html', context)

@login_required
@require_http_methods(['GET', 'POST'])
def thread_update(request, thread_pk):
    thread = get_object_or_404(Thread, pk=thread_pk)
    if thread.user != request.user:
        return HttpResponseForbidden("독서 기록 수정 권한이 없습니다.")
    if request.method == 'POST':
        form = ThreadForm(request.POST, request.FILES, instance=thread)
        if form.is_valid():
            form.save()
            return redirect('books:thread_detail', thread.pk)
    else:
        form = ThreadForm(instance=thread)
    context = {
        'form': form,
        'thread': thread,
    }
    return render(request, 'books/thread_update.html', context)

@login_required
@require_POST
def thread_delete(request, thread_pk):
    thread = get_object_or_404(Thread, pk=thread_pk)
    if thread.user != request.user:
        return HttpResponseForbidden("독서 기록 삭제 권한이 없습니다.")
    book_pk = thread.book.pk
    thread.delete()
    return redirect('books:detail', book_pk)

@login_required
@require_POST
def like(request, thread_pk):
    thread = get_object_or_404(Thread, pk=thread_pk)
    if thread.like_users.filter(pk=request.user.pk).exists():
        thread.like_users.remove(request.user)
    else:
        thread.like_users.add(request.user)
    return redirect('books:thread_detail', thread.pk)

@login_required
@require_POST
def comment_create(request, thread_pk):
    thread = get_object_or_404(Thread, pk=thread_pk)
    form = CommentForm(request.POST)
    if form.is_valid():
        comment = form.save(commit=False)
        comment.thread = thread
        comment.user = request.user
        comment.save()
    return redirect('books:thread_detail', thread.pk)

@login_required
@require_POST
def comment_delete(request, thread_pk, comment_pk):
    thread = get_object_or_404(Thread, pk=thread_pk)
    comment = get_object_or_404(Comment, pk=comment_pk, thread=thread)
    if comment.user != request.user:
        return HttpResponseForbidden("댓글 삭제 권한이 없습니다.")
    comment.delete()
    return redirect('books:thread_detail', thread.pk)
