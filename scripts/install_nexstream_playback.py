from pathlib import Path
from datetime import datetime
import shutil

root = Path.cwd()
stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

def backup(path):
    p = root / path
    shutil.copy2(p, p.with_name(p.name + ".backup_" + stamp))

for path in [
    "movies/views.py",
    "movies/urls.py",
    "templates/movies/detail.html",
]:
    backup(path)

# 1. Add imports and playback view.
views_path = root / "movies/views.py"
views = views_path.read_text(encoding="utf-8")

if "def watch_title(request, slug):" not in views:
    views = views.replace(
        "from django.contrib import messages",
        "import os\nfrom urllib.parse import urlencode\n\n"
        "from django.conf import settings\n"
        "from django.contrib import messages",
        1,
    )

    views += '''

def watch_title(request, slug):
    """Render the NexStream player for a published movie or episode."""
    title = get_object_or_404(Title, slug=slug, is_published=True)

    enabled = os.getenv("NEXSTREAM_ENABLED", "False").lower() in (
        "1", "true", "yes", "on"
    )
    api_key = os.getenv("NEXSTREAM_API_KEY", "").strip()

    error = None
    embed_url = None
    seasons = []
    selected_season = None
    selected_episode = None

    if title.content_type == Title.ContentType.MOVIE:
        if not title.tmdb_id:
            error = "A TMDB movie ID is not available for this title."
        elif enabled and api_key:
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
            try:
                season_number = int(request.GET.get(
                    "season", seasons[0].season_number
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

        if not error and enabled and api_key:
            query = urlencode({"apikey": api_key})
            embed_url = (
                f"https://api.codespecters.com/embed/tv/"
                f"{title.tmdb_id}/{selected_season.season_number}/"
                f"{selected_episode.episode_number}?{query}"
            )

    if not enabled:
        error = "Playback is currently disabled. Please try again later."
    elif not api_key:
        error = "The playback provider is not configured."

    return render(request, "movies/watch.html", {
        "movie": title,
        "seasons": seasons,
        "selected_season": selected_season,
        "selected_episode": selected_episode,
        "embed_url": embed_url,
        "playback_error": error,
    })
'''

    views_path.write_text(views, encoding="utf-8")

# 2. Register playback route.
urls_path = root / "movies/urls.py"
urls = urls_path.read_text(encoding="utf-8")

route = '    path("watch/<slug:slug>/", views.watch_title, name="watch_title"),'

if route not in urls:
    urls = urls.replace(
        '    path("title/<slug:slug>/", views.movie_detail, name="movie_detail"),',
        '    path("title/<slug:slug>/", views.movie_detail, name="movie_detail"),\n'
        + route,
        1,
    )
    urls_path.write_text(urls, encoding="utf-8")

# 3. Add Watch Now to movie detail pages.
detail_path = root / "templates/movies/detail.html"
detail = detail_path.read_text(encoding="utf-8")

needle = '''                <div class="detail-actions">
                    {% if movie.trailer_youtube_id %}'''

replacement = '''                <div class="detail-actions">
                    {% if movie.content_type == "movie" %}
                    <a class="btn-primary" href="{% url 'watch_title' movie.slug %}">Watch Now</a>
                    {% endif %}
                    {% if movie.trailer_youtube_id %}'''

if needle in detail and "url 'watch_title' movie.slug" not in detail:
    detail = detail.replace(needle, replacement, 1)

# Add a Play Episode link to each episode card.
needle = '''                        <div class="episode-info">
                            <h4>{{ episode.title }}</h4>'''

replacement = '''                        <div class="episode-info">
                            <h4>{{ episode.title }}</h4>
                            <a class="btn-primary episode-play-button"
                               href="{% url 'watch_title' movie.slug %}?season={{ season.season_number }}&episode={{ episode.episode_number }}">
                                Play Episode
                            </a>'''

if needle in detail and "episode-play-button" not in detail:
    detail = detail.replace(needle, replacement, 1)

