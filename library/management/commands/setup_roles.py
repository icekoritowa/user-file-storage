from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    def handle(self, *args, **options):
        group, _ = Group.objects.get_or_create(name="Менеджеры файлов")
        group.permissions.set(Permission.objects.filter(
            content_type__app_label="library",
            codename__in=["view_file", "change_file", "archive_file"],
        ))
        self.stdout.write("Группа Менеджеры файлов настроена.")
