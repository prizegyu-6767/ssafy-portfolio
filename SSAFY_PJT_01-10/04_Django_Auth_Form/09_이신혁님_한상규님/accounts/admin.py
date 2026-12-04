from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


class CustomUserAdmin(UserAdmin):
    # 기본 UserAdmin 화면에 추가 정보 칸을 덧붙임
    fieldsets = UserAdmin.fieldsets + (
        (
            '추가 정보',
            {
                'fields': (
                    'gender',
                    'age',
                    'weekly_avg_reading_time',
                    'annual_reading_amount',
                    'interested_genres',
                )
            },
        ),
    )


admin.site.register(User, CustomUserAdmin)
