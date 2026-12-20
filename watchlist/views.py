
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST

from movies.artwork import attach_display_posters
from movies.models import Title, WatchlistItem


@login_required
def my_watchlist(request):
    items = WatchlistItem.objects.filter(
        user=request.user
    ).select_related("title")

    items = list(items)
    personal = attach_display_posters(request, [item.title for item in items])

    return render(request, "watchlist/index.html", {
        "tmdb_credits": personal,
        "items": items
    })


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
