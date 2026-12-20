from datetime import date

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from movies.models import CatalogueCandidate
from movies.services.trakt import TraktClient, TraktAPIError


class Command(BaseCommand):
    help = (
        "Retrieve one Trakt movie or series and stage it as a "
        "CatalogueCandidate without modifying the live catalogue."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "content_type",
            choices=("movie", "show"),
            help="Content type: movie or show.",
        )
        parser.add_argument(
            "trakt_id",
            type=str,
            help="Numeric Trakt identifier.",
        )

    def handle(self, *args, **options):
        content_type = options["content_type"]
        trakt_id = options["trakt_id"].strip()

        if not trakt_id.isdigit():
            raise CommandError("Trakt ID must contain only digits.")

        db_content_type = (
            "movie" if content_type == "movie" else "series"
        )

        existing = CatalogueCandidate.objects.filter(
            content_type=db_content_type,
            trakt_id=trakt_id,
        ).first()

        if existing:
            raise CommandError(
                f"This Trakt ID is already staged as candidate "
                f"#{existing.pk}: {existing.title} "
                f"(status: {existing.import_status})."
            )

        try:
            client = TraktClient()

            if content_type == "movie":
                detail = client.get_movie(trakt_id)
                released = detail.get("released")
                endpoint = "movies"
            else:
                detail = client.get_show(trakt_id)
                released = detail.get("first_aired")
                endpoint = "shows"

        except (TraktAPIError, ValueError) as exc:
            raise CommandError(str(exc)) from exc

        ids = detail.get("ids") or {}
        actual_trakt_id = str(ids.get("trakt") or trakt_id)

        if actual_trakt_id != trakt_id:
            raise CommandError("Trakt ID verification failed.")

        title = (detail.get("title") or "").strip()

        if not title:
            raise CommandError("Trakt did not return a valid title.")

        release_date = None

        if released:
            try:
                release_date = date.fromisoformat(str(released)[:10])
            except (TypeError, ValueError):
                self.stdout.write(
                    self.style.WARNING(
                        f"Invalid release date skipped: {released}"
                    )
                )

        genres = sorted({
            str(item).strip()
            for item in (detail.get("genres") or [])
            if isinstance(item, str) and item.strip()
        }, key=str.casefold)

        metadata = {
            "year": detail.get("year"),
            "overview": detail.get("overview"),
            "runtime": detail.get("runtime"),
            "status": detail.get("status"),
            "country": detail.get("country"),
            "certification": detail.get("certification"),
        }

        metadata = {
            key: value
            for key, value in metadata.items()
            if value is not None
        }

        source_url = f"https://trakt.tv/{endpoint}/{trakt_id}"

        with transaction.atomic():
            candidate = CatalogueCandidate.objects.create(
                title=title,
                original_title=detail.get("original_title") or "",
                content_type=db_content_type,
                trakt_id=actual_trakt_id,
                tmdb_id=ids.get("tmdb"),
                imdb_id=str(ids["imdb"]) if ids.get("imdb") else None,
                release_date=release_date,
                original_language=detail.get("language") or "",
                metadata=metadata,
                genres=genres,
                raw_data=detail,
                import_status=CatalogueCandidate.ImportStatus.PENDING,
                source_name="Trakt",
                source_url=source_url,
            )

        self.stdout.write(
            self.style.SUCCESS(
                "\nCANDIDATE STAGED SUCCESSFULLY"
            )
        )
        self.stdout.write(f"Candidate ID: #{candidate.pk}")
        self.stdout.write(f"Title: {candidate.title}")
        self.stdout.write(f"Type: {candidate.content_type}")
        self.stdout.write(f"Trakt ID: {candidate.trakt_id}")
        self.stdout.write(f"TMDB ID: {candidate.tmdb_id}")
        self.stdout.write(f"IMDb ID: {candidate.imdb_id}")
        self.stdout.write(f"Status: {candidate.import_status}")

        self.stdout.write(
            self.style.WARNING(
                "\nOnly CatalogueCandidate was created. "
                "No live Title, season, or episode records were modified."
            )
        )
