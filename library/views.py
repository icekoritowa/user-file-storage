from django.core.paginator import Paginator
from django.db.models import Q, Sum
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


@database_view
def folders(request):
    return render(request, "library/folder_list.html", {
        "folders": Folder.objects.select_related("owner").order_by("name"),
    })


@database_view
def folder_detail(request, folder_id):
    folder = get_object_or_404(
        Folder.objects.select_related("owner"), pk=folder_id,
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


@database_view
def files(request):
    records = File.objects.filter(archived=False).select_related(
        "folder__owner",
    )
    params = request.GET
    form = FileFilterForm(params)
    if not form.is_valid():
        return render(request, "library/file_list.html", {
            "form": form, "error": "Проверьте фильтры и сортировку.",
        }, status=400)
    data = form.cleaned_data
    sort = data.get("sort") or "name"
    for key, field in (("folder", "folder_id"),
                       ("owner", "folder__owner_id"), ("size", "size__lte"),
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
    page = Paginator(records.order_by(*SORTS[sort]), 10).get_page(
        params.get("page"),
    )
    query = params.copy()
    query.pop("page", None)
    return render(request, "library/file_list.html", {
        "files": page.object_list, "page_obj": page,
        "query": query.urlencode(), "filters": params, "form": form,
    })


@database_view
def file_detail(request, file_id):
    return render(request, "library/file_detail.html", {
        "file": get_object_or_404(
            File.objects.filter(archived=False).select_related(
                "folder__owner",
            ), pk=file_id,
        ),
    })
