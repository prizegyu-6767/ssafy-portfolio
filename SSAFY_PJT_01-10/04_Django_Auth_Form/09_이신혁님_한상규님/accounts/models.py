from django.contrib.auth.models import AbstractUser
from django.core.validators import MinValueValidator
from django.db import models


# F402 : AbstractUser 를 상속받는 커스텀 User
# ※ username · password · email · first_name · last_name 등 기본 필드는 그대로 물려받음
class User(AbstractUser):
    # F418 : 회원가입 시 받을 추가 정보
    GENDER_CHOICES = [
        ('M', '남성'),
        ('F', '여성'),
    ]
    # 관심 장르 선택지 (DB 에는 'NOVEL,SCIENCE' 처럼 콤마로 이어 붙여 저장)
    GENRE_CHOICES = [
        ('NOVEL', '소설/시/희곡'),
        ('ECONOMY', '경제/경영'),
        ('SELF', '자기계발'),
        ('HUMANITIES', '인문/교양'),
        ('SCIENCE', '과학'),
        ('HOBBY', '취미/실용'),
        ('KIDS', '어린이/청소년'),
    ]

    gender = models.CharField(
        max_length=1, choices=GENDER_CHOICES, blank=True, verbose_name='성별'
    )
    # 나이 · 주간 평균 독서 시간 · 연간 독서량 : 양의 정수만 입력 가능
    # ※ PositiveIntegerField 는 0 을 허용하므로 MinValueValidator(1) 로 1 이상만 허용
    age = models.PositiveIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1)], verbose_name='나이'
    )
    weekly_avg_reading_time = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
        verbose_name='주간 평균 독서 시간(시간)',
    )
    annual_reading_amount = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
        verbose_name='연간 독서량(권)',
    )
    interested_genres = models.CharField(
        max_length=600, blank=True, verbose_name='관심 장르'
    )

    def get_genre_list(self):
        """'NOVEL,SCIENCE' -> ['NOVEL', 'SCIENCE']"""
        return self.interested_genres.split(',') if self.interested_genres else []

    def get_genres_display(self):
        """'NOVEL,SCIENCE' -> '소설/시/희곡, 과학'"""
        labels = dict(self.GENRE_CHOICES)
        return ', '.join(labels.get(g, g) for g in self.get_genre_list())

    def get_full_name_kr(self):
        """한국식 이름 : 성 + 이름"""
        return f'{self.last_name}{self.first_name}'
