from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Prefetch, Q, Window
from django.middleware.http import ConditionalGetMiddleware
from django.utils.decorators import decorator_from_middleware
from django.http import Http404, JsonResponse
from django.utils.text import Truncator
from django.urls import reverse
from django.utils import timezone
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_http_methods

from movies.artwork import attach_display_posters
from movies.licensing import commercial_mode, playback_available
from movies.forms import RatingForm
from movies.guides import GUIDES
from watchlist.discovery import continue_watching, next_episode
from watchlist.models import HistoryEntry
from movies.discovery import related, weekly_lists
from movies.seo import list_schema, metadata
from movies.models import Episode, Genre, Title, UserRating
from recommendations.ml_engine import (
    get_personalized_recommendations,
    get_similar_titles,
)
from recommendations.series_engine import (
    get_series_recommendations,
    get_similar_series,
)


def published_genres():
    return Genre.objects.filter(titles__is_published=True).exclude(slug="").distinct().order_by("name")


def christmas_picks():
    today = timezone.localdate()
    if today.month != 12 and not (today.month == 1 and today.day <= 5):
        return []
    order = (
        "home-alone", "frozen", "harry-potter-and-the-philosophers-stone",
        "home-alone-2-lost-in-new-york", "die-hard", "frozen-ii",
    )
    movies = Title.objects.filter(
        is_published=True, content_type=Title.ContentType.MOVIE
    ).in_bulk(order, field_name="slug")
    return [movies[slug] for slug in order if slug in movies]


@never_cache
def home(request):
    featured = Title.objects.filter(
        is_published=True, is_featured=True
    ).first()

    cards = Title.objects.filter(is_published=True).only(
        "title", "content_type", "tmdb_id", "slug", "average_rating", "release_date"
    ).order_by("-average_rating", "pk")
    trending_movies = list(cards.filter(content_type=Title.ContentType.MOVIE)[:12])
    popular_series = list(cards.filter(content_type=Title.ContentType.SERIES).annotate(
        total_series=Window(expression=Count("pk"))
    )[:12])
    series_count = popular_series[0].total_series if popular_series else 0

    genres = published_genres()
    personalized_movies = []
    recommendation_is_personalized = False

    recommended_series = []
    series_recommendation_is_personalized = False

    if request.user.is_authenticated:
        try:
            personalized_movies = get_personalized_recommendations(
                request.user, limit=12
            )
            recommendation_is_personalized = bool(personalized_movies)
        except Exception as exc:
            # Keep the homepage available if artifacts are not installed yet.
            messages.warning(
                request,
                "Personalized recommendations are temporarily unavailable. "
                "Showing popular movies instead.",
            )
            print(f"AVYLEN recommendation engine: {exc}")

        if not personalized_movies:
            personalized_movies = list(trending_movies)

        if series_count >= 2:
            try:
                recommended_series = get_series_recommendations(
                    request.user, limit=12
                )
                series_recommendation_is_personalized = bool(
                    UserRating.objects.filter(
                        user=request.user,
                        title__content_type=Title.ContentType.SERIES,
                    ).exists()
                    or request.user.watchlistitem_set.filter(
                        title__content_type=Title.ContentType.SERIES
                    ).exists()
                )
            except Exception as exc:
                messages.warning(
                    request,
                    "Series recommendations are temporarily unavailable.",
                )
                print(f"AVYLEN series recommendation engine: {exc}")
                recommended_series = []

    # Attach eligible artwork in one query for all homepage titles.
    holiday = christmas_picks()
    candidates = Title.objects.filter(is_published=True).in_bulk(
        [slug for guide in GUIDES.values() for slug in guide["picks"]], field_name="slug"
    )
    shelves = []
    for key, guide_data in GUIDES.items():
        cover = next((candidates[s] for s in guide_data["picks"] if s in candidates), None)
        if cover:
            shelves.append((key, guide_data, cover))
    homepage_titles = list(holiday) + [cover for _, _, cover in shelves]
    if featured:
        homepage_titles.append(featured)
    recent = continue_watching(request.user) if request.user.is_authenticated else []
    for entry in recent:
        entry.available = playback_available(entry.title)
        homepage_titles.append(entry.title)
    weekly = weekly_lists()
    homepage_titles.extend(weekly["movie"] + weekly["series"])
    homepage_titles.extend(trending_movies)
    homepage_titles.extend(popular_series)
    homepage_titles.extend(personalized_movies)
    homepage_titles.extend(recommended_series)
    personal = attach_display_posters(request, homepage_titles)

    return render(request, "home.html", {
        "tmdb_credits": personal,
        "seo": metadata(request, "AVYLEN | Discover Movies & TV Series",
                        "Find your next movie or TV series with curated watch guides, genre filters, episode lists and personal watchlists.", reverse("home")),
        "shelves": shelves,
        "featured": featured,
        "holiday": holiday,
        "recent": recent,
        "weekly": weekly,
        "trending_movies": trending_movies,
        "popular_series": popular_series,
        "series_count": series_count,
        "genres": genres,
        "personalized_movies": personalized_movies,
        "recommendation_is_personalized": recommendation_is_personalized,
        "recommended_series": recommended_series,
        "series_recommendation_is_personalized": series_recommendation_is_personalized,
    })


