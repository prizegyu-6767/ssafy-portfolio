from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from accounts.models import Category

class Book(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='books',
        verbose_name='등록자'
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='books',
        verbose_name='장르'
    )
    title = models.CharField(max_length=200, verbose_name='도서 제목')
    description = models.TextField(verbose_name='설명')
    review_rank = models.IntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(10)],
        verbose_name='회원 리뷰 평점'
    )
    author = models.CharField(max_length=100, verbose_name='저자')
    author_info = models.TextField(blank=True, default='', verbose_name='작가 정보')
    author_works = models.TextField(blank=True, default='', verbose_name='대표작')

    def __str__(self):
        return self.title

class Thread(models.Model):
    book = models.ForeignKey(
        Book,
        on_delete=models.CASCADE,
        related_name='threads',
        verbose_name='도서'
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='threads',
        verbose_name='작성자'
    )
    title = models.CharField(max_length=200, verbose_name='제목')
    content = models.TextField(verbose_name='내용')
    reading_date = models.DateField(verbose_name='독서일')
    cover_image = models.ImageField(upload_to='thread_covers/', blank=True, null=True, verbose_name='표지 이미지')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='작성 시각')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='수정 시각')
    like_users = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name='like_threads',
        blank=True,
        verbose_name='좋아요 사용자 목록'
    )

    def __str__(self):
        return self.title

class Comment(models.Model):
    thread = models.ForeignKey(
        Thread,
        on_delete=models.CASCADE,
        related_name='comments',
        verbose_name='쓰레드'
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='comments',
        verbose_name='작성자'
    )
    content = models.CharField(max_length=300, verbose_name='댓글 내용')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='작성 시각')

    def __str__(self):
        return f"{self.user.username}: {self.content[:20]}"
