from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User, Category

class CustomUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ('추가 정보', {'fields': ('gender', 'age', 'weekly_reading_time', 'annual_reading_volume', 'profile_image', 'preferred_categories')}),
    )

admin.site.register(User, CustomUserAdmin)
admin.site.register(Category)
