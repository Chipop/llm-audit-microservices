import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Crée ou met à jour le compte unique (ADMIN_USERNAME, ADMIN_PASSWORD)."

    def handle(self, *args, **options):
        username = os.environ.get("ADMIN_USERNAME", "")
        password = os.environ.get("ADMIN_PASSWORD", "")
        if not username or not password:
            raise CommandError("ADMIN_USERNAME et ADMIN_PASSWORD sont obligatoires.")
        User = get_user_model()
        user, created = User.objects.get_or_create(username=username)
        user.is_staff = True
        user.is_superuser = True
        user.is_active = True
        user.set_password(password)
        user.save()
        self.stdout.write(f"Compte {username} {'créé' if created else 'mis à jour'}.")
