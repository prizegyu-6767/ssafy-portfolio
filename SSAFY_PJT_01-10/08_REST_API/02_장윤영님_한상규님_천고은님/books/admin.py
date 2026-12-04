from django.contrib import admin

from .models import Book, Category, Comment, Thread

admin.site.register(Category)
admin.site.register(Book)
admin.site.register(Thread)
admin.site.register(Comment)
