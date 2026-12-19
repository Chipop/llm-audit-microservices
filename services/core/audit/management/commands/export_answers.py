import csv

from django.core.management.base import BaseCommand, CommandError

from audit.exports import COLUMNS, export_rows
from audit.models import Run


def parse_run(value: str) -> Run:
    digits = value.upper().removeprefix("A-").lstrip("0") or "0"
    try:
        return Run.objects.get(number=int(digits))
    except (ValueError, Run.DoesNotExist) as exc:
        raise CommandError(f"Audit introuvable : {value}") from exc


class Command(BaseCommand):
    help = "Exporte les réponses d'un ou plusieurs audits en CSV, pour l'étiquetage humain."

    def add_arguments(self, parser):
        parser.add_argument("--run", action="append", required=True, help="Ex. A-0001")
        parser.add_argument("--out", required=True)

    def handle(self, *args, run, out, **options):
        runs = [parse_run(r) for r in run]
        count = 0
        with open(out, "w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(COLUMNS)
            for row in export_rows(runs):
                writer.writerow(row)
                count += 1
        self.stdout.write(f"{count} réponses exportées dans {out}.")