def guide(request, key):
    data = GUIDES.get(key)
    if not data:
        raise Http404
    titles = Title.objects.filter(is_published=True).in_bulk(data["picks"], field_name="slug")
    picks = [(titles[s], note) for s, note in data["picks"].items() if s in titles]
    if not picks:
        raise Http404
    credits = attach_display_posters(request, list(titles.values()))
    return render(request, "movies/guide.html", {
        "list_schema": list_schema(request, data["name"], [title for title, _ in picks]),
        "guide": data, "picks": picks, "tmdb_credits": credits,
        "seo": metadata(request, data["name"] + " | AVYLEN", data["intro"],
                        reverse("guide", args=[key]), picks[0][0].display_poster_url),
    })


def catalogue_page(request, queryset):
    # A stable final key prevents tied ratings from reshuffling between pages.
    cards = queryset.only("title", "content_type", "tmdb_id", "slug", "release_date",
                          "average_rating").order_by("-average_rating", "title", "pk")
    return Paginator(cards, 36).get_page(request.GET.get("page"))


def genre_page(request, slug):
    genre = get_object_or_404(published_genres(), slug=slug)
    query = request.GET.get("q", "").strip()[:100]
    titles = genre.titles.filter(is_published=True)
    if query:
        titles = titles.filter(title__icontains=query)
    page = catalogue_page(request, titles)
    items = list(page)
    path = reverse("genre_page", args=[slug])
    suffix = ""
    if page.number > 1 and not query:
        path += f"?page={page.number}"
        suffix = f" - Page {page.number}"
    credits = attach_display_posters(request, items)
    name = genre.name.title()
    response = render(request, "movies/genre.html", {
        "list_schema": list_schema(request, name, items) if not query else None,
        "genre": genre, "page": page, "items": items, "query": query, "tmdb_credits": credits,
        "seo": metadata(request, f"{name} movies and TV series{suffix} | AVYLEN",
                        f"Browse {name} movies and series by rating, search for a title and explore similar picks on AVYLEN.",
                        path),
    })
    if query:
        response.headers["X-Robots-Tag"] = "noindex"
    return response


