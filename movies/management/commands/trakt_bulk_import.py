from io import StringIO

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from movies.services.trakt import TraktClient, TraktAPIError


class Command(BaseCommand):
    help = (
        "Discover Trakt popular movies by page and safely import "
        "them in batches of 10."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--limit",
            type=int,
            default=100,
            help="Number of movies to retrieve (1-100).",
        )
        parser.add_argument(
            "--page",
            type=int,
            default=2,
            help="Trakt results page to retrieve (default: 2).",
        )
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Save imported movies. Without this, runs a dry run.",
        )

    def handle(self, *args, **options):
        limit = options["limit"]
        page = options["page"]

        if not 1 <= limit <= 100:
            raise CommandError("--limit must be between 1 and 100.")

        if page < 1:
            raise CommandError("--page must be at least 1.")

        try:
            client = TraktClient()
            movies = client._get(
                "/movies/popular",
                params={"limit": limit, "page": page},
            )
        except (TraktAPIError, ValueError) as exc:
            raise CommandError(str(exc)) from exc

        if not isinstance(movies, list):
            raise CommandError("Unexpected Trakt popular movies response.")

        trakt_ids = []
        seen = set()

        for movie in movies:
            ids = (movie.get("ids") or {}) if isinstance(movie, dict) else {}
            trakt_id = ids.get("trakt")

            if trakt_id is None:
                continue

            trakt_id = str(trakt_id)

            if trakt_id.isdigit() and trakt_id not in seen:
                trakt_ids.append(trakt_id)
                seen.add(trakt_id)

        if not trakt_ids:
            self.stdout.write(
                self.style.WARNING("No movie IDs returned.")
            )
            return

        batches = [
            trakt_ids[index:index + 10]
            for index in range(0, len(trakt_ids), 10)
        ]

        self.stdout.write(
            self.style.SUCCESS(
                f"Found {len(trakt_ids)} movies on Trakt page {page}."
            )
        )
        self.stdout.write(f"Number of batches: {len(batches)}")
        self.stdout.write(
            "New movies will be created as unpublished records."
        )

        # Preview all batches before making any database changes.
        for number, batch in enumerate(batches, start=1):
            output = StringIO()

            self.stdout.write(
                f"\n--- PREVIEW: Batch {number}/{len(batches)} ---"
            )

            try:
                call_command(
                    "trakt_import_movie_batch",
                    *batch,
                    stdout=output,
                    stderr=output,
                    no_color=True,
                )
            except Exception as exc:
                self.stdout.write(output.getvalue())
                raise CommandError(
                    f"Preflight failed on batch {number}. "
                    "No bulk records have been saved."
                ) from exc

            self.stdout.write(output.getvalue())

        if not options["apply"]:
            self.stdout.write(
                self.style.WARNING(
                    "\nDRY RUN COMPLETE. No database changes were made."
                )
            )
            self.stdout.write(
                "Review the preview before running again with --apply."
            )
            return

        self.stdout.write("\nStarting bulk import...")

        try:
            with transaction.atomic():
                for number, batch in enumerate(batches, start=1):
                    output = StringIO()

                    self.stdout.write(
                        f"\n--- IMPORT: Batch {number}/{len(batches)} ---"
                    )

                    call_command(
                        "trakt_import_movie_batch",
                        *batch,
                        apply=True,
                        stdout=output,
                        stderr=output,
                        no_color=True,
                    )

                    self.stdout.write(output.getvalue())

        except Exception as exc:
            raise CommandError(
                "Bulk import failed. The database transaction "
                "was rolled back."
            ) from exc

        self.stdout.write(
            self.style.SUCCESS(
                f"\nBULK IMPORT COMPLETE: {len(trakt_ids)} movies processed."
            )
        )
        self.stdout.write(
            "Newly created movies remain unpublished for admin review."
        )


