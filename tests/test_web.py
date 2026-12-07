import os
from io import StringIO

import pytest

from db.database import ROOT


django = pytest.importorskip("django")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "storage_web.settings")
django.setup()


@pytest.fixture(scope="module")
def orm_database():
    from django.test.utils import setup_databases, teardown_databases
    config = setup_databases(verbosity=0, interactive=False)
    yield
    teardown_databases(config, verbosity=0)


@pytest.fixture
def web(orm_database):
    from django.core.management import call_command
    from django.test import Client, override_settings
    call_command("flush", verbosity=0, interactive=False)
    call_command("import_legacy", source=ROOT / "data/storage.sqlite",
                 stdout=StringIO())
    with override_settings(ALLOWED_HOSTS=["testserver"], DEBUG=False):
        from django.contrib.auth import get_user_model
        client = Client()
        account = get_user_model().objects.create_user(
            username="legacy-operator", is_staff=True,
        )
        client.force_login(account)
        yield client


@pytest.mark.parametrize("url", [
    "/", "/folders/", "/folders/1/", "/files/", "/files/1/",
    "/accesses/", "/accesses/1/2/", "/statistics/",
])
def test_pages_and_methods(web, url):
    response = web.get(url)
    assert response.status_code == 200
    assert b"bootstrap@5.3.3" in response.content
    assert b"/static/homepage/css/style.css" in response.content
    assert web.head(url).status_code == 200
    assert web.post(url).status_code == 405


@pytest.mark.parametrize("url", [
    "/unknown/", "/files/999/", "/folders/999/", "/accesses/1/999/",
    "/files/abc/", "/files/-1/",
])
def test_missing(web, url):
    response = web.get(url)
    assert response.status_code == 404
    assert "404 — страница не найдена" in response.content.decode()


@pytest.mark.parametrize("params", [
    {"size": "-1"}, {"owner": "bad"}, {"date": "2026-02-30"},
    {"sort": "__class__"}, {"folder": "9999999999999999999999"},
])
def test_invalid_filters(web, params):
    assert web.get("/files/", params).status_code == 400


def test_search_sort_pagination(web):
    from library.models import File
    for i in range(25):
        File.objects.create(name=f"test{i:02}.txt", folder_id=1, size=i)
    response = web.get("/files/", {
        "q": "test", "sort": "size", "nonempty": "1", "page": "2",
    })
    body = response.content.decode()
    assert "test14.txt" in body and "test24.txt" not in body
    assert "q=test" in body and "sort=size" in body
    assert "page=3" in body and "nonempty=1" in body
    assert web.get("/files/", {"page": "bad"}).status_code == 200
    assert web.get("/files/", {"page": "999"}).status_code == 200
    body = web.get("/files/", {"owner": "2"}).content.decode()
    assert "Файлов пока нет" in body
    body = web.get("/files/", {"q": "Личное"}).content.decode()
    assert "notes.txt" in body and "practice1.pdf" not in body


def test_statistics_and_quota(web):
    from library.models import File
    from django.test.utils import (
        setup_test_environment, teardown_test_environment,
    )
    setup_test_environment()
    try:
        response = web.get("/statistics/", {"size": "0"})
        sections = {s["title"]: s for s in response.context["sections"]}
        assert sections["Объём файлов"]["rows"][0][:2] == [2, 13108224]
        free = sections["Папки со свободным местом"]["rows"]
        assert len(free) == 2
        assert all(row[2] == 104857600 - 13108224 for row in free)
        File.objects.all().delete()
        response = web.get("/statistics/")
        sections = {s["title"]: s for s in response.context["sections"]}
        assert sections["Объём файлов"]["rows"][0][:2] == [0, 0]
    finally:
        teardown_test_environment()
    for params in [{"size": "-1"}, {"date": "bad"}, {"offset": "bad"}]:
        assert web.get("/statistics/", params).status_code == 400


