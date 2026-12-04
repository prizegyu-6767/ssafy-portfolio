from django import forms


class CompanySearchForm(forms.Form):
    company = forms.CharField(
        label='회사명',
        max_length=100,
        required=True,
        widget=forms.TextInput(
            attrs={
                'placeholder': '예: 삼성, 카카오, 현대',
                'autocomplete': 'off',
            }
        ),
    )

    def clean_company(self):
        company = self.cleaned_data['company'].strip()
        if not company:
            raise forms.ValidationError('회사명을 입력해주세요.')
        return company
