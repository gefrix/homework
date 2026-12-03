from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from users.models import User


class BootstrapFormMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'


class RegistrationForm(BootstrapFormMixin, UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('email',)
        widgets = {'email': forms.EmailInput(attrs={'autocomplete': 'email'})}

    def clean_email(self):
        return User.objects.normalize_email(self.cleaned_data['email'])


class EmailAuthenticationForm(BootstrapFormMixin, AuthenticationForm):
    # AuthenticationForm uses the name "username" for its authentication identifier.
    username = forms.EmailField(
        label='Электронная почта',
        widget=forms.EmailInput(attrs={'autocomplete': 'username', 'autofocus': True}),
    )
    error_messages = {
        **AuthenticationForm.error_messages,
        'invalid_login': 'Неверная электронная почта или пароль.',
    }


class ProfileForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ('avatar', 'phone', 'country')
        widgets = {
            'avatar': forms.ClearableFileInput(attrs={'accept': 'image/*'}),
            'phone': forms.TextInput(attrs={'type': 'tel', 'autocomplete': 'tel'}),
            'country': forms.TextInput(attrs={'autocomplete': 'country-name'}),
        }
