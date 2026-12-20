from django.core.management.base import BaseCommand, CommandError

from movies.services.trakt import TraktClient, TraktAPIError


class Command(BaseCommand):
    help = "Search Trakt for movies or shows without importing them."

    def add_arguments(self, parser):
        parser.add_argument("query", type=str)
        parser.add_argument(
            "--type",
            choices=["movie", "show"],
            default="movie",
        )
        parser.add_argument("--limit", type=int, default=5)

    def handle(self, *args, **options):
        try:
            client = TraktClient()
            results = client.search(
                options["query"],
                media_type=options["type"],
                limit=options["limit"],
            )
        except (TraktAPIError, ValueError) as exc:
            raise CommandError(str(exc)) from exc

        if not results:
            self.stdout.write(self.style.WARNING("No results found."))
            return

        self.stdout.write(self.style.SUCCESS(
            f"Found {len(results)} result(s). No database changes made.\n"
        ))

        for index, result in enumerate(results, start=1):
            item = result.get(options["type"], {})
            ids = item.get("ids") or {}

            self.stdout.write(
                f"{index}. {item.get('title', 'Unknown title')} "
                f"({item.get('year') or 'Year unknown'})"
            )
            self.stdout.write(f"   Trakt ID: {ids.get('trakt', 'N/A')}")
            self.stdout.write(f"   IMDb ID:  {ids.get('imdb', 'N/A')}")
            self.stdout.write(f"   TMDB ID:  {ids.get('tmdb', 'N/A')}")
