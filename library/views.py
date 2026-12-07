from django.db.models import Q, Sum
from django.contrib.auth.decorators import login_required
from accounts.access import PrivateMixin, visible_files, visible_folders
from django.views.generic import DetailView, ListView

from storage_web.mixins import DataMixin
from django.shortcuts import get_object_or_404, render

from homepage.data import database_view
from .models import File, Folder
from .forms import FileFilterForm

SORTS = {
    "name": ("name", "pk"),
    "size": ("-size", "pk"),
    "date": ("-uploaded_at", "pk"),
    "owner": ("folder__owner__name", "name", "pk"),
}


@login_required
@database_view
def folders(request):
    return render(request, "library/folder_list.html", {
        "folders": visible_folders(
            request.user, Folder.objects.all(),
        ).select_related(
            "owner").order_by("name"),
    })


@login_required
@database_view
def folder_detail(request, folder_id):
    folder = get_object_or_404(
        visible_folders(request.user, Folder.objects.all()).select_related(
            "owner"), pk=folder_id,
    )
    used = File.objects.filter(
        folder__owner=folder.owner, archived=False,
    ).aggregate(
        total=Sum("size", default=0),
    )["total"]
    return render(request, "library/folder_detail.html", {
        "folder": folder, "used": used, "free": folder.owner.quota - used,
        "files": folder.files.filter(archived=False).order_by("name", "pk"),
    })


class FileListView(PrivateMixin, DataMixin, ListView):
    model = File
    template_name = "library/file_list.html"
    context_object_name = "files"
    title_page = "Файлы"
    ordering = ("name", "pk")
    allow_empty = True
    http_method_names = ["get", "head"]

    def get_queryset(self):
        records = visible_files(
            self.request.user, File.objects.filter(archived=False),
        ).select_related(
            "folder__owner",
        )
        params = self.request.GET
        form = FileFilterForm(params)
        self.filter_form = form
        if not form.is_valid():
            return records.none()
        data = form.cleaned_data
        sort = data.get("sort") or "name"
        for key, field in (("folder", "folder_id"),
                           ("owner", "folder__owner_id"),
                           ("size", "size__lte"),
                           ("date", "uploaded_at__lte")):
            if data.get(key) is not None:
                records = records.filter(**{field: data[key]})
        if data.get("q"):
            records = records.filter(
                Q(name__icontains=data["q"])
                | Q(folder__name__icontains=data["q"])
                | Q(folder__owner__name__icontains=data["q"]),
            )
        if data.get("nonempty"):
            records = records.exclude(size=0)
        ordering = SORTS[sort] if data.get("sort") else self.ordering
        return records.order_by(*ordering)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        query = self.request.GET.copy()
        query.pop("page", None)
        context.update(
            form=self.filter_form, query=query.urlencode(),
            filters=self.request.GET,
            active_count=visible_files(
                self.request.user, File.objects.filter(archived=False),
            ).count(),
        )
        if not self.filter_form.is_valid():
            context["error"] = "Проверьте фильтры и сортировку."
        return context

    def render_to_response(self, context, **response_kwargs):
        if not self.filter_form.is_valid():
            response_kwargs["status"] = 400
        return super().render_to_response(context, **response_kwargs)


class FileDetailView(PrivateMixin, DataMixin, DetailView):
    model = File
    template_name = "library/file_detail.html"
    context_object_name = "file"
    pk_url_kwarg = "file_id"
    title_page = "Карточка файла"
    http_method_names = ["get", "head"]

    def get_context_data(self, **kwargs):
        from accounts.access import permitted
        context = super().get_context_data(**kwargs)
        owned = self.object.folder.owner.account_id == self.request.user.pk
        context.update(
            can_edit=owned or permitted(self.request.user, "change_file"),
            can_archive=owned or permitted(self.request.user, "archive_file"),
        )
        return context

    def get_queryset(self):
        return visible_files(
            self.request.user, File.objects.filter(archived=False),
        ).select_related(
            "folder__owner",
        )
