from datetime import date
from datetime import datetime, timezone

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.text import slugify

from movies.models import ExternalTitleID, Genre, MetadataSource, Title, Season, Episode
from movies.services.trakt import TraktClient, TraktAPIError


def read_number(value, label):
    if isinstance(value, str) and value.isdecimal():
        value = int(value)
    if type(value) is not int or value < 0:
        raise CommandError(f"Missing or invalid {label}: {value!r}")
    return value


def has_aired(record, now):
    value = record.get("first_aired")
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp <= now


def check_count(record, available, label, warn):
    count = record.get("aired_episodes")
    if count is None:
        warn(f"{label}: no aired count. Cannot verify completeness.")
        return
    count = read_number(count, f"{label} aired count")
    if available < count:
        raise CommandError(
            f"{label}: expected at least {count} aired episodes, received {available}."
        )


def fetch_episodes(client, trakt_id, show, seasons, warn):
    now = datetime.now(timezone.utc)
    result = {}
    regular_count = 0
    for season in seasons:
        if not isinstance(season, dict):
            raise CommandError("Invalid season record.")
        n = read_number(season.get("number"), "season number")
        if n in result:
            raise CommandError(f"Duplicate season {n}.")
        episodes = client.get_season_episodes(trakt_id, n)
        seen = set()
        available = 0
        undated = 0
        for episode in episodes:
            if not isinstance(episode, dict):
                raise CommandError(f"Invalid episode record in season {n}.")
            key = read_number(episode.get("number"), f"episode number in season {n}")
            if key in seen:
                raise CommandError(f"Duplicate episode {key} in season {n}.")
            seen.add(key)
            if "season" in episode and read_number(episode["season"], "episode season") != n:
                raise CommandError(f"Episode {key} belongs to a different season than {n}.")
            # Future releases cannot compensate for missing aired episodes.
            aired = has_aired(episode, now)
            if aired is None:
                undated += 1
            if aired is not False:
                available += 1

        check_count(season, available, f"Season {n}", warn)
        if undated:
            warn(f"Season {n}: {undated} episode(s) without a valid air date. "
                 "Counted as available, air status unverified.")
        if n:
            regular_count += available
            if not episodes and has_aired(season, now) is True:
                raise CommandError(f"Aired season {n} returned no episodes.")
        result[n] = episodes

    # Specials cannot compensate for missing regular episodes.
    check_count(show, regular_count, "Series", warn)
    if not regular_count and (
        has_aired(show, now) is True or show.get("status") == "ended"
    ):
        raise CommandError("Aired series returned no regular aired episodes.")
    if not seasons:
        warn("No seasons returned. Verify the series premiere before publishing.")
    return result


def proposed_genres(title, values):
    if not isinstance(values, list):
        return []
    existing = set(title.genres.values_list("slug", flat=True)) if title.pk else set()
    additions = {}
    for value in values:
        if not isinstance(value, str):
            continue
        name = " ".join(value.split())
        slug = slugify(name)
        if not slug or slug in existing:
            continue
        if len(name) > Genre._meta.get_field("name").max_length:
            continue
        if len(slug) <= Genre._meta.get_field("slug").max_length:
            additions.setdefault(slug, name)
    return sorted(additions.items())


