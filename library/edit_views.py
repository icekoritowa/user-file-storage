from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError, IntegrityError, transaction
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import (
    require_http_methods, require_POST, require_safe,
)

from .forms import FileForm, FolderForm, UserForm
from .models import File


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


@operator_only
@require_http_methods(["GET", "POST"])
def file_edit(request, file_id=None):
    instance = (get_object_or_404(File, pk=file_id, archived=False)
                if file_id is not None else None)
    form = FileForm(request.POST if request.method == "POST" else None,
                    request.FILES if request.method == "POST" else None,
                    instance=instance)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                file = form.save(commit=False)
                file.full_clean()
                file.save()
            return redirect("library:file_detail", file_id=file.pk)
        except ValidationError as error:
            form.add_error(None, "; ".join(error.messages))
        except IntegrityError:
            form.add_error(None, "Запись уже существует. Проверьте имя.")
    return render(request, "library/edit.html", {
        "form": form,
        "title": "Изменить файл" if instance else "Добавить файл",
    })


@operator_only
@require_http_methods(["GET", "POST"])
def create_record(request, kind):
    form_class, title = {
        "user": (UserForm, "Добавить пользователя"),
        "folder": (FolderForm, "Добавить папку"),
    }[kind]
    form = form_class(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                form.save()
            return redirect("library:folders")
        except IntegrityError:
            form.add_error(None, "Такая запись уже существует.")
    return render(request, "library/edit.html", {"form": form, "title": title})


@operator_only
@require_POST
def archive_file(request, file_id):
    file = get_object_or_404(File, pk=file_id, archived=False)
    file.archived = True
    file.save(update_fields=["archived"])
    return redirect("library:files")


@operator_only
@require_POST
def restore_file(request, file_id):
    file = get_object_or_404(File, pk=file_id, archived=True)
    try:
        with transaction.atomic():
            file.archived = False
            file.full_clean()
            file.save(update_fields=["archived"])
    except ValidationError as error:
        return render(request, "library/trash.html", {
            "files": File.objects.filter(archived=True),
            "error": "; ".join(error.messages),
        }, status=400)
    return redirect("library:file_detail", file_id=file.pk)


@operator_only
@require_http_methods(["GET", "HEAD"])
def trash(request):
    return render(request, "library/trash.html", {
        "files": File.objects.filter(archived=True).select_related("folder"),
    })


@require_safe
def preview(request, file_id):
    file = get_object_or_404(File, pk=file_id, archived=False)
    if not file.preview:
        raise Http404
    try:
        response = FileResponse(file.preview.open("rb"))
    except FileNotFoundError:
        raise Http404
    response["X-Content-Type-Options"] = "nosniff"
    return response