@never_cache
def movie_detail(request, slug):
    movie = get_object_or_404(Title.objects.prefetch_related("genres"), slug=slug, is_published=True)

    try:
        if movie.content_type == Title.ContentType.SERIES:
            similar_movies = get_similar_series(movie, limit=6)
        else:
            similar_movies = get_similar_titles(movie, limit=6)
    except Exception as exc:
        print(f"AVYLEN similar-title engine: {exc}")
        similar_movies = []

    similar_movies = related(movie, similar_movies or [])

    seasons = []
    if movie.content_type == Title.ContentType.SERIES:
        seasons = movie.seasons.prefetch_related(
            Prefetch(
                "episodes",
                queryset=Episode.objects.order_by("episode_number"),
            )
        ).order_by("season_number")

    current_rating = None
    rating_form = RatingForm()
    if request.user.is_authenticated:
        existing_rating = UserRating.objects.filter(
            user=request.user, title=movie
        ).first()
        if existing_rating:
            current_rating = existing_rating.rating
            rating_form = RatingForm(initial={"rating": str(existing_rating.rating)})

    request.insight = {"title_id": movie.pk}
    personal = attach_display_posters(request, [movie, *similar_movies])

    year = f" ({movie.release_date.year})" if movie.release_date else ""
    label = f"{movie.title}{year} | {movie.get_content_type_display()} | AVYLEN"
    summary = Truncator(movie.description.strip()).chars(155) or (
        f"Explore {movie.title}{year} on AVYLEN and discover similar titles for your watchlist."
    )
    return render(request, "movies/detail.html", {
        "seo": metadata(request, label, summary, reverse("movie_detail", args=[slug]),
                        movie.display_poster_url),
        "guides": [(key, item) for key, item in GUIDES.items() if slug in item["picks"]],
        "tmdb_credits": personal,
        "movie": movie,
        "similar_movies": similar_movies,
        "playback_available": playback_available(movie),
        "seasons": seasons,
        "current_rating": current_rating,
        "rating_form": rating_form,
    })


@login_required
@require_POST
def rate_title(request, slug):
    movie = get_object_or_404(
        Title,
        slug=slug,
        is_published=True,
    )
    form = RatingForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Please choose a valid rating from 0.5 to 5.0.")
        return redirect("movie_detail", slug=movie.slug)

    UserRating.objects.update_or_create(
        user=request.user,
        title=movie,
        defaults={"rating": form.cleaned_data["rating"]},
    )
    messages.success(request, f"Your rating for {movie.title} has been saved.")
    return redirect("movie_detail", slug=movie.slug)


@require_http_methods(["GET"])
@decorator_from_middleware(ConditionalGetMiddleware)
def search_titles(request):
    """Send a small published-title index once, keeping keystrokes local."""
    titles = Title.objects.filter(is_published=True)
    genre = request.GET.get("genre", "").strip()
    if genre:
        titles = titles.filter(genres__slug=genre)
    titles = titles.only("title", "slug", "release_date", "content_type").order_by(
        "-average_rating", "title", "pk"
    )
    return JsonResponse({"titles": [
        {
            "name": item.title,
            "type": item.content_type,
            "year": item.release_date.year if item.release_date else None,
            "url": reverse("movie_detail", args=[item.slug]),
        } for item in titles
    ]})


def search_movies(request):
    query = request.GET.get("q", "").strip()[:200]
    content_type = request.GET.get("type", "")
    genre_slug = request.GET.get("genre", "").strip()
    genres = list(published_genres())
    selected_genre = next((g for g in genres if g.slug == genre_slug), None)

    results = Title.objects.filter(is_published=True)
    if genre_slug:
        results = results.filter(genres__slug=genre_slug)
    if query:
        results = results.filter(
            Q(title__icontains=query) | Q(description__icontains=query)
            | Q(genres__name__icontains=query)
        ).distinct()
    if content_type in ["movie", "series"]:
        results = results.filter(content_type=content_type)

    page = catalogue_page(request, results)
    results = list(page)
    request.insight = {
        "searched": bool(query),
        "empty": bool(query) and not results,
        "genre": selected_genre.slug if selected_genre else "",
    }
    personal = attach_display_posters(request, results)
    return render(request, "movies/search.html", {
        "tmdb_credits": personal,
        "page": page, "results": results,
        "genres": genres,
        "selected_genre": selected_genre,
        "query": query,
        "content_type": content_type,
    })