def test_crud_rules_and_relations(web):
    from django.core.exceptions import PermissionDenied, ValidationError
    from django.db.models.deletion import ProtectedError
    from library.models import File, Folder, User
    from library.services import delete_file, save_file, set_access
    from permissions.models import Access
    owner = User.objects.get(pk=1)
    guest = User.objects.get(pk=2)
    folder = Folder.objects.get(pk=1)
    assert folder.owner == owner
    assert guest.shared_folders.get(pk=1) == folder
    with pytest.raises(PermissionDenied):
        save_file(File(name="new", folder=folder, size=1), guest.pk)
    set_access(folder, guest, "write", owner.pk)
    file = save_file(File(name="new", folder=folder, size=1), guest.pk)
    file.name = "renamed"
    save_file(file, owner.pk)
    assert File.objects.get(pk=file.pk).name == "renamed"
    with pytest.raises(ValidationError):
        save_file(File(name="huge", folder=folder, size=owner.quota), owner.pk)
    with pytest.raises(ProtectedError):
        folder.delete()
    delete_file(file.pk, guest.pk)
    assert not File.objects.filter(pk=file.pk).exists()
    with pytest.raises(PermissionDenied):
        set_access(folder, guest, "none", guest.pk)
    set_access(folder, guest, "none", owner.pk)
    assert not Access.objects.filter(folder=folder, user=guest).exists()


def test_import_preserves_ids_and_refuses_overwrite(web):
    from django.core.management import call_command
    from django.core.management.base import CommandError
    from library.models import File
    source = ROOT / "data/storage.sqlite"
    before = source.read_bytes()
    with pytest.raises(CommandError):
        call_command("import_legacy", source=source)
    call_command("import_legacy", source=source, if_empty=True,
                 stdout=StringIO())
    assert source.read_bytes() == before
    file = File.objects.select_related("folder__owner").get(pk=1)
    assert file.folder_id == 1 and file.folder.owner_id == 1
    assert file.name == "practice1.pdf"


def test_escaping_and_live_updates(web):
    from library.models import File
    File.objects.filter(pk=1).update(name='<img src=x onerror="alert(1)">')
    body = web.get("/files/1/").content.decode()
    assert "&lt;img src=x" in body and "<img src=x" not in body
    assert web.get("/files/", {"q": "' OR 1=1 --"}).status_code == 200


def test_dump_and_load(web, tmp_path):
    from django.core.management import call_command
    from library.models import File
    target = tmp_path / "fixture.json"
    with target.open("w") as stream:
        call_command("dumpdata", "library", "permissions", stdout=stream)
    call_command("flush", interactive=False, verbosity=0)
    call_command("loaddata", str(target), verbosity=0)
    assert File.objects.get(pk=1).folder.owner.name == "ilya"


@pytest.mark.parametrize("case", [
    "negative_size", "negative_quota", "duplicate_file",
    "duplicate_user", "invalid_level", "duplicate_access",
])
def test_database_constraints(web, case):
    from django.db import IntegrityError, transaction
    from library.models import File, User
    from permissions.models import Access
    with pytest.raises(IntegrityError), transaction.atomic():
        if case == "negative_size":
            File.objects.filter(pk=1).update(size=-1)
        elif case == "negative_quota":
            User.objects.filter(pk=1).update(quota=-1)
        elif case == "duplicate_file":
            file = File.objects.get(pk=1)
            File.objects.create(name=file.name, folder=file.folder)
        elif case == "duplicate_user":
            User.objects.create(name=User.objects.get(pk=1).name.upper())
        elif case == "invalid_level":
            Access.objects.update(level="admin")
        elif case == "duplicate_access":
            access = Access.objects.first()
            Access.objects.create(user=access.user, folder=access.folder)


