from django.urls import path

from accounts.views import CurrentUserView, LoginView, LogoutView, csrf_bootstrap, csrf_protected


urlpatterns = [
    path("csrf/", csrf_bootstrap, name="auth-csrf"),
    path("login/", csrf_protected(LoginView.as_view()), name="auth-login"),
    path("me/", CurrentUserView.as_view(), name="auth-current-user"),
    path("logout/", csrf_protected(LogoutView.as_view()), name="auth-logout"),
]
