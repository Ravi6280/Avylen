"""Discover TMDB posters by title ID. Only explicit staging creates pending assets."""
import json
import os
import re
import time
from collections import Counter

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from movies.licensing import commercial_mode
from movies.models import ArtworkAsset, Title


def fetch(session, path):
    try:
        response = session.get(
            "https://api.themoviedb.org/3/" + path,
            params={"api_key": os.environ["TMDB_API_KEY"]},
            timeout=15, allow_redirects=False,
        )
        if response.status_code != 200:
            raise CommandError(f"TMDB {path} returned HTTP {response.status_code}.")
        data = response.json()
    except (requests.RequestException, ValueError):
        raise CommandError(f"TMDB request failed for {path}.") from None
    if not isinstance(data, dict):
        raise CommandError(f"Invalid TMDB response for {path}.")
    return data


def stage(title, path, url):
    with transaction.atomic():
        current = Title.objects.select_for_update().get(pk=title.pk)
        if (current.content_type, current.tmdb_id) != (title.content_type, title.tmdb_id):
            raise CommandError(f"Title #{title.pk} changed. Repeat preview.")
        if current.artwork_assets.filter(asset_type="poster").exists():
            return False
        ArtworkAsset.objects.create(
            title=current, asset_type="poster", image_url=url,
            source_name="TMDB", source_url="https://www.themoviedb.org/" + path,
            status=ArtworkAsset.Status.PENDING, commercial_use_allowed=False,
        )
        return True


class Command(BaseCommand):
    help = "Preview missing posters or stage pending TMDB URLs for manual review."

    def add_arguments(self, parser):
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--stage", action="store_true")
        mode.add_argument("--personal", action="store_true",
                          help="Build a local non-commercial poster index without database writes.")
        parser.add_argument("--title-id", type=int, action="append")

    def handle(self, *args, **options):
        if not os.getenv("TMDB_API_KEY"):
            raise CommandError("TMDB_API_KEY is not configured.")
        titles = Title.objects.filter(content_type__in=["movie", "series"]).order_by("pk")
        if options["title_id"]:
            titles = titles.filter(pk__in=options["title_id"])
        occupied = set(ArtworkAsset.objects.filter(asset_type="poster")
                       .values_list("title_id", flat=True))
        personal = options["personal"]
        if personal and (not settings.DEBUG or commercial_mode() or options["title_id"]):
            raise CommandError("Personal index requires the full catalogue, DEBUG and non-commercial mode without ads.")
        index = {}
        counts = Counter()
        with requests.Session() as session:
            session.mount("https://api.themoviedb.org/", HTTPAdapter(max_retries=Retry(
                total=3, backoff_factor=1, status_forcelist=[502, 503, 504],
            )))
            images = fetch(session, "configuration").get("images") or {}
            if (images.get("secure_base_url") != "https://image.tmdb.org/t/p/"
                    or "w500" not in images.get("poster_sizes", [])):
                raise CommandError("Unexpected TMDB image configuration.")
            for i, title in enumerate(titles, 1):
                if title.pk in occupied and not personal:
                    state = "existing"
                elif not title.tmdb_id:
                    state = "no ID"
                else:
                    kind = "movie" if title.content_type == "movie" else "tv"
                    path = f"{kind}/{title.tmdb_id}"
                    time.sleep(0.08)
                    data = fetch(session, path)
                    poster = data.get("poster_path")
                    if data.get("id") != title.tmdb_id:
                        raise CommandError(f"TMDB ID mismatch for #{title.pk}.")
                    if not poster:
                        state = "no poster"
                    elif not re.fullmatch(r"/[a-zA-Z0-9_-]+[.](jpg|png|webp)", poster):
                        state = "invalid path"
                    elif options["stage"]:
                        url = images["secure_base_url"] + "w500" + poster
                        state = "pending" if stage(title, path, url) else "existing"
                    else:
                        state = "available"
                        if personal:
                            index[path] = poster
                counts[title.content_type, state] += 1
                if state not in ("available", "pending"):
                    self.stdout.write(f"#{title.pk} {title.title}: {state}")
                if i % 50 == 0:
                    self.stdout.write(f"Checked {i} titles.")
                    self.stdout.flush()
        for (kind, state), total in sorted(counts.items()):
            self.stdout.write(f"{kind} {state}: {total}")
        if personal:
            if not index:
                raise CommandError("No posters found. Existing index preserved.")
            target = settings.BASE_DIR / "personal_posters.json"
            target.write_text(json.dumps(index, sort_keys=True, indent=2), encoding="utf-8")
            self.stdout.write(f"Personal poster index: {len(index)} titles.")
        else:
            self.stdout.write("Pending review only." if options["stage"] else "Preview only.")
