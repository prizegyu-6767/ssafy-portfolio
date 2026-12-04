from django.urls import path
from . import views

app_name = 'comments'

urlpatterns = [
    path('', views.index, name='index'),
    path('result/<int:pk>/', views.result_detail, name='result_detail'),
]