def test_profile_keeps_application_data(web):
    import json
    from django.core.management import call_command
    from library.models import File, Folder, User
    from permissions.models import Access
    models = (User, Folder, File, Access)
    before = [list(model.objects.values()) for model in models]
    output = StringIO()
    call_command("profile_indexes", stdout=output)
    result = json.loads(output.getvalue())
    assert result["rows"] == 50000
    assert all(query["same_results"] for query in result["queries"].values())
    assert [list(model.objects.values()) for model in models] == before


@pytest.fixture
def operator(web):
    from django.contrib.auth import get_user_model
    account = get_user_model().objects.create_user(
        username="operator", password="test-password", is_staff=True,
    )
    web.force_login(account)
    return web


def test_form_crud_archive_restore(operator):
    from datetime import date
    from library.models import File, User
    payload = {"name": "form.txt", "folder": 1, "size": 200,
               "uploaded_at": date.today().isoformat(), "description": "Текст"}
    response = operator.post("/files/new/", payload)
    assert response.status_code == 302
    file = File.objects.get(name="form.txt")
    payload["name"] = "edited.txt"
    assert operator.post(f"/files/{file.pk}/edit/", payload).status_code == 302
    assert operator.get(f"/files/{file.pk}/archive/").status_code == 405
    assert operator.post(f"/files/{file.pk}/archive/").status_code == 302
    file.refresh_from_db()
    assert file.archived
    assert operator.get(f"/files/{file.pk}/").status_code == 404
    assert "edited.txt" not in operator.get("/files/").content.decode()
    assert "edited.txt" in operator.get("/trash/").content.decode()
    User.objects.filter(pk=1).update(quota=13108224)
    assert operator.post(f"/files/{file.pk}/restore/").status_code == 400
    file.refresh_from_db()
    assert file.archived
    User.objects.filter(pk=1).update(quota=104857600)
    assert operator.post(f"/files/{file.pk}/restore/").status_code == 302
    file.refresh_from_db()
    assert not file.archived


@pytest.mark.parametrize("changes", [
    {"size": -1}, {"size": 104857600}, {"uploaded_at": "2999-01-01"},
    {"uploaded_at": "bad"}, {"folder": 9999}, {"name": "a/b"},
    {"name": "practice1.pdf"},
])
def test_invalid_form_not_saved(operator, changes):
    from library.models import File
    payload = {"name": "invalid.txt", "folder": 1, "size": 1,
               "uploaded_at": "2026-01-01"}
    payload.update(changes)
    before = list(File.objects.values())
    response = operator.post("/files/new/", payload)
    assert response.status_code == 200
    assert "errorlist" in response.content.decode()
    assert list(File.objects.values()) == before


def test_edit_does_not_count_itself(operator):
    from library.models import User
    User.objects.filter(pk=1).update(quota=13108224)
    payload = {"name": "practice1.pdf", "folder": 1, "size": 13107200,
               "uploaded_at": "2026-01-01"}
    assert operator.post("/files/1/edit/", payload).status_code == 302


def test_operator_and_csrf_protection(web):
    from django.contrib.auth import get_user_model
    from django.test import Client
    web.logout()
    assert web.get("/files/new/").status_code == 302
    account = get_user_model().objects.create_user(username="reader")
    web.force_login(account)
    assert web.post("/files/new/", {}).status_code == 200
    account.is_staff = True
    account.save()
    client = Client(enforce_csrf_checks=True)
    client.force_login(account)
    assert client.post("/files/1/archive/").status_code == 403
    client.get("/files/1/")
    token = client.cookies["csrftoken"].value
    assert client.post("/files/1/archive/", {
        "csrfmiddlewaretoken": token,
    }).status_code == 302


def test_form_missing_objects(operator):
    assert operator.get("/files/99999/edit/").status_code == 404
    assert operator.post("/files/99999/archive/").status_code == 404
    assert operator.post("/files/99999/restore/").status_code == 404


