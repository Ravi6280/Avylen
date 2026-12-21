from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Min, Q
from django.db.models.functions import TruncDate, TruncHour
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe, require_POST

from movies.models import Title
from .models import Event

IST = ZoneInfo("Asia/Kolkata")
PAGE_NAMES = {
    "guide": "Watch guides", "home": "Home", "search_movies": "Search & browse", "movie_detail": "Title pages",
    "watch_title": "Watch pages", "my_watchlist": "Watchlist", "profile": "Profile",
}


def ranked(rows, field, labels=None):
    counts = rows.values(field).annotate(total=Count("pk")).order_by("-total", field)[:10]
    return [((labels or {}).get(row[field], row[field]), row["total"]) for row in counts]


@never_cache
@login_required
@require_safe
def dashboard(request):
    if not (request.user.is_active and (request.user.is_staff or request.user.has_perm("insights.view_event"))):
        raise PermissionDenied
    days = {"1": 1, "7": 7, "30": 30}.get(request.GET.get("days"), 7)
    now = timezone.now().astimezone(IST)
    start = datetime.combine(now.date() - timedelta(days=days - 1), time.min, IST)
    events = Event.objects.filter(occurred__gte=start, occurred__lte=now)
    page = Q(provider="")
    totals = events.aggregate(
        visits=Count("visitor", distinct=True), pages=Count("pk", filter=page),
        plays=Count("pk", filter=~page), searches=Count("pk", filter=Q(searched=True)),
        missed=Count("pk", filter=Q(empty=True)),
    )
    active = Event.objects.filter(occurred__gte=now - timedelta(minutes=5), occurred__lte=now)
    active = active.values("visitor").distinct().count()
    signups = get_user_model().objects.filter(
        date_joined__gte=start, date_joined__lte=now, is_staff=False
    ).count()
    bucket = (TruncHour if days == 1 else TruncDate)("occurred", tzinfo=IST)
    grouped = events.filter(page).annotate(bucket=bucket).values("bucket").annotate(n=Count("pk"))
    counts = {row["bucket"]: row["n"] for row in grouped}
    peak = max(counts.values(), default=1)
    bars = []
    for i in range(now.hour + 1 if days == 1 else days):
        point = start + timedelta(hours=i) if days == 1 else start.date() + timedelta(days=i)
        n = counts.get(point, 0)
        bars.append((point.strftime("%H:00" if days == 1 else "%d %b"), n, round(n * 100 / peak)))
    plays = events.exclude(page)
    popular = ranked(events.filter(page="movie_detail"), "title_id")
    played = ranked(plays, "title_id")
    episodes = list(plays.filter(episode__isnull=False).values(
        "title_id", "season", "episode"
    ).annotate(n=Count("pk")).order_by("-n", "title_id", "season", "episode")[:10])
    ids = {pk for pk, _ in popular + played} | {row["title_id"] for row in episodes}
    names = dict(Title.objects.filter(pk__in=ids).values_list("pk", "title"))

    def title(pk):
        return names.get(pk, "Removed title")

    panels = [
        ("Most viewed titles", [(title(pk), n) for pk, n in popular]),
        ("Top play clicks", [(title(pk), n) for pk, n in played]),
        ("Episode play clicks", [
            (f"{title(r['title_id'])} · S{r['season']} E{r['episode']}", r["n"]) for r in episodes
        ]),
        ("Player choices", ranked(plays, "provider")),
        ("Page views by device", ranked(events.filter(page), "device")),
        ("Page views by section", ranked(events.filter(page), "page", PAGE_NAMES)),
        ("Genre filters", ranked(events.exclude(genre=""), "genre")),
    ]
    return render(request, "insights/dashboard.html", {
        "days": days, "now": now.strftime("%d %b %Y, %H:%M"), "active": active,
        "enabled": settings.INSIGHTS_ENABLED, "bars": bars, "panels": panels,
        "ranges": [(1, "Today"), (7, "7 days"), (30, "30 days")],
        "cards": [("Browser sessions", totals["visits"]), ("Page views", totals["pages"]),
                  ("Play clicks", totals["plays"]), ("Searches", totals["searches"]),
                  ("No results", totals["missed"]), ("New accounts", signups)],
        "first": Event.objects.aggregate(first=Min("occurred"))["first"],
    })


@never_cache
@require_POST
def preferences(request):
    response = redirect("home")
    if request.POST.get("tracking") == "off":
        response.set_cookie("avylen_optout", "1", max_age=31536000, secure=request.is_secure(),
                            httponly=True, samesite="Lax")
        response.delete_cookie("avylen_visit")
    elif request.POST.get("tracking") == "on":
        response.delete_cookie("avylen_optout")
    return response
