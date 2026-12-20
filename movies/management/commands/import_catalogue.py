
import csv
from datetime import date
from pathlib import Path
from django.db import transaction
from django.core.management.base import BaseCommand, CommandError

from django.utils.text import slugify

from movies.models import (
    ContentTag,
    ExternalTitleID,
    Genre,
    Title,
)


class Command(BaseCommand):
    help = "Import AVYLEN movies and series from a CSV file."

    def add_arguments(self, parser):
        parser.add_argument("csv_file", type=str)
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Validate the CSV without saving changes.",
        )
        parser.add_argument(
            "--update",
            action="store_true",
            help="Update existing titles matched by slug.",
        )

    def parse_bool(self, value, field_name):
        value = value.strip().lower()

        if value == "":
            return None
        if value in ("true", "1", "yes"):
            return True
        if value in ("false", "0", "no"):
            return False

        raise ValueError(
            f"Invalid boolean value for {field_name}: {value}"
        )

    def parse_date(self, value, field_name):
        value = value.strip()

        if not value:
            return None

        try:
            return date.fromisoformat(value)
        except ValueError:
            raise ValueError(
                f"Invalid {field_name}: {value}. Use YYYY-MM-DD."
            )

    def parse_integer(self, value, field_name):
        value = value.strip()

        if not value:
            return None

        try:
            number = int(value)
            if number < 0:
                raise ValueError
            return number
        except ValueError:
            raise ValueError(
                f"Invalid non-negative integer for {field_name}: {value}"
            )

    def get_names(self, value):
        return [
            name.strip()
            for name in value.split(",")
            if name.strip()
        ]

    def handle(self, *args, **options):
        csv_path = Path(options["csv_file"])

        if not csv_path.is_file():
            raise CommandError(f"CSV file not found: {csv_path}")

        dry_run = options["dry_run"]
        update_existing = options["update"]

        required_columns = {
            "title",
            "content_type",
            "slug",
        }

        plans = []
        errors = []
        seen_slugs = set()

        with csv_path.open(
            "r",
            encoding="utf-8-sig",
            newline=""
        ) as file:
            reader = csv.DictReader(file)

            if not reader.fieldnames:
                raise CommandError("CSV file is empty.")

            missing = required_columns - set(reader.fieldnames)

            if missing:
                raise CommandError(
                    "Missing required columns: "
                    + ", ".join(sorted(missing))
                )

            for row_number, row in enumerate(reader, start=2):
                try:
                    title_name = (row.get("title") or "").strip()
                    content_type = (
                        row.get("content_type") or ""
                    ).strip().lower()

                    slug = (
                        row.get("slug") or ""
                    ).strip() or slugify(title_name)

                    if not title_name:
                        raise ValueError("Title is required.")

                    if not slug:
                        raise ValueError("A valid slug is required.")

                    if content_type not in ("movie", "series"):
                        raise ValueError(
                            "content_type must be movie or series."
                        )

                    if slug in seen_slugs:
                        raise ValueError(
                            f"Duplicate slug in CSV: {slug}"
                        )

                    seen_slugs.add(slug)

                    release_date = self.parse_date(
                        row.get("release_date", ""),
                        "release_date",
                    )

                    last_air_date = self.parse_date(
                        row.get("last_air_date", ""),
                        "last_air_date",
                    )

                    runtime = self.parse_integer(
                        row.get("runtime_minutes", ""),
                        "runtime_minutes",
                    )

                    tmdb_id = self.parse_integer(
                        row.get("tmdb_id", ""),
                        "tmdb_id",
                    )

                    published = self.parse_bool(
                        row.get("is_published", "false"),
                        "is_published",
                    )

                    featured = self.parse_bool(
                        row.get("is_featured", "false"),
                        "is_featured",
                    )

                    status = (
                        row.get("status") or ""
                    ).strip().lower()

                    valid_statuses = {
                        "",
                        "released",
                        "upcoming",
                        "returning",
                        "ended",
                        "canceled",
                        "in_production",
                        "planned",
                    }

                    if status not in valid_statuses:
                        raise ValueError(
                            f"Invalid status: {status}"
                        )

                    if content_type == "movie" and status in {
                        "returning",
                        "ended",
                        "canceled",
                        "in_production",
                        "planned",
                    }:
                        raise ValueError(
                            "Series-only status used for a movie."
                        )

                    if runtime == 0:
                        raise ValueError(
                            "runtime_minutes must be greater than zero."
                        )

                    language = (
                        row.get("original_language") or ""
                    ).strip()

                    country = (
                        row.get("origin_country") or ""
                    ).strip()

                    if len(language) > 10:
                        raise ValueError(
                            "original_language must be at most 10 characters."
                        )

                    if len(country) > 100:
                        raise ValueError(
                            "origin_country must be at most 100 characters."
                        )

                    certification = (
                        row.get("age_certification") or ""
                    ).strip()

                    if len(certification) > 30:
                        raise ValueError(
                            "age_certification must be at most 30 characters."
                        )

                    poster_url = (
                        row.get("poster_url") or ""
                    ).strip()

                    backdrop_url = (
                        row.get("backdrop_url") or ""
                    ).strip()

                    from django.core.validators import URLValidator
                    from django.core.exceptions import ValidationError

                    validator = URLValidator(schemes=["http", "https"])

                    for url in (poster_url, backdrop_url):
                        if url:
                            try:
                                validator(url)
                            except ValidationError:
                                raise ValueError(
                                    f"Invalid media URL: {url}"
                                )

                    genre_names = self.get_names(
                        row.get("genres", "")
                    )

                    tag_names = self.get_names(
                        row.get("tags", "")
                    )

                    external_ids = []

                    for field, provider in (
                        ("imdb_id", "imdb"),
                        ("tvdb_id", "tvdb"),
                        ("anilist_id", "anilist"),
                        ("mal_id", "mal"),
                    ):
                        external_id = (
                            row.get(field) or ""
                        ).strip()

                        if external_id:
                            external_ids.append(
                                (provider, external_id)
                            )

                    for name in genre_names:
                        if not Genre.objects.filter(name__iexact=name).exists():
                            raise ValueError(
                                f"Genre does not exist: {name}"
                            )

                    for name in tag_names:
                        if not ContentTag.objects.filter(name__iexact=name).exists():
                            raise ValueError(
                                f"Content tag does not exist: {name}"
                            )

                    existing = Title.objects.filter(slug=slug).first()

                    if existing and not update_existing:
                        raise ValueError(
                            f"Title already exists: {slug}. "
                            "Use --update to update it."
                        )

                    if existing and existing.content_type != content_type:
                        raise ValueError(
                            "Cannot change an existing title's content type."
                        )

                    if tmdb_id:
                        duplicate_tmdb = Title.objects.filter(
                            tmdb_id=tmdb_id
                        ).exclude(slug=slug).exists()

                        if duplicate_tmdb:
                            raise ValueError(
                                f"TMDB movie ID already assigned: {tmdb_id}"
                            )

                    plans.append({
                        "row_number": row_number,
                        "slug": slug,
                        "existing": existing,
                        "content_type": content_type,
                        "data": {
                            "title": title_name,
                            "original_title": (
                                row.get("original_title") or ""
                            ).strip(),
                            "content_type": content_type,
                            "description": (
                                row.get("description") or ""
                            ).strip(),
                            "tagline": (
                                row.get("tagline") or ""
                            ).strip(),
                            "release_date": release_date,
                            "last_air_date": last_air_date,
                            "original_language": language,
                            "origin_country": country,
                            "age_certification": certification,
                            "runtime_minutes": runtime,
                            "tmdb_id": tmdb_id,
                            "poster_url": poster_url,
                            "backdrop_url": backdrop_url,
                            "trailer_youtube_id": (
                                row.get("trailer_youtube_id") or ""
                            ).strip(),
                            "status": status,
                            "is_published": published,
                            "is_featured": featured,
                        },
                        "genres": genre_names,
                        "tags": tag_names,
                        "genres_provided": bool((row.get("genres") or "").strip()),
                        "tags_provided": bool((row.get("tags") or "").strip()),
                        "external_ids": external_ids,
                    })

                except Exception as exc:
                    errors.append(
                        f"Row {row_number}: {exc}"
                    )

        if errors:
            self.stdout.write(
                self.style.ERROR(
                    f"CSV validation failed: {len(errors)} error(s)"
                )
            )

            for error in errors:
                self.stdout.write(error)

            raise CommandError(
                "Import stopped. No titles were saved."
            )

        if dry_run:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Dry run successful: {len(plans)} row(s) validated. "
                    "No database changes made."
                )
            )
            return

        
        created_count = 0
        updated_count = 0

        with transaction.atomic():
            for plan in plans:
                defaults = plan["data"]

                # For existing titles, blank CSV fields preserve
                # their current database values.
                if plan["existing"]:
                    defaults = {
                        key: value
                        for key, value in defaults.items()
                        if value is not None and value != ""
                    }

                else:
                    defaults = {
                        key: value
                        for key, value in defaults.items()
                        if value is not None
                    }

                title, created = Title.objects.update_or_create(
                    slug=plan["slug"],
                    defaults=defaults,
                )

                # Only replace genres when the CSV column is populated.
                if plan["genres_provided"]:
                    title.genres.set(
                        Genre.objects.filter(
                            name__in=plan["genres"]
                        )
                    )

                # Only replace tags when the CSV column is populated.
                if plan["tags_provided"]:
                    title.tags.set(
                        ContentTag.objects.filter(
                            name__in=plan["tags"]
                        )
                    )

                # Update external identifiers without creating
                # duplicate identifiers for the same title/provider.
                for provider, external_id in plan["external_ids"]:
                    identifier = ExternalTitleID.objects.filter(
                        provider=provider,
                        media_type=plan["content_type"],
                        external_id=external_id,
                    ).first()

                    if identifier and identifier.title_id != title.id:
                        raise CommandError(
                            f"External ID conflict: "
                            f"{provider} {external_id}"
                        )

                    ExternalTitleID.objects.update_or_create(
                        title=title,
                        provider=provider,
                        media_type=plan["content_type"],
                        defaults={
                            "external_id": external_id
                        },
                    )

                if created:
                    created_count += 1
                else:
                    updated_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Import complete. Created: {created_count}; "
                f"Updated: {updated_count}."
            )
        )
