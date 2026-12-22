from datetime import timedelta
import logging

from django.conf import settings
from django.db import DatabaseError, transaction
from django.db.models import Count
from django.utils import timezone

from insights.models import Event
from .models import Title

logger = logging.getLogger(__name__)


def weekly_lists():
    """Rank title-page interest, counting each browser session once per title."""
    lists = {"movie": [], "series": []}
    if not settings.INSIGHTS_ENABLED:
        return lists
    end = timezone.now()
    try:
        with transaction.atomic():
            ids = list(Event.objects.filter(
                page="movie_detail", occurred__gte=end - timedelta(days=7),
                occurred__lt=end, title_id__isnull=False,
            ).values("title_id").annotate(visits=Count("visitor", distinct=True))
                .filter(visits__gte=3).order_by("-visits", "title_id")
                .values_list("title_id", flat=True))
    except DatabaseError:
        logger.warning("Weekly discovery data unavailable")
        return lists
    if not ids:
        return lists
    published = Title.objects.filter(is_published=True).in_bulk(ids)
    for pk in ids:
        title = published.get(pk)
        if title and title.content_type in lists:
            group = lists[title.content_type]
            if len(group) < 10:
                group.append(title)
    return lists


def related(movie, recommendations):
    """Keep the engine order and fill empty places by shared genres."""
    pool = Title.objects.filter(is_published=True, content_type=movie.content_type).exclude(pk=movie.pk)
    ids = list(dict.fromkeys(t.pk for t in recommendations))
    matches = pool.in_bulk(ids)
    picked = [matches[pk] for pk in ids if pk in matches][:6]
    if len(picked) < 6:
        extra = pool.exclude(pk__in=ids).filter(genres__in=movie.genres.all()).annotate(
            overlap=Count("genres", distinct=True)
        ).order_by("-overlap", "-average_rating", "slug")
        picked.extend(extra[:6 - len(picked)])
    return picked
