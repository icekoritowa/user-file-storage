from functools import wraps

from django.views.generic import CreateView, UpdateView

from storage_web.mixins import DataMixin

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError, IntegrityError, transaction
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import (
    require_http_methods, require_POST, require_safe,
)

from .forms import FileForm, FolderForm, UserForm
from .models import File, Folder
from accounts.access import PrivateMixin, permitted, visible_files


def operator_only(view):
    @wraps(view)
    @login_required
    def wrapped(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied
        try:
            return view(request, *args, **kwargs)
        except DatabaseError:
            return render(request, "503.html", status=503)
    return wrapped


class FileFormMixin(PrivateMixin, DataMixin):
    model = File
    form_class = FileForm
    template_name = "library/edit.html"
    pk_url_kwarg = "file_id"
    http_method_names = ["get", "post"]

    def get_queryset(self):
        return visible_files(
            self.request.user, File.objects.filter(archived=False),
            "change_file",
        )

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        folders = Folder.objects.all()
        if not permitted(self.request.user, "change_file"):
            folders = folders.filter(owner__account=self.request.user)
        form.fields["folder"].queryset = folders
        return form

    def form_valid(self, form):
        try:
            with transaction.atomic():
                self.object = form.save(commit=False)
                self.object.full_clean()
                self.object.save()
            return redirect("library:file_detail", file_id=self.object.pk)
        except ValidationError as error:
            form.add_error(None, "; ".join(error.messages))
        except IntegrityError:
            form.add_error(None, "Запись уже существует. Проверьте имя.")
        return self.form_invalid(form)


class FileCreateView(FileFormMixin, CreateView):
    title_page = "Добавить файл"


class FileUpdateView(FileFormMixin, UpdateView):
    title_page = "Изменить файл"


@login_required
@require_http_methods(["GET", "POST"])
def create_record(request, kind):
    if kind == "user" and not request.user.is_staff:
        raise PermissionDenied
    form_class, title = {
        "user": (UserForm, "Добавить пользователя"),
        "folder": (FolderForm, "Добавить папку"),
    }[kind]
    form = form_class(request.POST if request.method == "POST" else None)
    if kind == "folder" and not request.user.is_staff:
        form.fields.pop("owner")
        try:
            form.instance.owner = request.user.storage_owner
        except AttributeError:
            raise PermissionDenied
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                form.save()
            return redirect("library:folders")
        except IntegrityError:
            form.add_error(None, "Такая запись уже существует.")
    return render(request, "library/edit.html", {"form": form, "title": title})


@login_required
@require_POST
def archive_file(request, file_id):
    file = get_object_or_404(
        visible_files(request.user, File.objects.all(), "archive_file"),
        pk=file_id, archived=False,
    )
    file.archived = True
    file.save(update_fields=["archived"])
    return redirect("library:files")


@login_required
@require_POST
def restore_file(request, file_id):
    file = get_object_or_404(
        visible_files(request.user, File.objects.all(), "archive_file"),
        pk=file_id, archived=True,
    )
    try:
        with transaction.atomic():
            file.archived = False
            file.full_clean()
            file.save(update_fields=["archived"])
    except ValidationError as error:
        return render(request, "library/trash.html", {
            "files": visible_files(
                request.user, File.objects.filter(archived=True),
                "archive_file",
            ),
            "error": "; ".join(error.messages),
        }, status=400)
    return redirect("library:file_detail", file_id=file.pk)


@login_required
@require_http_methods(["GET", "HEAD"])
def trash(request):
    return render(request, "library/trash.html", {
        "files": visible_files(
            request.user, File.objects.filter(archived=True), "archive_file",
        ).select_related("folder"),
    })


@login_required
@require_safe
def preview(request, file_id):
    file = get_object_or_404(
        visible_files(request.user, File.objects.all(), "view_file"),
        pk=file_id, archived=False,
    )
    if not file.preview:
        raise Http404
    try:
        response = FileResponse(file.preview.open("rb"))
    except FileNotFoundError:
        raise Http404
    response["X-Content-Type-Options"] = "nosniff"
    return response
