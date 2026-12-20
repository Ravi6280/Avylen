from django.core.management.base import BaseCommand, CommandError

from movies.models import ExternalTitleID, Title
from movies.services.trakt import TraktClient, TraktAPIError


class Command(BaseCommand):
    help = "Preview detailed Trakt TV-series metadata without saving it."

    def add_arguments(self, parser):
        parser.add_argument("trakt_id", type=str)

    def handle(self, *args, **options):
        trakt_id = options["trakt_id"]

        try:
            client = TraktClient()
            show = client.get_show(trakt_id)
            seasons = client.get_show_seasons(trakt_id)
        except (TraktAPIError, ValueError) as exc:
            raise CommandError(str(exc)) from exc

        ids = show.get("ids") or {}
        actual_trakt_id = str(ids.get("trakt") or trakt_id)
        tmdb_id = ids.get("tmdb")

        self.stdout.write(self.style.SUCCESS(
            "\n========== AVYLEN SERIES METADATA PREVIEW =========="
        ))

        fields = [
            ("Title", show.get("title")),
            ("Year", show.get("year")),
            ("Trakt ID", actual_trakt_id),
            ("IMDb ID", ids.get("imdb")),
            ("TMDB ID", tmdb_id),
            ("Overview", show.get("overview")),
            ("First aired", show.get("first_aired")),
            ("Country", show.get("country")),
            ("Language", show.get("language")),
            ("Certification", show.get("certification")),
            ("Network", show.get("network")),
            ("Runtime per episode", show.get("runtime")),
            ("Status", show.get("status")),
            ("Genres", ", ".join(show.get("genres") or [])),
            ("Trakt rating", show.get("rating")),
            ("Votes", show.get("votes")),
            ("Trailer", show.get("trailer")),
            ("Homepage", show.get("homepage")),
        ]

        for label, value in fields:
            self.stdout.write(
                f"{label}: {value if value not in (None, '') else 'Not provided'}"
            )

        self.stdout.write("\n========== SEASON SUMMARY ==========")

        if not seasons:
            self.stdout.write("No seasons returned by Trakt.")

        for season in seasons:
            self.stdout.write(
                f"Season {season.get('number')}: "
                f"{season.get('title') or 'Untitled'} | "
                f"Episodes: {season.get('episode_count', 'Not provided')} | "
                f"Aired: {season.get('aired_episodes', 'Not provided')}"
            )

        self.stdout.write("\n========== LOCAL DATABASE MATCH ==========")

        existing_identifier = ExternalTitleID.objects.filter(
            provider="trakt",
            media_type="series",
            external_id=actual_trakt_id,
        ).select_related("title").first()

        if existing_identifier:
            self.stdout.write(self.style.WARNING(
                f"Already linked to: {existing_identifier.title.title}"
            ))
        else:
            self.stdout.write("No existing Trakt series ID link found.")

        if tmdb_id:
            tmdb_match = Title.objects.filter(
                content_type="series",
                tmdb_id=tmdb_id,
            ).first()

            if tmdb_match:
                self.stdout.write(
                    f"TMDB ID already belongs to: {tmdb_match.title}"
                )
            else:
                self.stdout.write(
                    "TMDB ID is not currently assigned to a local series."
                )

        self.stdout.write(self.style.SUCCESS(
            "\nPREVIEW ONLY — no database changes were made."
        ))
