import os

from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Migrations, compte administrateur et jeu de questions, dans cet ordre. Idempotent."

    def add_arguments(self, parser):
        parser.add_argument("--testset", default=os.environ.get("TESTSET_PATH", "/app/testsets/questions_v1.csv"))
        parser.add_argument("--set-version", default="v1")

    def handle(self, *args, testset, set_version, **options):
        call_command("migrate", interactive=False, verbosity=1)
        call_command("ensure_admin")
        call_command("load_testset", testset, set_version=set_version)