def test_image_upload(operator, tmp_path):
    from io import BytesIO
    from PIL import Image
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.test import override_settings
    from library.models import File
    image = BytesIO()
    Image.new("RGB", (8, 8), "blue").save(image, format="PNG")
    payload = {"name": "image.txt", "folder": 1, "size": 1,
               "uploaded_at": "2026-01-01"}
    with override_settings(MEDIA_ROOT=tmp_path):
        payload["preview"] = SimpleUploadedFile(
            "preview.png", image.getvalue(),
        )
        assert operator.post("/files/new/", payload).status_code == 302
        file = File.objects.get(name="image.txt")
        response = operator.get(f"/files/{file.pk}/preview/")
        assert response.status_code == 200
        assert response["Content-Type"] == "image/png"
        response.close()
        assert file.preview.storage.exists(file.preview.name)
        payload["name"] = "bad-image.txt"
        payload["preview"] = SimpleUploadedFile("x.png", b"not an image")
        assert operator.post("/files/new/", payload).status_code == 200
        assert not File.objects.filter(name="bad-image.txt").exists()


def test_user_folder_forms(operator):
    from library.models import Folder, User
    assert operator.post("/users/new/", {
        "name": "forms-owner", "quota": 1000, "email": "",
    }).status_code == 302
    owner = User.objects.get(name="forms-owner")
    assert operator.post("/folders/new/", {
        "name": "forms-folder", "owner": owner.pk,
    }).status_code == 302
    assert Folder.objects.filter(owner=owner, name="forms-folder").exists()


def test_cbv_shared_title_and_context(web, monkeypatch):
    from library.views import FileListView
    monkeypatch.setattr(FileListView, "title_page", "Мои файлы")
    response = web.get("/files/")
    assert "<title>Мои файлы" in response.content.decode()
    assert "Активных файлов:" in response.content.decode()


def test_cbv_empty_list_policy(web, monkeypatch):
    from library.views import FileListView
    assert web.get("/files/?q=missing-file-xyz").status_code == 200
    monkeypatch.setattr(FileListView, "allow_empty", False)
    assert web.get("/files/?q=missing-file-xyz").status_code == 404


@pytest.fixture
def members(web):
    from django.contrib.auth import get_user_model
    from library.models import User, Folder, File
    accounts = []
    for name in ("alice", "bob"):
        account = get_user_model().objects.create_user(
            username=name, email=f"{name}@example.com",
            password="Original-very-secret-81",
        )
        owner = User.objects.create(name=name, account=account)
        folder = Folder.objects.create(name=name + "-folder", owner=owner)
        file = File.objects.create(name=name + ".txt", folder=folder, size=1)
        accounts.append((account, folder, file))
    return accounts


def test_registration_and_profile(web):
    from django.contrib.auth import get_user_model
    from library.models import User
    web.logout()
    payload = {"username": "new-user", "email": "new@example.com",
               "password1": "Independent-Password-83",
               "password2": "Independent-Password-83"}
    response = web.post("/register/", payload)
    assert response.status_code == 302
    assert response.url == "/registered/"
    account = get_user_model().objects.get(username="new-user")
    assert account.check_password(payload["password1"])
    owner = User.objects.get(account=account)
    assert owner.folders.count() == 1
    assert not account.is_staff
    assert web.post("/register/", payload).status_code == 200
    response = web.post("/login/", {
        "username": "new-user", "password": payload["password1"],
    })
    assert response.status_code == 302
    assert web.post("/profile/edit/", {
        "first_name": "Илья", "last_name": "Огарков",
        "email": "changed@example.com", "is_staff": "true", "quota": 999,
    }).status_code == 302
    account.refresh_from_db()
    owner.refresh_from_db()
    assert not account.is_staff
    assert account.first_name == "Илья"
    assert owner.email == "changed@example.com"
    assert owner.quota == 104857600
    assert web.get("/logout/").status_code == 405
    assert web.post("/logout/").status_code == 302
    assert web.get("/profile/").status_code == 302


