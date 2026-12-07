from django.urls import path

from . import views, edit_views

app_name = "library"
urlpatterns = [
    path("files/<int:file_id>/preview/", edit_views.preview, name="preview"),
    path("files/new/", edit_views.FileCreateView.as_view(),
         name="file_create"),
    path("files/<int:file_id>/edit/", edit_views.FileUpdateView.as_view(),
         name="file_edit"),
    path("files/<int:file_id>/archive/", edit_views.archive_file,
         name="file_archive"),
    path("files/<int:file_id>/restore/", edit_views.restore_file,
         name="file_restore"),
    path("trash/", edit_views.trash, name="trash"),
    path("users/new/", edit_views.create_record, {"kind": "user"},
         name="user_create"),
    path("folders/new/", edit_views.create_record, {"kind": "folder"},
         name="folder_create"),
    path("folders/", views.folders, name="folders"),
    path("folders/<int:folder_id>/", views.folder_detail,
         name="folder_detail"),
    path("files/", views.FileListView.as_view(), name="files"),
    path("files/<int:file_id>/", views.FileDetailView.as_view(),
         name="file_detail"),
]
