
from django.core.paginator import Paginator
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from .discovery import history_for, watchlist_picks
from .models import HistoryEntry

from movies.licensing import playback_available
from movies.artwork import attach_display_posters
from movies.models import Title, WatchlistItem


@never_cache
@login_required
def my_watchlist(request):
    items = WatchlistItem.objects.filter(user=request.user, title__is_published=True)
    kind = request.GET.get("kind", "")
    query = request.GET.get("q", "").strip()[:100]
    sort = request.GET.get("sort", "")
    if kind in Title.ContentType.values:
        items = items.filter(title__content_type=kind)
    if query:
        items = items.filter(title__title__icontains=query)
    order = {"title": "title__title", "rating": "-title__average_rating",
             "oldest": "added_at"}.get(sort, "-added_at")
    items = list(items.select_related("title").order_by(order, "pk"))
    picks = watchlist_picks(request.user)
    personal = attach_display_posters(request, [item.title for item in items] + picks)
    return render(request, "watchlist/index.html", {
        "tmdb_credits": personal, "items": items, "picks": picks,
        "kind": kind, "query": query, "sort": sort,
    })


@never_cache
@login_required
def history(request):
    page = Paginator(history_for(request.user), 20).get_page(request.GET.get("page"))
    for entry in page:
        entry.available = playback_available(entry.title)
    personal = attach_display_posters(request, [entry.title for entry in page])
    return render(request, "watchlist/history.html", {"page": page, "tmdb_credits": personal})


@login_required
@require_POST
def forget(request, pk):
    get_object_or_404(HistoryEntry, pk=pk, user=request.user).delete()
    return redirect("history")


@login_required
@require_POST
def remove(request, pk):
    get_object_or_404(WatchlistItem, pk=pk, user=request.user).delete()
    return redirect("my_watchlist")


@login_required
@require_POST
def toggle_watchlist(request, title_id):
    title = get_object_or_404(
        Title,
        id=title_id,
        is_published=True
    )

    item = WatchlistItem.objects.filter(
        user=request.user,
        title=title
    )

    if item.exists():
        item.delete()
    else:
        WatchlistItem.objects.create(
            user=request.user,
            title=title
        )

    return redirect("movie_detail", slug=title.slug)
