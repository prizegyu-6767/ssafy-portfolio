from django.contrib import admin
from .models import Book, Thread, Comment

admin.site.register(Book)
admin.site.register(Thread)
admin.site.register(Comment)
