from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from movies.models import CatalogueCandidate
from movies.services.trakt import TraktClient, TraktAPIError

from movies.management.commands.catalogue_check_duplicates import (
    find_existing_matches,
    find_staged_matches,
)


class Command(BaseCommand):
    help = (
        "Import one explicitly approved catalogue candidate. "
        "Defaults to a dry run; use --apply to save."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "candidate_id",
            type=int,
            help="The exact CatalogueCandidate database ID.",
        )
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Apply the import and mark the candidate as imported.",
        )

    def handle(self, *args, **options):
        candidate_id = options["candidate_id"]
        apply_changes = options["apply"]

        candidate = CatalogueCandidate.objects.filter(
            pk=candidate_id
        ).first()

        if candidate is None:
            raise CommandError(
                f"Catalogue candidate #{candidate_id} does not exist."
            )

        if candidate.import_status != CatalogueCandidate.ImportStatus.APPROVED:
            raise CommandError(
                f"Candidate #{candidate_id} is "
                f"'{candidate.import_status}', not approved."
            )

        if not candidate.trakt_id or not str(candidate.trakt_id).isdigit():
            raise CommandError(
                "Candidate must have a valid numeric Trakt ID."
            )

        if candidate.content_type not in ("movie", "series"):
            raise CommandError("Unsupported candidate content type.")

        self.stdout.write(
            self.style.SUCCESS(
                f"\nChecking candidate #{candidate.pk}: {candidate.title}"
            )
        )
        self.stdout.write(f"Content type: {candidate.content_type}")
        self.stdout.write(f"Trakt ID: {candidate.trakt_id}")

        # Re-fetch metadata and verify the stored identifiers.
        try:
            client = TraktClient()

            if candidate.content_type == "movie":
                record = client.get_movie(candidate.trakt_id)
            else:
                record = client.get_show(candidate.trakt_id)

        except (TraktAPIError, ValueError) as exc:
            raise CommandError(str(exc)) from exc

        ids = record.get("ids") or {}
        actual_trakt = str(ids.get("trakt") or candidate.trakt_id)
        actual_tmdb = ids.get("tmdb")
        actual_imdb = ids.get("imdb")

        checks = (
            ("Trakt", candidate.trakt_id, actual_trakt),
            ("TMDB", candidate.tmdb_id, actual_tmdb),
            ("IMDb", candidate.imdb_id, actual_imdb),
        )

        for label, stored, actual in checks:
            if stored is not None and str(stored) != str(actual or ""):
                raise CommandError(
                    f"{label} identifier mismatch. "
                    f"Candidate has {stored}; Trakt returned {actual}."
                )

        # Recheck existing AVYLEN titles.
        existing = find_existing_matches(candidate)

        if existing:
            details = []
            from movies.models import Title

            for title_id, reasons in existing.items():
                title = Title.objects.get(pk=title_id)
                details.append(
                    f"{title.title} (ID {title_id}: "
                    f"{', '.join(sorted(reasons))})"
                )

            raise CommandError(
                "Import blocked: existing catalogue match found: "
                + "; ".join(details)
            )

        # Recheck other staged candidates.
        staged = find_staged_matches(candidate)

        if staged:
            details = [
                f"Candidate #{other.pk} ({other.title}; "
                f"{', '.join(fields)})"
                for other, fields in staged
            ]

            raise CommandError(
                "Import blocked: another staged candidate may match: "
                + "; ".join(details)
            )

        self.stdout.write(
            self.style.SUCCESS(
                "Identifier verification passed."
            )
        )
        self.stdout.write(
            self.style.SUCCESS(
                "Existing and staged duplicate checks passed."
            )
        )

        command_name = (
            "trakt_import_movie"
            if candidate.content_type == "movie"
            else "trakt_import_show"
        )

        importer_options = {
            "create": True,
            "apply": apply_changes,
        }

        if not apply_changes:
            self.stdout.write(
                self.style.WARNING(
                    "\nDRY RUN: No database changes will be made."
                )
            )
            call_command(
                command_name,
                str(candidate.trakt_id),
                **importer_options,
            )
            self.stdout.write(
                self.style.WARNING(
                    "\nCandidate remains approved. Nothing was imported."
                )
            )
            return

        # Lock and recheck the candidate before applying the import.
        with transaction.atomic():
            locked_candidate = (
                CatalogueCandidate.objects.select_for_update()
                .get(pk=candidate_id)
            )

            if (
                locked_candidate.import_status
                != CatalogueCandidate.ImportStatus.APPROVED
            ):
                raise CommandError(
                    "Candidate status changed before import. "
                    "Import cancelled."
                )

            call_command(
                command_name,
                str(locked_candidate.trakt_id),
                **importer_options,
            )

            locked_candidate.import_status = (
                CatalogueCandidate.ImportStatus.IMPORTED
            )
            locked_candidate.save(update_fields=[
                "import_status",
                "updated_at",
            ])

        self.stdout.write(
            self.style.SUCCESS(
                f"\nCandidate #{candidate_id} successfully marked imported."
            )
        )
