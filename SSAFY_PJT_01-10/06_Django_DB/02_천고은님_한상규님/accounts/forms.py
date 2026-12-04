from django import forms
from django.contrib.auth.forms import UserCreationForm, UserChangeForm
from django.contrib.auth import get_user_model
from .models import Category

User = get_user_model()

class CustomUserCreationForm(UserCreationForm):
    preferred_categories = forms.ModelMultipleChoiceField(
        queryset=Category.objects.all(),
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input'}),
        required=False,
        label='관심 장르'
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = (
            'username',
            'email',
            'first_name',
            'last_name',
            'gender',
            'age',
            'weekly_reading_time',
            'annual_reading_volume',
            'profile_image',
            'preferred_categories',
        )
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'gender': forms.Select(attrs={'class': 'form-select'}),
            'age': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
            'weekly_reading_time': forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
            'annual_reading_volume': forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
            'profile_image': forms.FileInput(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'password' in self.fields:
            self.fields['password'].widget.attrs.update({'class': 'form-control'})
        if 'password_confirm' in self.fields:
            self.fields['password_confirm'].widget.attrs.update({'class': 'form-control'})
        # Also style password confirmation if present in fields
        for field_name in ['password1', 'password2']:
            if field_name in self.fields:
                self.fields[field_name].widget.attrs.update({'class': 'form-control'})

class CustomUserChangeForm(UserChangeForm):
    password = None  # Remove password hash display

    preferred_categories = forms.ModelMultipleChoiceField(
        queryset=Category.objects.all(),
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input'}),
        required=False,
        label='관심 장르'
    )

    class Meta:
        model = User
        fields = (
            'first_name',
            'last_name',
            'email',
            'gender',
            'age',
            'weekly_reading_time',
            'annual_reading_volume',
            'profile_image',
            'preferred_categories',
        )
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'gender': forms.Select(attrs={'class': 'form-select'}),
            'age': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
            'weekly_reading_time': forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
            'annual_reading_volume': forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
            'profile_image': forms.FileInput(attrs={'class': 'form-control'}),
        }
