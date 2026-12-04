from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


# F404 : 도서 데이터
class Book(models.Model):
    title = models.CharField(max_length=100, verbose_name='제목')
    description = models.TextField(verbose_name='설명')
    # 회원 리뷰 평점 : 0 ~ 10 점
    customer_review_rank = models.PositiveIntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(10)],
        verbose_name='회원 리뷰 평점',
        help_text='0 ~ 10 사이의 정수',
    )
    author = models.CharField(max_length=100, verbose_name='저자')

    # 심화 F417 : 생성형 AI · 위키백과로 채우는 작가 정보 (폼에서는 입력받지 않음)
    author_info = models.TextField(blank=True, verbose_name='작가 정보')
    author_works = models.TextField(blank=True, verbose_name='작가 대표작')
    author_image = models.URLField(max_length=500, blank=True, verbose_name='작가 사진')

    def __str__(self):
        return self.title
