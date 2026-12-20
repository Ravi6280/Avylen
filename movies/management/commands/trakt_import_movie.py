
from datetime import date

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.text import slugify

from movies.models import (
    ExternalTitleID,
    Genre,
    MetadataSource,
    Title,
)
from movies.services.trakt import TraktClient, TraktAPIError


class Command(BaseCommand):
    help = "Safely import or enrich a movie using Trakt metadata."

    def add_arguments(self, parser):
        parser.add_argument("trakt_id", type=str)
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Save changes. Without this flag, only preview changes.",
        )
        parser.add_argument(
            "--create",
            action="store_true",
            help="Allow creation of a new unpublished movie.",
        )

    def handle(self, *args, **options):
        trakt_id = options["trakt_id"]

        try:
            client = TraktClient()
            movie = client.get_movie(trakt_id)
        except (TraktAPIError, ValueError) as exc:
            raise CommandError(str(exc)) from exc

        ids = movie.get("ids") or {}
        actual_trakt_id = str(ids.get("trakt") or trakt_id)
        tmdb_id = ids.get("tmdb")
        imdb_id = ids.get("imdb")

        if not actual_trakt_id.isdigit():
            raise CommandError("Trakt returned an invalid movie ID.")

        movie_name = (movie.get("title") or "").strip()
        if not movie_name:
            raise CommandError("Trakt did not provide a movie title.")

        # Match Trakt first; TMDB is the secondary identifier.
        title = None

        trakt_link = ExternalTitleID.objects.filter(
            provider="trakt",
            media_type="movie",
            external_id=actual_trakt_id,
        ).select_related("title").first()

        if trakt_link:
            title = trakt_link.title

        if title is None and tmdb_id:
            title = Title.objects.filter(
                content_type="movie",
                tmdb_id=tmdb_id,
            ).first()
        creating = title is None

        if creating and not options["create"]:
            raise CommandError(
                "No existing AVYLEN movie matched this Trakt record. "
                "Nothing was saved. Review the record, then use "
                "--create to allow creation of an unpublished movie."
            )

        if creating:
            base_slug = slugify(movie_name)
            if not base_slug:
                raise CommandError("Could not generate a valid movie slug.")

            slug = base_slug
            if Title.objects.filter(slug=slug).exists():
                slug = f"{base_slug}-{actual_trakt_id}"

            title = Title(
                title=movie_name,
                slug=slug,
                content_type="movie",
                is_published=False,
            )
        elif title.content_type != "movie":
            raise CommandError("Matched AVYLEN record is not a movie.")

        # Check TMDB identifier conflicts across the entire catalogue.
        if tmdb_id:
            tmdb_query = Title.objects.filter(tmdb_id=tmdb_id)

            if title.pk:
                tmdb_query = tmdb_query.exclude(pk=title.pk)

            conflict = tmdb_query.first()
            if conflict:
                raise CommandError(
                    f"TMDB ID {tmdb_id} already belongs to "
                    f"{conflict.title}."
                )

        identifiers = [
            ("trakt", actual_trakt_id),
            ("imdb", imdb_id),
        ]

        for provider, external_id in identifiers:
            if not external_id:
                continue

            query = ExternalTitleID.objects.filter(
                provider=provider,
                media_type="movie",
                external_id=str(external_id),
            )

            if title.pk:
                query = query.exclude(title_id=title.pk)

            conflict = query.select_related("title").first()

            if conflict:
                raise CommandError(
                    f"Identifier conflict: {provider} {external_id} "
                    f"belongs to {conflict.title.title}."
                )

        # Prepare metadata without overwriting populated fields.
        raw_fields = {
            "original_title": movie.get("original_title"),
            "tagline": movie.get("tagline"),
            "description": movie.get("overview"),
            "original_language": movie.get("language"),
            "origin_country": movie.get("country"),
            "age_certification": movie.get("certification"),
        }

        proposed = {}

        for field, value in raw_fields.items():
            if value and not getattr(title, field):
                proposed[field] = value

        released = movie.get("released")
        if released and not title.release_date:
            try:
                proposed["release_date"] = date.fromisoformat(released[:10])
            except (TypeError, ValueError):
                self.stdout.write(
                    self.style.WARNING(
                        f"Skipping invalid release date: {released}"
                    )
                )

        runtime = movie.get("runtime")
        if runtime and not title.runtime_minutes:
            try:
                parsed_runtime = int(runtime)
                if parsed_runtime > 0:
                    proposed["runtime_minutes"] = parsed_runtime
            except (TypeError, ValueError):
                self.stdout.write(
                    self.style.WARNING("Skipping invalid runtime.")
                )

        status = movie.get("status")
        valid_statuses = {choice[0] for choice in Title.Status.choices}

        if status in valid_statuses and not title.status:
            proposed["status"] = status

        if tmdb_id and not title.tmdb_id:
            proposed["tmdb_id"] = tmdb_id

        # Prepare genres.
        raw_genres = movie.get("genres") or []
        genre_names = sorted({
            str(name).strip()
            for name in raw_genres
            if isinstance(name, str) and name.strip()
        }, key=str.casefold)

        existing_genre_slugs = set()

        if title.pk:
            existing_genre_slugs = set(
                title.genres.values_list("slug", flat=True)
            )

        genres_to_link = []
        for genre_name in genre_names:
            genre_slug = slugify(genre_name)
            if genre_slug and genre_slug not in existing_genre_slugs:
                genres_to_link.append((genre_name, genre_slug))

        # Preview.
        self.stdout.write(
            self.style.SUCCESS("\n========== MOVIE IMPORT PREVIEW ==========")
        )
        self.stdout.write(f"Movie: {movie_name}")
        self.stdout.write(f"Trakt ID: {actual_trakt_id}")
        self.stdout.write(f"TMDB ID: {tmdb_id}")
        self.stdout.write(f"IMDb ID: {imdb_id}")
        self.stdout.write(
            "Database action: "
            + ("CREATE unpublished movie" if creating else "ENRICH existing movie")
        )

        self.stdout.write("\nMetadata fields to fill:")
        if proposed:
            for field, value in proposed.items():
                self.stdout.write(f"  {field}: {value}")
        else:
            self.stdout.write("  No empty metadata fields.")

        self.stdout.write("\nGenres to link:")
        if genres_to_link:
            for name, slug in genres_to_link:
                self.stdout.write(f"  {name} ({slug})")
        else:
            self.stdout.write("  No new genres to link.")

        self.stdout.write("\nIdentifiers:")
        for provider, external_id in identifiers:
            if external_id:
                self.stdout.write(f"  {provider}: {external_id}")

        if not options["apply"]:
            self.stdout.write(
                self.style.WARNING(
                    "\nDRY RUN â€” no database changes made. "
                    "Use --apply to save. For a new movie, also use --create."
                )
            )
            return

        if creating and not options["create"]:
            raise CommandError("Use --create to create a new movie.")

        source_url = (
            f"https://api.trakt.tv/movies/{actual_trakt_id}?extended=full"
        )

        with transaction.atomic():
            for field, value in proposed.items():
                setattr(title, field, value)

            if creating:
                title.save()
            elif proposed:
                title.save(update_fields=list(proposed.keys()) + ["updated_at"])

            # Link external identifiers.
            for provider, external_id in identifiers:
                if not external_id:
                    continue

                ExternalTitleID.objects.get_or_create(
                    title=title,
                    provider=provider,
                    media_type="movie",
                    external_id=str(external_id),
                )

            # Create genres and link them.
            linked_genres = []

            for genre_name, genre_slug in genres_to_link:
                genre, _ = Genre.objects.get_or_create(
                    slug=genre_slug,
                    defaults={"name": genre_name},
                )
                linked_genres.append(genre)

            if linked_genres:
                title.genres.add(*linked_genres)

            # Record metadata provenance.
            recorded_fields = list(proposed.keys())

            if linked_genres:
                recorded_fields.append("genres")

            for field in recorded_fields:
                MetadataSource.objects.get_or_create(
                    title=title,
                    provider="trakt",
                    external_id=actual_trakt_id,
                    field_name=field,
                    defaults={
                        "source_url": source_url,
                        "notes": (
                            "Retrieved through the Trakt API. "
                            "Use subject to the applicable Trakt API policy."
                        ),
                    },
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"\nImport complete for {title.title}."
            )
        )
        self.stdout.write(f"Metadata fields filled: {len(proposed)}")
        self.stdout.write(f"Genres linked: {len(linked_genres) if options['apply'] else len(genres_to_link)}")

        if creating:
            self.stdout.write(
                self.style.WARNING(
                    "New movie remains unpublished. Review it in Django Admin."
                )
            )

