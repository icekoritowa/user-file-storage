from django.contrib.auth.views import LoginView, LogoutView
from django.urls import include, path

from db.views import statistics

urlpatterns = [
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("statistics/", statistics, name="statistics"),
    path("", include("homepage.urls")),
    path("", include("library.urls")),
    path("accesses/", include("permissions.urls")),
]
handler404 = "homepage.views.page_not_found"
