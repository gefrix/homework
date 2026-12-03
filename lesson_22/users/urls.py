from django.contrib.auth.views import LogoutView
from django.urls import path
from users.views import EmailLoginView, ProfileUpdateView, RegistrationView

app_name = 'users'

urlpatterns = [
    path('register/', RegistrationView.as_view(), name='register'),
    path('login/', EmailLoginView.as_view(), name='login'),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('profile/', ProfileUpdateView.as_view(), name='profile'),
]