class Command(BaseCommand):
    help = "Safely import or enrich a TV series from Trakt."

    def add_arguments(self, parser):
        parser.add_argument("trakt_id", type=str)
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Save changes. Without this flag, run a preview only.",
        )
        parser.add_argument(
            "--create",
            action="store_true",
            help="Allow creation of a new unpublished series if no match exists.",
        )

    def handle(self, *args, **options):
        trakt_id = options["trakt_id"]

        try:
            client = TraktClient()
            show = client.get_show(trakt_id)
            seasons_data = client.get_show_seasons(trakt_id)

            season_episodes = fetch_episodes(
                client, trakt_id, show, seasons_data, self.stderr.write
            )

        except (TraktAPIError, ValueError) as exc:
            raise CommandError(str(exc)) from exc

        ids = show.get("ids") or {}
        actual_trakt_id = str(ids.get("trakt") or trakt_id)
        tmdb_id = ids.get("tmdb")
        imdb_id = ids.get("imdb")

        if not actual_trakt_id.isdigit():
            raise CommandError("Trakt returned an invalid show ID.")

        # Match Trakt first; TMDB is the secondary identifier.
        title = None

        trakt_link = ExternalTitleID.objects.filter(
            provider="trakt",
            media_type="series",
            external_id=actual_trakt_id,
        ).select_related("title").first()

        if trakt_link:
            title = trakt_link.title

        if title is None and tmdb_id:
            title = Title.objects.filter(
                content_type="series",
                tmdb_id=tmdb_id,
            ).first()
        creating = title is None

        if creating and not options["create"]:
            raise CommandError(
                "No existing AVYLEN series matched this Trakt record. "
                "Nothing was saved. Review the preview first, then use "
                "--create to allow creation of an unpublished series."
            )

        if creating:
            title_name = (show.get("title") or "").strip()
            if not title_name:
                raise CommandError("Trakt did not provide a series title.")

            base_slug = slugify(title_name)
            if not base_slug:
                raise CommandError("Could not generate a valid series slug.")

            slug = base_slug
            if Title.objects.filter(slug=slug).exists():
                slug = f"{base_slug}-{actual_trakt_id}"

            title = Title(
                title=title_name,
                slug=slug,
                content_type="series",
                is_published=False,
            )

        elif title.content_type != "series":
            raise CommandError("Matched AVYLEN record is not a TV series.")

        # Protect globally unique TMDB IDs.
        if tmdb_id:
            tmdb_conflict = Title.objects.filter(
                tmdb_id=tmdb_id
            ).exclude(pk=title.pk if title.pk else None).first()

            if tmdb_conflict:
                raise CommandError(
                    f"TMDB ID {tmdb_id} already belongs to "
                    f"{tmdb_conflict.title}."
                )

        # Protect external identifiers.
        identifiers = [
            ("trakt", actual_trakt_id),
            ("imdb", imdb_id),
        ]

        for provider, external_id in identifiers:
            if not external_id:
                continue

            identifier_query = ExternalTitleID.objects.filter(
                provider=provider,
                media_type="series",
                external_id=str(external_id),
            )

            # Only exclude the current title when it already exists in the DB.
            if title.pk:
                identifier_query = identifier_query.exclude(title_id=title.pk)

            conflict = identifier_query.select_related("title").first()

            if conflict:
                raise CommandError(
                    f"Identifier conflict: {provider} {external_id} "
                    f"belongs to {conflict.title.title}."
                )

        raw_fields = {
            "original_title": show.get("title"),
            "description": show.get("overview"),
            "original_language": show.get("language"),
            "origin_country": show.get("country"),
            "age_certification": show.get("certification"),
        }

        proposed = {}

        for field, value in raw_fields.items():
            if value and not getattr(title, field):
                proposed[field] = value

        first_aired = show.get("first_aired")
        if first_aired and not title.release_date:
            try:
                proposed["release_date"] = date.fromisoformat(first_aired[:10])
            except (TypeError, ValueError):
                self.stdout.write(self.style.WARNING(
                    f"Skipping invalid first-aired date: {first_aired}"
                ))

        runtime = show.get("runtime")
        if runtime and not title.runtime_minutes:
            try:
                runtime = int(runtime)
                if runtime > 0:
                    proposed["runtime_minutes"] = runtime
            except (TypeError, ValueError):
                self.stdout.write(self.style.WARNING(
                    "Skipping invalid episode runtime."
                ))

        status = show.get("status")
        valid_statuses = {choice[0] for choice in Title.Status.choices}
        if status in valid_statuses and not title.status:
            proposed["status"] = status

        if tmdb_id and not title.tmdb_id:
            proposed["tmdb_id"] = tmdb_id

        # Count missing seasons and episodes without modifying the database.
        new_seasons = []
        new_episodes = []
        existing_episode_updates = []

        for season_data in seasons_data:
            number = season_data.get("number")
            if number is None:
                continue

            number = int(number)
            season = None

            if title.pk:
                season = Season.objects.filter(
                    series=title,
                    season_number=number,
                ).first()

            if season is None:
                new_seasons.append(number)

            for episode_data in season_episodes.get(number, []):
                episode_number = episode_data.get("number")
                if episode_number is None:
                    continue

                episode_number = int(episode_number)

                existing_episode = None
                if season and season.pk:
                    existing_episode = Episode.objects.filter(
                        season=season,
                        episode_number=episode_number,
                    ).first()

                if existing_episode is None:
                    new_episodes.append((number, episode_number))
                else:
                    updates = {}
                    overview = episode_data.get("overview")
                    episode_runtime = episode_data.get("runtime")
                    aired = episode_data.get("first_aired")

                    if overview and not existing_episode.description:
                        updates["description"] = overview

                    if episode_runtime and not existing_episode.runtime_minutes:
                        try:
                            parsed_runtime = int(episode_runtime)
                            if parsed_runtime > 0:
                                updates["runtime_minutes"] = parsed_runtime
                        except (TypeError, ValueError):
                            pass

                    if aired and not existing_episode.release_date:
                        try:
                            updates["release_date"] = date.fromisoformat(aired[:10])
                        except (TypeError, ValueError):
                            pass

                    if updates:
                        existing_episode_updates.append(
                            (existing_episode, updates)
                        )

        self.stdout.write(self.style.SUCCESS(
            "\n========== SERIES IMPORT PREVIEW =========="
        ))
        self.stdout.write(f"Series: {show.get('title')}")
        self.stdout.write(f"Trakt ID: {actual_trakt_id}")
        self.stdout.write(f"TMDB ID: {tmdb_id}")
        self.stdout.write(f"IMDb ID: {imdb_id}")
        self.stdout.write(
            "Database action: "
            + ("CREATE unpublished series" if creating else "ENRICH existing series")
        )

        self.stdout.write("\nMetadata fields to fill:")
        if proposed:
            for field, value in proposed.items():
                self.stdout.write(f"  {field}: {value}")
        else:
            self.stdout.write("  No empty metadata fields.")

        genres_to_link = proposed_genres(title, show.get("genres"))
        self.stdout.write("\nGenres to link:")
        for slug, name in genres_to_link:
            self.stdout.write(f"  {name} ({slug})")
        if not genres_to_link:
            self.stdout.write("  No new genres to link.")

        self.stdout.write("\nSeason and episode changes:")
        self.stdout.write(f"  New seasons: {len(new_seasons)}")
        self.stdout.write(f"  New episodes: {len(new_episodes)}")
        self.stdout.write(
            f"  Existing episodes to enrich: {len(existing_episode_updates)}"
        )

        if new_seasons:
            self.stdout.write(
                "  Season numbers: " + ", ".join(map(str, new_seasons))
            )

        self.stdout.write("\nIdentifiers to link:")
        for provider, external_id in identifiers:
            if external_id:
                self.stdout.write(f"  {provider}: {external_id}")

        if not options["apply"]:
            self.stdout.write(self.style.WARNING(
                "\nDRY RUN - no database changes made. "
                "Use --apply to save. If creating a new series, "
                "also include --create."
            ))
            return

        if creating and not options["create"]:
            raise CommandError("Use --create to create a new series.")

        source_url = (
            f"https://api.trakt.tv/shows/{actual_trakt_id}?extended=full"
        )

        with transaction.atomic():
            for field, value in proposed.items():
                setattr(title, field, value)

            if creating:
                title.save()
            elif proposed:
                title.save(update_fields=list(proposed.keys()) + ["updated_at"])

            for provider, external_id in identifiers:
                if not external_id:
                    continue

                ExternalTitleID.objects.get_or_create(
                    title=title,
                    provider=provider,
                    media_type="series",
                    external_id=str(external_id),
                )

            recorded_fields = list(proposed)
            for slug, name in genres_to_link:
                genre, _ = Genre.objects.get_or_create(slug=slug, defaults={"name": name})
                title.genres.add(genre)
            if genres_to_link:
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

            seasons_by_number = {}

            for season_data in seasons_data:
                number = season_data.get("number")
                if number is None:
                    continue

                number = int(number)
                season_name = season_data.get("title") or f"Season {number}"

                season, _ = Season.objects.get_or_create(
                    series=title,
                    season_number=number,
                    defaults={"name": season_name},
                )
                seasons_by_number[number] = season

            episodes_created = 0

            for season_number, episodes in season_episodes.items():
                season = seasons_by_number.get(season_number)
                if season is None:
                    continue

                for episode_data in episodes:
                    episode_number = episode_data.get("number")
                    if episode_number is None:
                        continue

                    episode_number = int(episode_number)
                    episode_title = (
                        episode_data.get("title")
                        or f"Episode {episode_number}"
                    )

                    episode_defaults = {
                        "title": episode_title,
                        "description": episode_data.get("overview") or "",
                    }

                    episode_runtime = episode_data.get("runtime")
                    try:
                        if episode_runtime:
                            parsed_runtime = int(episode_runtime)
                            if parsed_runtime > 0:
                                episode_defaults["runtime_minutes"] = parsed_runtime
                    except (TypeError, ValueError):
                        pass

                    aired = episode_data.get("first_aired")
                    if aired:
                        try:
                            episode_defaults["release_date"] = date.fromisoformat(
                                aired[:10]
                            )
                        except (TypeError, ValueError):
                            pass

                    _, created = Episode.objects.get_or_create(
                        season=season,
                        episode_number=episode_number,
                        defaults=episode_defaults,
                    )
                    if created:
                        episodes_created += 1

            for existing_episode, updates in existing_episode_updates:
                for field, value in updates.items():
                    setattr(existing_episode, field, value)
                existing_episode.save(update_fields=list(updates.keys()))

        self.stdout.write(self.style.SUCCESS(
            f"\nImport complete for {title.title}."
        ))
        self.stdout.write(f"Metadata fields filled: {len(proposed)}")
        self.stdout.write(f"New seasons created: {len(new_seasons)}")
        self.stdout.write(f"New episodes created: {episodes_created}")
        self.stdout.write(
            f"Existing episodes enriched: {len(existing_episode_updates)}"
        )
        if creating:
            self.stdout.write(self.style.WARNING(
                "The new series is unpublished. Review it in Django Admin "
                "before making it visible on AVYLEN."
            ))

