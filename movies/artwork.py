
import json
import re
from urllib.parse import urlsplit

from django.conf import settings

from movies.licensing import commercial_mode
from movies.models import ArtworkAsset


def attach_display_posters(request, titles):
    """Keep attributed TMDB display separate from reviewed artwork."""
    titles = attach_approved_artwork(titles)
    index = {}
    if not commercial_mode() and settings.TMDB_NONCOMMERCIAL_POSTERS:
        try:
            data = json.loads(settings.TMDB_NONCOMMERCIAL_POSTERS)
            if isinstance(data, dict):
                index = data
        except ValueError:
            pass
    elif (settings.DEBUG and not commercial_mode()
            and request.META.get("REMOTE_ADDR") in {"127.0.0.1", "::1"}
            and urlsplit("//" + request.get_host()).hostname in {"localhost", "127.0.0.1", "::1"}):
        try:
            data = json.loads((settings.BASE_DIR / "personal_posters.json").read_text(encoding="utf-8"))
            if isinstance(data, dict):
                index = data
        except (OSError, ValueError):
            pass
    used_tmdb = False
    for title in titles:
        title.display_poster_url = title.approved_poster_url
        kind = "movie" if title.content_type == "movie" else "tv"
        path = index.get(f"{kind}/{title.tmdb_id}") if title.tmdb_id else None
        if (not title.display_poster_url and isinstance(path, str)
                and re.fullmatch(r"/[a-zA-Z0-9_-]+[.](jpg|png|webp)", path)):
            used_tmdb = True
            title.display_poster_url = "https://image.tmdb.org/t/p/w500" + path
    return used_tmdb


def _get_asset_url(asset):
    """
    Prefer a locally stored image.
    Fall back to its verified external URL.
    """
    if commercial_mode():
        # Current cards cannot display asset-specific attribution.
        if asset.attribution_text.strip() or not all(
            value.strip() for value in (asset.licence_name, asset.licence_url, asset.source_url)
        ):
            return None
    if asset.image_file:
        try:
            return asset.image_file.url
        except (ValueError, OSError):
            pass

    return asset.image_url or None


def attach_approved_artwork(titles):
    """
    Attach only approved, commercially permitted,
    verified artwork to a collection of titles.
    """
    titles = list(titles)

    if not titles:
        return titles

    title_ids = {
        title.pk
        for title in titles
        if title.pk is not None
    }

    assets = ArtworkAsset.objects.filter(
        title_id__in=title_ids,
        status=ArtworkAsset.Status.APPROVED,
        commercial_use_allowed=True,
        verified_at__isnull=False,
        asset_type__in=[
            ArtworkAsset.AssetType.POSTER,
            ArtworkAsset.AssetType.BACKDROP,
        ],
    ).order_by(
        "title_id",
        "asset_type",
        "-is_primary",
        "-verified_at",
        "-created_at",
    )

    selected = {}

    for asset in assets:
        key = (asset.title_id, asset.asset_type)

        if key not in selected:
            image_url = _get_asset_url(asset)

            if image_url:
                selected[key] = image_url

    for title in titles:
        title.approved_poster_url = selected.get(
            (title.pk, ArtworkAsset.AssetType.POSTER)
        )
        title.approved_backdrop_url = selected.get(
            (title.pk, ArtworkAsset.AssetType.BACKDROP)
        )

    return titles


def get_approved_artwork(title, asset_type="poster"):
    """Return the best verified, commercially permitted artwork."""

    assets = ArtworkAsset.objects.filter(
        title=title,
        asset_type=asset_type,
        status=ArtworkAsset.Status.APPROVED,
        commercial_use_allowed=True,
        verified_at__isnull=False,
    ).order_by(
        "-is_primary",
        "-verified_at",
        "-created_at",
    )

    for asset in assets:
        image_url = _get_asset_url(asset)

        if image_url:
            return asset

    return None
