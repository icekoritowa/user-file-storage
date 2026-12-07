from django.contrib import admin
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import include, path

from db.views import statistics
from accounts.forms import LoginForm

urlpatterns = [
    path("admin/", admin.site.urls),
    path("login/", LoginView.as_view(authentication_form=LoginForm),
         name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("", include("accounts.urls")),
    path("", include("django.contrib.auth.urls")),
    path("statistics/", statistics, name="statistics"),
    path("", include("homepage.urls")),
    path("", include("library.urls")),
    path("accesses/", include("permissions.urls")),
]
handler404 = "homepage.views.page_not_found"
handler403 = "homepage.views.permission_denied"
handler500 = "homepage.views.server_error"
