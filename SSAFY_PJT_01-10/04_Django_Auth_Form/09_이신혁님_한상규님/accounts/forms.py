from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    UserChangeForm,
    UserCreationForm,
)

User = get_user_model()

# 추가 정보 칸 공통 설정 (회원가입 · 회원정보 수정 폼이 함께 사용)
EXTRA_FIELDS = [
    'email',
    'last_name',
    'first_name',
    'gender',
    'age',
    'weekly_avg_reading_time',
    'annual_reading_amount',
    'interested_genres',
]
EXTRA_LABELS = {
    'username': '아이디',
    'email': '이메일',
    'last_name': '성',
    'first_name': '이름',
    'gender': '성별',
    'age': '나이',
    'weekly_avg_reading_time': '주간 평균 독서 시간(시간)',
    'annual_reading_amount': '연간 독서량(권)',
}
EXTRA_WIDGETS = {
    'username': forms.TextInput(attrs={'class': 'form-control'}),
    'email': forms.EmailInput(attrs={'class': 'form-control'}),
    'last_name': forms.TextInput(attrs={'class': 'form-control'}),
    'first_name': forms.TextInput(attrs={'class': 'form-control'}),
    'gender': forms.Select(attrs={'class': 'form-select'}),
    'age': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
    'weekly_avg_reading_time': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
    'annual_reading_amount': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
}


def genres_field():
    """관심 장르 : 여러 개 고르는 체크박스 (cleaned_data 에 리스트로 들어옴)"""
    return forms.MultipleChoiceField(
        choices=User.GENRE_CHOICES,
        required=False,
        label='관심 장르',
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input'}),
    )


class CustomAuthenticationForm(AuthenticationForm):
    """로그인 폼 (F406)"""

    username = forms.CharField(
        label='아이디',
        widget=forms.TextInput(attrs={'class': 'form-control', 'autofocus': True}),
    )
    password = forms.CharField(
        label='비밀번호',
        strip=False,
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
    )


class CustomUserCreationForm(UserCreationForm):
    """회원가입 폼 (F403, F408, F418)"""

    # 모델의 interested_genres(문자열) 를 같은 이름의 MultipleChoiceField 로 바꿔 끼움
    interested_genres = genres_field()

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ['username'] + EXTRA_FIELDS
        labels = EXTRA_LABELS
        widgets = EXTRA_WIDGETS

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # password1 · password2 는 모델 필드가 아니므로 생성자에서 label · 위젯 재설정
        self.fields['password1'].label = '비밀번호'
        self.fields['password2'].label = '비밀번호 확인'
        self.fields['password1'].widget.attrs.update({'class': 'form-control'})
        self.fields['password2'].widget.attrs.update({'class': 'form-control'})
        # Django 5.1+ 의 "비밀번호 기반 인증" 선택 칸은 사용하지 않음
        self.fields.pop('usable_password', None)
        # 화면에 그려지는 순서 : 아이디 -> 비밀번호 -> 비밀번호 확인 -> 추가 정보
        self.order_fields(['username', 'password1', 'password2'] + EXTRA_FIELDS)


class CustomUserChangeForm(UserChangeForm):
    """회원정보 수정 폼 (F409, F418)"""

    # 비밀번호 칸은 비밀번호 변경 화면에서만 다루도록 제거
    # ※ fields 에 is_staff · is_superuser 등 권한 칸을 넣지 않아 일반 사용자에게 노출되지 않음
    password = None
    interested_genres = genres_field()

    class Meta(UserChangeForm.Meta):
        model = User
        fields = EXTRA_FIELDS
        labels = EXTRA_LABELS
        widgets = EXTRA_WIDGETS

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # 명세서 <그림 11> 순서 : 성 -> 이름 -> 이메일 -> 추가 정보
        self.order_fields(['last_name', 'first_name', 'email'])


class CustomPasswordChangeForm(PasswordChangeForm):
    """비밀번호 변경 폼 (F411)"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        labels = {
            'old_password': '현재 비밀번호',
            'new_password1': '새 비밀번호',
            'new_password2': '새 비밀번호 확인',
        }
        for name, label in labels.items():
            self.fields[name].label = label
            self.fields[name].widget.attrs.update({'class': 'form-control'})
