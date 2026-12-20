
from django.db import transaction
from movies.models import Title
from django.utils.text import slugify

MOVIES = [
    ("Avatar", 19995),
    ("Inception", 27205),
    ("The Dark Knight", 155),
    ("Interstellar", 157336),
    ("The Avengers", 24428),
    ("Titanic", 597),
    ("Iron Man", 1726),
    ("The Matrix", 603),
    ("The Shawshank Redemption", 278),
    ("Forrest Gump", 13),
]

print("\nAVYLEN - MOVIE CATALOGUE IMPORT")
print("=" * 60)

created = 0
updated = 0
skipped = 0

with transaction.atomic():
    for movie_title, tmdb_id in MOVIES:
        movie_slug = slugify(movie_title)

        # Check whether this TMDB ID already exists
        existing = Title.objects.filter(tmdb_id=tmdb_id).first()

        if existing:
            if existing.content_type != "movie":
                print(f"SKIPPED: {movie_title} - ID belongs to a series")
                skipped += 1
                continue

            existing.is_published = True
            existing.save(update_fields=["is_published"])

            print(f"EXISTS: {existing.title} | TMDB: {tmdb_id}")
            skipped += 1
            continue

        # Check whether a title with this slug already exists
        existing = Title.objects.filter(slug=movie_slug).first()

        if existing:
            if existing.content_type != "movie":
                print(f"SKIPPED: {movie_title} - slug belongs to a series")
                skipped += 1
                continue

            existing.tmdb_id = tmdb_id
            existing.is_published = True
            existing.save(update_fields=["tmdb_id", "is_published"])

            print(f"UPDATED: {movie_title} | TMDB: {tmdb_id}")
            updated += 1
            continue

        # Create a new movie
        Title.objects.create(
            title=movie_title,
            slug=movie_slug,
            content_type="movie",
            tmdb_id=tmdb_id,
            is_published=True,
            is_featured=False,
        )

        print(f"CREATED: {movie_title} | TMDB: {tmdb_id}")
        created += 1

print("=" * 60)
print("IMPORT COMPLETED")
print("Created:", created)
print("Updated:", updated)
print("Already existed / skipped:", skipped)
print(
    "Total published mapped movies:",
    Title.objects.filter(
        content_type="movie",
        is_published=True,
        tmdb_id__isnull=False
    ).count()
)
