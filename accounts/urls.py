from django.urls import path
from django.views.generic import TemplateView

from .views import ProfileEditView, ProfileView, RegisterView

app_name = "accounts"
urlpatterns = [
    path("register/", RegisterView.as_view(), name="register"),
    path("registered/", TemplateView.as_view(
        template_name="accounts/registered.html"), name="registered"),
    path("profile/", ProfileView.as_view(), name="profile"),
    path("profile/edit/", ProfileEditView.as_view(), name="profile_edit"),
]
