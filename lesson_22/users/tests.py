from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image

User = get_user_model()
TEST_PASSWORD = 'Cardboard-Harbor_270!'


class RegistrationTests(TestCase):
    def test_registration_creates_user_and_sends_one_welcome_email(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse('users:register'),
                {'email': 'Buyer@Example.COM', 'password1': TEST_PASSWORD, 'password2': TEST_PASSWORD},
            )

        self.assertRedirects(response, reverse('users:login'))
        user = User.objects.get(email='buyer@example.com')
        self.assertTrue(user.check_password(TEST_PASSWORD))
        self.assertFalse(user.is_staff)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [user.email])

    def test_password_mismatch_and_duplicate_email_are_form_errors(self):
        User.objects.create_user(email='buyer@example.com')
        for email, password2, error_field in (
            ('new@example.com', 'Something-else_7', 'password2'),
            ('BUYER@example.com', TEST_PASSWORD, 'email'),
        ):
            with self.subTest(error_field=error_field), self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(
                    reverse('users:register'),
                    {'email': email, 'password1': TEST_PASSWORD, 'password2': password2},
                )
                self.assertIn(error_field, response.context['form'].errors)

        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 0)


class LoginAndProfileTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(email='buyer@example.com', password=TEST_PASSWORD)

    def test_login_accepts_email_in_any_case_and_returns_to_product(self):
        target = reverse('catalog:product_create')
        response = self.client.post(
            reverse('users:login'),
            {'username': 'BUYER@EXAMPLE.COM', 'password': TEST_PASSWORD, 'next': target},
        )

        self.assertRedirects(response, target)
        self.assertEqual(response.wsgi_request.user, self.user)

    def test_login_rejects_wrong_password_and_ignores_external_next(self):
        login = reverse('users:login')
        response = self.client.post(login, {'username': self.user.email, 'password': 'wrong-password'})
        self.assertContains(response, 'Неверная электронная почта или пароль.')
        self.assertFalse(response.wsgi_request.user.is_authenticated)

        response = self.client.post(
            login,
            {'username': self.user.email, 'password': TEST_PASSWORD, 'next': 'https://example.com/'},
        )
        self.assertRedirects(response, reverse('catalog:home'))

    def test_logout_requires_post(self):
        self.client.force_login(self.user)
        logout = reverse('users:logout')

        self.assertEqual(self.client.get(logout).status_code, 405)
        self.assertRedirects(self.client.post(logout), reverse('catalog:home'))
        self.assertFalse(self.client.get(reverse('catalog:home')).wsgi_request.user.is_authenticated)

    def test_profile_requires_login_and_edits_only_the_current_account(self):
        profile = reverse('users:profile')
        self.assertRedirects(self.client.get(profile), f"{reverse('users:login')}?next={profile}")

        other_user = User.objects.create_user(email='other@example.com')
        self.client.force_login(self.user)
        image = BytesIO()
        Image.new('RGB', (2, 2), color='blue').save(image, format='PNG')
        avatar = SimpleUploadedFile('avatar.png', image.getvalue(), content_type='image/png')

        with TemporaryDirectory() as media_root, self.settings(MEDIA_ROOT=media_root):
            response = self.client.post(
                profile,
                {
                    'id': other_user.pk,
                    'email': other_user.email,
                    'phone': '+7 900 000-00-00',
                    'country': 'Россия',
                    'avatar': avatar,
                },
            )
            self.assertRedirects(response, profile)
            self.user.refresh_from_db()
            self.assertTrue(self.user.avatar.storage.exists(self.user.avatar.name))
        other_user.refresh_from_db()
        self.assertEqual(self.user.email, 'buyer@example.com')
        self.assertEqual(self.user.phone, '+7 900 000-00-00')
        self.assertEqual(self.user.country, 'Россия')
        self.assertEqual(other_user.phone, '')