detail_path.write_text(detail, encoding="utf-8")

# 4. Create dedicated player template.
watch_template = root / "templates/movies/watch.html"
watch_template.write_text('''{% load static %}
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="theme-color" content="#08090c">
    <title>Watching {{ movie.title }} | AVYLEN</title>
    <link rel="stylesheet" href="{% static 'css/style.css' %}">
    <style>
        .watch-page { max-width: 1400px; margin: 0 auto; padding: 28px 4%; }
        .watch-header { display:flex; justify-content:space-between; align-items:center; gap:16px; margin-bottom:22px; flex-wrap:wrap; }
        .watch-header h1 { margin:5px 0; }
        .watch-player { width:100%; aspect-ratio:16/9; background:#000; border-radius:14px; overflow:hidden; border:1px solid rgba(255,255,255,.12); }
        .watch-player iframe { width:100%; height:100%; border:0; display:block; }
        .watch-error { padding:24px; background:#24191b; border:1px solid #704047; border-radius:12px; }
        .episode-picker { display:flex; flex-wrap:wrap; gap:10px; margin:22px 0; }
        .episode-picker a { padding:10px 14px; border:1px solid rgba(255,255,255,.18); border-radius:8px; text-decoration:none; }
        .episode-picker a.active { background:#00b4d8; color:#061014; }
        .watch-back { display:inline-block; margin-top:20px; }
        @media(max-width:600px) {
            .watch-page { padding:18px 4%; }
            .watch-player { border-radius:8px; }
        }
    </style>
</head>
<body>
<header class="navbar">
    <a href="/" class="logo">AVYLEN<span>.</span></a>
    <nav aria-label="Main navigation">
        <a href="/">Home</a>
        <a href="{% url 'movie_detail' movie.slug %}">Details</a>
    </nav>
</header>

<main class="watch-page">
    <div class="watch-header">
        <div>
            <span class="eyebrow">AVYLEN PLAYER</span>
            <h1>{{ movie.title }}</h1>
            {% if selected_season and selected_episode %}
                <p>Season {{ selected_season.season_number }} · Episode {{ selected_episode.episode_number }} — {{ selected_episode.title }}</p>
            {% endif %}
        </div>
        <a class="btn-secondary" href="{% url 'movie_detail' movie.slug %}">Back to details</a>
    </div>

    {% if playback_error %}
        <div class="watch-error" role="alert">
            <h2>Playback unavailable</h2>
            <p>{{ playback_error }}</p>
        </div>
    {% elif embed_url %}
        <div class="watch-player">
            <iframe
                src="{{ embed_url }}"
                title="NexStream player for {{ movie.title }}"
                allow="autoplay; fullscreen; picture-in-picture"
                allowfullscreen
                referrerpolicy="strict-origin-when-cross-origin">
            </iframe>
        </div>
    {% endif %}

    {% if movie.content_type == "series" and seasons %}
        <section class="content-section">
            <h2>Choose an episode</h2>
            {% for season in seasons %}
                <h3>{% if season.name %}{{ season.name }}{% else %}Season {{ season.season_number }}{% endif %}</h3>
                <div class="episode-picker">
                    {% for episode in season.episodes.all %}
                        <a
                            class="{% if selected_season.id == season.id and selected_episode.id == episode.id %}active{% endif %}"
                            href="{% url 'watch_title' movie.slug %}?season={{ season.season_number }}&episode={{ episode.episode_number }}">
                            Episode {{ episode.episode_number }}
                        </a>
                    {% empty %}
                        <p>No episodes available.</p>
                    {% endfor %}
                </div>
            {% endfor %}
        </section>
    {% endif %}

    <a class="watch-back" href="{% url 'movie_detail' movie.slug %}">← Back to {{ movie.title }}</a>
</main>
</body>
</html>
''', encoding="utf-8")

print("Playback integration files created.")
print("Backups saved with suffix:", ".backup_" + stamp)
