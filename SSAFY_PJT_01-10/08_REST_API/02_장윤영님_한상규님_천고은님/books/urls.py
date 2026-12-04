from django.urls import path

from . import views

urlpatterns = [
    # F807
    path('categories/', views.category_list),
    # F808
    path('books/', views.book_list),
    # F815 (books/<int:book_pk>/ 보다 먼저 배치)
    path('books/search/', views.book_search),
    # F809
    path('books/<int:book_pk>/', views.book_detail),
    # F812
    path('books/<int:book_pk>/threads/', views.create_thread),
    # F810
    path('threads/', views.thread_list),
    # F811
    path('threads/<int:thread_pk>/', views.thread_detail),
    # F813
    path('threads/<int:thread_pk>/comments/', views.create_comment),
    # F814
    path('comments/<int:comment_pk>/', views.comment_detail),
]
