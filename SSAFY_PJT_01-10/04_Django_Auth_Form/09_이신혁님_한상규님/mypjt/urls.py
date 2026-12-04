from django.contrib import admin
from django.shortcuts import redirect
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    # 홈페이지(/) 로 들어오면 도서 목록으로 이동
    path('', lambda request: redirect('books:index')),
    path('books/', include('books.urls')),
    path('accounts/', include('accounts.urls')),
]
