from django import forms

from .models import Book


# F405 : 도서 입력 검증 · 저장 · 에러 메시지를 위한 ModelForm
class BookForm(forms.ModelForm):
    class Meta:
        model = Book
        # 작가 정보(author_info 등)는 AI 가 채우므로 사용자 입력 칸에서 제외
        fields = ['title', 'description', 'customer_review_rank', 'author']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 6}),
            'customer_review_rank': forms.NumberInput(
                attrs={'class': 'form-control', 'min': 0, 'max': 10}
            ),
            'author': forms.TextInput(attrs={'class': 'form-control'}),
        }
