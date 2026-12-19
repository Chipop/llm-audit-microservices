import csv

from django.core.management.base import BaseCommand, CommandError

from audit.models import Answer, HumanLabel


class Command(BaseCommand):
    help = "Importe les étiquettes humaines (colonne human_verdict : pass ou fail)."

    def add_arguments(self, parser):
        parser.add_argument("csv_path")

    def handle(self, *args, csv_path, **options):
        try:
            handle = open(csv_path, encoding="utf-8-sig", newline="")
        except OSError as exc:
            raise CommandError(f"Fichier illisible : {exc}") from exc
        created = updated = skipped = 0
        rejected: list[str] = []
        with handle:
            reader = csv.DictReader(handle)
            if "answer_id" not in (reader.fieldnames or []) or "human_verdict" not in reader.fieldnames:
                raise CommandError("Colonnes answer_id et human_verdict obligatoires.")
            for line, row in enumerate(reader, start=2):
                verdict = (row.get("human_verdict") or "").strip().lower()
                if not verdict:
                    skipped += 1
                    continue
                if verdict not in ("pass", "fail"):
                    rejected.append(f"ligne {line} : verdict '{verdict}' invalide")
                    continue
                try:
                    answer = Answer.objects.get(pk=int(row["answer_id"]))
                except (ValueError, Answer.DoesNotExist):
                    rejected.append(f"ligne {line} : réponse {row.get('answer_id')} introuvable")
                    continue
                _, was_created = HumanLabel.objects.update_or_create(
                    answer=answer, defaults={"verdict": verdict}
                )
                if was_created:
                    created += 1
                else:
                    updated += 1
        self.stdout.write(
            f"{created} créées, {updated} mises à jour, {skipped} sans verdict, "
            f"{len(rejected)} rejetées."
        )
        for message in rejected:
            self.stdout.write(f"  rejetée : {message}")
