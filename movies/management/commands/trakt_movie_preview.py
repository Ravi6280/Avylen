from django.core.management.base import BaseCommand, CommandError

from movies.models import ExternalTitleID, Title
from movies.services.trakt import TraktClient, TraktAPIError


class Command(BaseCommand):
    help = "Preview detailed Trakt movie metadata without saving it."

    def add_arguments(self, parser):
        parser.add_argument("trakt_id", type=str)

    def handle(self, *args, **options):
        trakt_id = options["trakt_id"]

        try:
            client = TraktClient()
            movie = client.get_movie(trakt_id)
        except (TraktAPIError, ValueError) as exc:
            raise CommandError(str(exc)) from exc

        ids = movie.get("ids") or {}
        title_name = movie.get("title", "")
        year = movie.get("year")
        tmdb_id = ids.get("tmdb")

        self.stdout.write(self.style.SUCCESS(
            "\n========== AVYLEN METADATA PREVIEW ==========\n"
        ))

        fields = [
            ("Title", title_name),
            ("Original title", movie.get("original_title")),
            ("Year", year),
            ("Trakt ID", ids.get("trakt")),
            ("IMDb ID", ids.get("imdb")),
            ("TMDB ID", tmdb_id),
            ("Tagline", movie.get("tagline")),
            ("Overview", movie.get("overview")),
            ("Release date", movie.get("released")),
            ("Runtime", movie.get("runtime")),
            ("Language", movie.get("language")),
            ("Country", movie.get("country")),
            ("Certification", movie.get("certification")),
            ("Status", movie.get("status")),
            ("Genres", ", ".join(movie.get("genres") or [])),
            ("Trakt rating", movie.get("rating")),
            ("Votes", movie.get("votes")),
            ("Trailer", movie.get("trailer")),
            ("Homepage", movie.get("homepage")),
        ]

        for label, value in fields:
            self.stdout.write(f"{label}: {value if value not in (None, '') else 'Not provided'}")

        self.stdout.write("\n========== LOCAL DATABASE MATCH ==========")

        existing_identifier = ExternalTitleID.objects.filter(
            provider="trakt",
            media_type="movie",
            external_id=str(ids.get("trakt", trakt_id)),
        ).select_related("title").first()

        if existing_identifier:
            self.stdout.write(
                self.style.WARNING(
                    f"Already linked to: {existing_identifier.title.title}"
                )
            )
        else:
            self.stdout.write("No existing Trakt ID link found.")

        if tmdb_id:
            tmdb_match = Title.objects.filter(tmdb_id=tmdb_id).first()
            if tmdb_match:
                self.stdout.write(
                    f"TMDB ID already belongs to: {tmdb_match.title}"
                )
            else:
                self.stdout.write("TMDB ID is not currently assigned locally.")

        self.stdout.write(
            self.style.SUCCESS(
                "\nPREVIEW ONLY — no database changes were made."
            )
        )
