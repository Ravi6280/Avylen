import logging
import re
import uuid

from django.conf import settings
from django.db import DatabaseError, transaction

from .models import Event

logger = logging.getLogger(__name__)
PAGES = {"guide", "home", "search_movies", "movie_detail", "watch_title", "my_watchlist", "profile"}
BOT = re.compile(r"bot|crawler|spider|python-|curl/|wget/|headless|go-http|preview|uptimerobot", re.I)
COOKIE = "avylen_visit"


def record(request, response, page):
    agent = request.headers.get("User-Agent", "")
    if (not agent or BOT.search(agent) or request.user.is_staff
            or "prefetch" in request.headers.get("Sec-Purpose", "")
            or request.headers.get("Purpose") == "prefetch"):
        return
    if request.user.is_authenticated and request.user.has_perm("insights.view_event"):
        return
    raw = request.COOKIES.get(COOKIE, "")
    visitor = uuid.UUID(raw) if re.fullmatch("[0-9a-f]{32}", raw) else uuid.uuid4()
    device = "Desktop"
    if re.search("iPad|Tablet|Android(?!.*Mobile)", agent, re.I):
        device = "Tablet"
    elif re.search("Mobile|iPhone|Android", agent, re.I):
        device = "Mobile"

    with transaction.atomic():
        Event.objects.create(visitor=visitor, page=page, device=device,
                             **getattr(request, "insight", {}))
    if not raw or raw != visitor.hex:
        response.set_cookie(COOKIE, visitor.hex, httponly=True,
                            secure=request.is_secure(), samesite="Lax")
    response.headers["Cache-Control"] = "private, no-store"


def collect(get_response):
    def middleware(request):
        response = get_response(request)
        if not settings.INSIGHTS_ENABLED:
            return response
        page = getattr(request.resolver_match, "url_name", None)
        if page not in PAGES or response.status_code != 200:
            return response
        if (request.COOKIES.get("avylen_optout") == "1" or request.headers.get("DNT") == "1"
                or request.headers.get("Sec-GPC") == "1"):
            if COOKIE in request.COOKIES:
                response.delete_cookie(COOKIE)
            return response
        if request.method != "GET" and not (
            request.method == "POST" and getattr(request, "insight", {}).get("provider")
        ):
            return response
        try:
            record(request, response, page)
        except DatabaseError:
            logger.warning("Analytics recording unavailable")
        return response
    return middleware
