from django.db import models
from django.contrib.auth.models import AbstractUser

class Category(models.Model):
    name = models.CharField(max_length=50, unique=True, verbose_name='장르명')

    class Meta:
        verbose_name_plural = 'Categories'

    def __str__(self):
        return self.name

class User(AbstractUser):
    GENDER_CHOICES = [
        ('M', '남성'),
        ('F', '여성'),
    ]
    gender = models.CharField(max_length=1, choices=GENDER_CHOICES, blank=True, null=True, verbose_name='성별')
    age = models.PositiveIntegerField(blank=True, null=True, verbose_name='나이')
    weekly_reading_time = models.PositiveIntegerField(blank=True, null=True, verbose_name='주간 평균 독서 시간(시간)')
    annual_reading_volume = models.PositiveIntegerField(blank=True, null=True, verbose_name='연간 독서량(권)')
    profile_image = models.ImageField(upload_to='profile/', blank=True, null=True, verbose_name='프로필 사진')

    # Recursive ManyToManyField for followings and followers
    followers = models.ManyToManyField(
        'self',
        symmetrical=False,
        related_name='followings',
        blank=True
    )

    # Preferred categories ManyToManyField
    preferred_categories = models.ManyToManyField(
        Category,
        related_name='users',
        blank=True,
        verbose_name='관심 장르'
    )

    def __str__(self):
        return self.username
