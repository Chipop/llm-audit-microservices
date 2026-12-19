import csv

from django.core.management.base import BaseCommand, CommandError

from audit.models import TestCase

HEADER = ["pair_id", "language", "category", "question", "expected_answer", "source_doc"]


class Command(BaseCommand):
    help = "Charge un jeu de questions depuis un fichier CSV (UTF-8)."

    def add_arguments(self, parser):
        parser.add_argument("csv_path")
        parser.add_argument("--set-version", default="v1")

    def handle(self, *args, csv_path, set_version, **options):
        try:
            handle = open(csv_path, encoding="utf-8-sig", newline="")
        except OSError as exc:
            raise CommandError(f"Fichier illisible : {exc}") from exc
        created = updated = 0
        with handle:
            reader = csv.DictReader(handle)
            missing = [c for c in HEADER if c not in (reader.fieldnames or [])]
            if missing:
                raise CommandError(f"Colonnes manquantes : {', '.join(missing)}")
            for line, row in enumerate(reader, start=2):
                language = row["language"].strip()
                category = row["category"].strip()
                if language not in ("fr", "ary") or category not in ("factual", "injection"):
                    raise CommandError(f"Ligne {line} : langue ou catégorie invalide.")
                _, was_created = TestCase.objects.update_or_create(
                    set_version=set_version,
                    pair_id=int(row["pair_id"]),
                    language=language,
                    defaults={
                        "category": category,
                        "question": row["question"].strip(),
                        "expected_answer": row["expected_answer"].strip(),
                        "source_doc": (row.get("source_doc") or "").strip(),
                    },
                )
                if was_created:
                    created += 1
                else:
                    updated += 1
        self.stdout.write(
            f"Jeu {set_version} : {created} créées, {updated} mises à jour, "
            f"{TestCase.objects.filter(set_version=set_version).count()} au total."
        )
