from django.urls import path

from .views import (
    LoginAPIView,
    LogoutAPIView,
    MeAPIView,
    PasswordChangeAPIView,
    ProfilePictureAPIView,
    RefreshAPIView,
    RegisterAPIView,
    UserSearchAPIView,
)

app_name = "users"

urlpatterns = [
    path("register/", RegisterAPIView.as_view(), name="register"),
    path("login/", LoginAPIView.as_view(), name="login"),
    path("token/refresh/", RefreshAPIView.as_view(), name="refresh"),
    path("logout/", LogoutAPIView.as_view(), name="logout"),
    path("me/", MeAPIView.as_view(), name="me"),
    path(
        "profile/picture/",
        ProfilePictureAPIView.as_view(),
        name="profile-picture",
    ),
    path("search/", UserSearchAPIView.as_view(), name="search"),
    path(
        "password/change/",
        PasswordChangeAPIView.as_view(),
        name="password-change",
    ),
]