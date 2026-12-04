from django import forms
from .models import Book, Thread, Comment

class BookForm(forms.ModelForm):
    class Meta:
        model = Book
        fields = ('title', 'description', 'review_rank', 'author', 'category')
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '도서 제목을 입력하세요'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 6, 'placeholder': '도서 설명을 입력하세요'}),
            'review_rank': forms.NumberInput(attrs={'class': 'form-control', 'min': 1, 'max': 10, 'placeholder': '1 ~ 10 점수'}),
            'author': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '저자명을 입력하세요'}),
            'category': forms.Select(attrs={'class': 'form-select'}),
        }
        labels = {
            'title': 'Title:',
            'description': 'Description:',
            'review_rank': 'Customer review rank:',
            'author': 'Author:',
            'category': 'Category:',
        }

class ThreadForm(forms.ModelForm):
    class Meta:
        model = Thread
        fields = ('title', 'content', 'reading_date')
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '쓰레드 제목을 입력하세요'}),
            'content': forms.Textarea(attrs={'class': 'form-control', 'rows': 6, 'placeholder': '감상 및 독서 기록을 작성하세요'}),
            'reading_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
        }
        labels = {
            'title': '제목',
            'content': '내용',
            'reading_date': '독서일',
        }

class CommentForm(forms.ModelForm):
    class Meta:
        model = Comment
        fields = ('content',)
        widgets = {
            'content': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '댓글을 남겨보세요...'}),
        }
        labels = {
            'content': '',
        }
