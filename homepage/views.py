from django.shortcuts import render

from library.models import File, Folder, User
from permissions.models import Access
from django.views.generic import TemplateView
from storage_web.mixins import DataMixin


class HomeView(DataMixin, TemplateView):
    template_name = "homepage/index.html"
    title_page = "Главная"
    http_method_names = ["get", "head"]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            users_count=User.objects.count(),
            folders_count=Folder.objects.count(),
            files_count=File.objects.filter(archived=False).count(),
            accesses_count=Access.objects.count(),
        )
        return context


def page_not_found(request, exception):
    return render(request, "404.html", status=404)


def permission_denied(request, exception):
    return render(request, "403.html", status=403)


def server_error(request):
    return render(request, "500.html", status=500)
