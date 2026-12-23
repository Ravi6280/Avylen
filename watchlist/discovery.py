from django.db.models import Count, OuterRef, Q, Subquery
from django.utils import timezone

from movies.models import Episode, Title, UserRating, WatchlistItem
from .models import HistoryEntry


def history_for(user):
    return HistoryEntry.objects.filter(user=user, title__is_published=True).select_related(
        "title", "episode__season"
    )


def continue_watching(user):
    entries = history_for(user)
    newest = entries.filter(title_id=OuterRef("title_id")).values("pk")[:1]
    return list(entries.filter(pk=Subquery(newest))[:6])


def next_episode(episode):
    season = episode.season
    later = Q(season=season, episode_number__gt=episode.episode_number)
    if season.season_number:
        later |= Q(season__season_number__gt=season.season_number)
    return Episode.objects.filter(
        later, season__series_id=season.series_id, release_date__lte=timezone.localdate()
    ).select_related("season").order_by("season__season_number", "episode_number").first()


def watchlist_picks(user):
    saved = WatchlistItem.objects.filter(user=user, title__is_published=True)
    genres = saved.values("title__genres")
    return list(Title.objects.filter(is_published=True, genres__in=genres)
                .exclude(pk__in=saved.values("title_id"))
                .exclude(pk__in=UserRating.objects.filter(user=user).values("title_id"))
                .exclude(pk__in=HistoryEntry.objects.filter(user=user).values("title_id"))
                .annotate(matches=Count("genres", distinct=True))
                .order_by("-matches", "-average_rating", "slug")[:6])