@pytest.mark.parametrize("url", [
    "/files/", "/files/1/", "/files/1/preview/", "/files/1/edit/",
    "/folders/", "/folders/1/", "/trash/", "/profile/", "/profile/edit/",
])
def test_private_pages_require_login(web, url):
    web.logout()
    response = web.get(url)
    assert response.status_code == 302
    assert response.url.startswith("/login/?next=")


def test_owner_isolation_and_forged_folder(web, members):
    from library.models import File, Folder
    alice, folder, own = members[0]
    bob, other_folder, other = members[1]
    web.force_login(alice)
    response = web.get("/files/", {"owner": other_folder.owner_id})
    assert other.name not in response.content.decode()
    for suffix in ("", "edit/", "preview/"):
        assert web.get(f"/files/{other.pk}/{suffix}").status_code == 404
    for action in ("archive", "restore"):
        assert web.post(f"/files/{other.pk}/{action}/").status_code == 404
    assert web.get(f"/folders/{other_folder.pk}/").status_code == 404
    assert web.get("/statistics/").status_code == 403
    payload = {"name": "attempt.txt", "folder": other_folder.pk,
               "size": 1, "uploaded_at": "2026-01-01"}
    assert web.post("/files/new/", payload).status_code == 200
    assert not File.objects.filter(name="attempt.txt").exists()
    payload["folder"] = folder.pk
    payload["owner"] = other_folder.owner_id
    assert web.post("/files/new/", payload).status_code == 302
    assert File.objects.get(name="attempt.txt").folder.owner.account == alice
    assert web.post("/folders/new/", {
        "name": "personal", "owner": other_folder.owner_id,
    }).status_code == 302
    assert Folder.objects.get(name="personal").owner.account == alice
    assert web.post(f"/files/{own.pk}/archive/").status_code == 302
    assert web.post(f"/files/{own.pk}/restore/").status_code == 302
    assert web.get(f"/profile/{bob.pk}/edit/").status_code == 404


def test_manager_group_and_revocation(web, members):
    from django.contrib.auth.models import Group
    from django.core.management import call_command
    alice, folder, own = members[0]
    other = members[1][2]
    call_command("setup_roles", stdout=StringIO())
    group = Group.objects.get(name="Менеджеры файлов")
    alice.groups.add(group)
    web.force_login(alice)
    assert web.get(f"/files/{other.pk}/").status_code == 200
    assert web.get(f"/files/{other.pk}/edit/").status_code == 200
    assert web.post(f"/files/{other.pk}/archive/").status_code == 302
    assert web.post(f"/files/{other.pk}/restore/").status_code == 302
    alice.groups.remove(group)
    assert web.get(f"/files/{other.pk}/").status_code == 404
    assert web.post(f"/files/{other.pk}/archive/").status_code == 404


def test_password_change_and_reset(web, members, tmp_path):
    import re
    from django.test import override_settings
    account = members[0][0]
    web.force_login(account)
    assert web.post("/password_change/", {
        "old_password": "Original-very-secret-81",
        "new_password1": "Changed-secret-value-32",
        "new_password2": "Changed-secret-value-32",
    }).status_code == 302
    assert web.get("/profile/").status_code == 200
    web.logout()
    with override_settings(EMAIL_FILE_PATH=tmp_path):
        assert web.post("/password_reset/", {
            "email": account.email,
        }).status_code == 302
    message = next(tmp_path.iterdir()).read_text()
    path = re.search(r'http://testserver(/reset/[^\s]+)', message).group(1)
    response = web.get(path)
    assert response.status_code == 302
    confirm = response.url
    assert web.post(confirm, {
        "new_password1": "Recovered-secret-value-94",
        "new_password2": "Recovered-secret-value-94",
    }).status_code == 302
    account.refresh_from_db()
    assert account.check_password("Recovered-secret-value-94")
    assert "Ссылка недействительна" in web.get(path).content.decode()
    assert web.post("/login/", {
        "username": account.username, "password": "Recovered-secret-value-94",
    }).status_code == 302
