from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("login/", views.LoginConBloqueoView.as_view(), name="login"),
    # LogoutView de Django solo acepta POST (evita cierres de sesión por CSRF).
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
]
