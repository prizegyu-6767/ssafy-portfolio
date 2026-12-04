from django.urls import path

from . import views

# NF401 : app_name + name 으로 URL 을 이름으로 참조 (주소가 바뀌어도 템플릿 · 뷰 수정 불필요)
app_name = 'accounts'
urlpatterns = [
    path('login/', views.login, name='login'),
    path('logout/', views.logout, name='logout'),
    path('signup/', views.signup, name='signup'),
    path('update/', views.update, name='update'),
    path('delete/', views.delete, name='delete'),
    path('password/', views.change_password, name='change_password'),
    path('profile/<str:username>/', views.profile, name='profile'),
]
