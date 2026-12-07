from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction

from library.models import User


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("owner_id", type=int)

    def handle(self, *args, **options):
        try:
            with transaction.atomic():
                account = get_user_model().objects.get(
                    username=options["username"],
                )
                owner = User.objects.get(pk=options["owner_id"])
                if owner.account_id not in (None, account.pk):
                    raise CommandError("Владелец уже связан с другой записью.")
                owner.account = account
                owner.save(update_fields=["account"])
        except (get_user_model().DoesNotExist, User.DoesNotExist):
            raise CommandError("Учётная запись или владелец не найдены.")
        except IntegrityError:
            raise CommandError("Учётная запись уже связана с владельцем.")
        self.stdout.write("Учётная запись связана с владельцем каталога.")