@never_cache
@require_http_methods(["GET", "POST"])
def watch_title(request, slug):
    """Render the player for a published movie or episode."""
    title = get_object_or_404(Title, slug=slug, is_published=True)

    available = playback_available(title)
    action = request.POST.get("action") if request.method == "POST" else None
    trial = available and not commercial_mode() and request.GET.get("trial") == "vidcore"
    vidcore = trial and action == "vidcore"
    start = available and action == "play"
    api_key = settings.NEXSTREAM_API_KEY.strip()

    error = None
    embed_url = None
    seasons = []
    selected_season = None
    selected_episode = None

    if title.content_type == Title.ContentType.MOVIE:
        if not title.tmdb_id:
            error = "A TMDB movie ID is not available for this title."
        elif start:
            query = urlencode({"apikey": api_key})
            embed_url = (
                f"https://api.codespecters.com/embed/movie/"
                f"{title.tmdb_id}?{query}"
            )

    else:
        seasons = list(
            title.seasons.prefetch_related("episodes").order_by("season_number")
        )

        if not seasons:
            error = "Season and episode information is not available yet."
        elif not title.tmdb_id:
            error = "A TMDB series ID is not available for this title."
        else:
            populated = [s for s in seasons if s.episodes.all()]
            default = next((s for s in populated if s.season_number > 0),
                           populated[0] if populated else seasons[0])
            try:
                season_number = int(request.GET.get(
                    "season", default.season_number
                ))
                selected_season = next(
                    (s for s in seasons if s.season_number == season_number),
                    None,
                )
            except (TypeError, ValueError):
                selected_season = None

            if selected_season is None:
                error = "The selected season does not exist."
            else:
                episodes = list(selected_season.episodes.all())

                if not episodes:
                    error = "No episodes are available in this season."
                else:
                    try:
                        episode_number = int(request.GET.get(
                            "episode", episodes[0].episode_number
                        ))
                        selected_episode = next(
                            (e for e in episodes
                             if e.episode_number == episode_number),
                            None,
                        )
                    except (TypeError, ValueError):
                        selected_episode = None

                    if selected_episode is None:
                        error = "The selected episode does not exist."

        if not error and start:
            query = urlencode({"apikey": api_key})
            embed_url = (
                f"https://api.codespecters.com/embed/tv/"
                f"{title.tmdb_id}/{selected_season.season_number}/"
                f"{selected_episode.episode_number}?{query}"
            )

    if vidcore and not error:
        if title.content_type == Title.ContentType.MOVIE:
            path = f"movie/{title.tmdb_id}"
        else:
            path = f"tv/{title.tmdb_id}/{selected_season.season_number}/{selected_episode.episode_number}"
        embed_url = f"https://vidcore.org/embed/{path}"

    if not available and not error:
        error = "Playback is currently unavailable for this title."

    remembered = False
    if embed_url:
        if request.user.is_authenticated and request.POST.get("remember") == "yes":
            HistoryEntry.objects.update_or_create(
                user=request.user, title=title, episode=selected_episode,
                defaults={"opened_at": timezone.now()},
            )
            remembered = True
        request.insight = {
            "title_id": title.pk,
            "provider": "VidCore" if vidcore else "NexStream",
            "season": selected_season.season_number if selected_season else None,
            "episode": selected_episode.episode_number if selected_episode else None,
        }
    return render(request, "movies/watch.html", {
        "movie": title,
        "seasons": seasons,
        "selected_season": selected_season,
        "selected_episode": selected_episode,
        "remembered": remembered,
        "following": next_episode(selected_episode) if selected_episode and available else None,
        "embed_url": embed_url,
        "vidcore_trial": trial,
        "vidcore_active": vidcore,
        "playback_error": error,
    })
