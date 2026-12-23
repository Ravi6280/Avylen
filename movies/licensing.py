"""Commercial display and streaming restrictions. No automatic rights grants."""
from datetime import date, datetime, timezone

from django.conf import settings


def commercial_mode():
    return settings.COMMERCIAL_MODE or settings.ADS_ENABLED


def licensed_for_playback(title):
    # No trusted location or episode-level rights enforcement is available.
    grant = settings.COMMERCIAL_PLAYBACK_RIGHTS.get(title.slug)
    if not isinstance(grant, dict):
        return False
    try:
        start = date.fromisoformat(grant["start"])
        end = date.fromisoformat(grant["end"])
    except (KeyError, TypeError, ValueError):
        return False
    today = datetime.now(timezone.utc).date()
    return (
        start <= today <= end
        and grant.get("provider") == "nexstream"
        and grant.get("territory") == "worldwide"
        and grant.get("scope") == "whole_title_avod"
        and grant.get("kind") == title.content_type
        and type(grant.get("tmdb_id")) is int
        and grant["tmdb_id"] == title.tmdb_id
        and isinstance(grant.get("reference"), str)
        and bool(grant["reference"].strip())
    )


def playback_available(title):
    allowed = settings.NEXSTREAM_ALLOWED_SLUGS
    if commercial_mode() and (title.slug not in allowed or not licensed_for_playback(title)):
        return False
    return bool(
        title.tmdb_id and settings.NEXSTREAM_ENABLED and settings.NEXSTREAM_API_KEY.strip()
        and (not settings.IS_PRODUCTION or title.slug in allowed)
    )
