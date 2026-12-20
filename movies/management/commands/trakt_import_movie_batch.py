
import re
from io import StringIO

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction


class Command(BaseCommand):
    help = (
        "Preview or safely import a curated batch of movies "
        "using the existing Trakt movie importer."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "trakt_ids",
            nargs="+",
            help="One or more Trakt movie IDs.",
        )
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Save the complete batch after successful preflight.",
        )

    def handle(self, *args, **options):
        trakt_ids = [str(value).strip() for value in options["trakt_ids"]]

        if len(trakt_ids) > 10:
            raise CommandError(
                "Maximum 10 curated movies per batch. Split larger lists."
            )

        if any(not value.isdigit() for value in trakt_ids):
            raise CommandError("Every Trakt ID must be numeric.")

        if len(set(trakt_ids)) != len(trakt_ids):
            raise CommandError("Duplicate Trakt IDs found in this batch.")

        self.stdout.write(
            self.style.SUCCESS(
                f"\nPreparing batch of {len(trakt_ids)} movie(s)."
            )
        )

        previews = []
        seen_tmdb = {}
        seen_imdb = {}

        # Phase 1: Preflight every movie without saving anything.
        for trakt_id in trakt_ids:
            output = StringIO()

            self.stdout.write(
                f"\nChecking Trakt movie ID: {trakt_id}"
            )

            try:
                call_command(
                    "trakt_import_movie",
                    trakt_id,
                    create=True,
                    stdout=output,
                    stderr=output,
                    no_color=True,
                )
            except Exception as exc:
                if output.getvalue():
                    self.stdout.write(output.getvalue())

                raise CommandError(
                    f"Preflight failed for Trakt ID {trakt_id}. "
                    "No batch records have been saved."
                ) from exc

            result = output.getvalue()
            self.stdout.write(result)

            tmdb_match = re.search(
                r"^TMDB ID:\s*(\S+)",
                result,
                re.MULTILINE,
            )
            imdb_match = re.search(
                r"^IMDb ID:\s*(\S+)",
                result,
                re.MULTILINE,
            )

            tmdb_id = tmdb_match.group(1) if tmdb_match else None
            imdb_id = imdb_match.group(1) if imdb_match else None

            if tmdb_id and tmdb_id.lower() != "none":
                if tmdb_id in seen_tmdb:
                    raise CommandError(
                        f"TMDB ID {tmdb_id} appears more than once "
                        f"(Trakt IDs {seen_tmdb[tmdb_id]} and {trakt_id}). "
                        "Review the selections."
                    )
                seen_tmdb[tmdb_id] = trakt_id

            if imdb_id and imdb_id.lower() != "none":
                if imdb_id in seen_imdb:
                    raise CommandError(
                        f"IMDb ID {imdb_id} appears more than once "
                        f"in this batch. Review the selections."
                    )
                seen_imdb[imdb_id] = trakt_id

            previews.append(result)

        self.stdout.write(
            self.style.SUCCESS(
                f"\nPreflight successful: {len(trakt_ids)} movie(s) checked."
            )
        )

        if not options["apply"]:
            self.stdout.write(
                self.style.WARNING(
                    "\nDRY RUN ONLY. Nothing has been saved. "
                    "Run the same command with --apply after reviewing."
                )
            )
            return

        # Phase 2: Apply all records inside one database transaction.
        applied_outputs = []
        current_output = StringIO()

        try:
            with transaction.atomic():
                for trakt_id in trakt_ids:
                    current_output = StringIO()

                    call_command(
                        "trakt_import_movie",
                        trakt_id,
                        create=True,
                        apply=True,
                        stdout=current_output,
                        stderr=current_output,
                        no_color=True,
                    )

                    applied_outputs.append(current_output.getvalue())

        except Exception as exc:
            if current_output.getvalue():
                self.stdout.write(current_output.getvalue())

            raise CommandError(
                "Batch failed during saving. The database transaction "
                "has been rolled back; no partial batch was committed."
            ) from exc

        for result in applied_outputs:
            self.stdout.write(result)

        self.stdout.write(
            self.style.SUCCESS(
                f"\nBATCH IMPORT COMPLETE: {len(trakt_ids)} movie(s)."
            )
        )
        self.stdout.write(
            "Newly created movies remain unpublished for admin review."
        )
