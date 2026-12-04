from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views.decorators.debug import sensitive_post_parameters
from django.views.generic import FormView, UpdateView
from users.forms import EmailAuthenticationForm, ProfileForm, RegistrationForm
from users.models import User


def send_welcome_email(email: str) -> None:
    send_mail(
        'Добро пожаловать в Skystore!',
        'Вы зарегистрировались в Skystore. Войдите с этой электронной почтой, чтобы открыть страницы товаров.',
        settings.DEFAULT_FROM_EMAIL,
        [email],
    )


@method_decorator(sensitive_post_parameters('password1', 'password2'), name='dispatch')
class RegistrationView(FormView):
    form_class = RegistrationForm
    template_name = 'users/register.html'
    success_url = reverse_lazy('users:login')

    def form_valid(self, form):
        try:
            with transaction.atomic():
                user = form.save()
                transaction.on_commit(lambda: send_welcome_email(user.email), robust=True)
        except IntegrityError:
            # Another registration may have saved the same email during form validation.
            if not User.objects.filter(email=form.cleaned_data['email']).exists():
                raise
            form.add_error('email', 'Пользователь с такой электронной почтой уже зарегистрирован.')
            return self.form_invalid(form)

        messages.success(self.request, 'Аккаунт создан. Теперь войдите в Skystore.')
        return super().form_valid(form)


class EmailLoginView(LoginView):
    authentication_form = EmailAuthenticationForm
    template_name = 'users/login.html'


class ProfileUpdateView(LoginRequiredMixin, UpdateView):
    form_class = ProfileForm
    template_name = 'users/profile.html'
    success_url = reverse_lazy('users:profile')

    def get_object(self, queryset=None):
        return self.request.user

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, 'Профиль сохранён.')
        return response
