from django.db import transaction
from movies.models import Title, Genre

test_slugs = [
    "a-test-movie",
    "the-silent-signal",
    "parallel-worlds",
]

with transaction.atomic():
    found = list(Title.objects.filter(slug__in=test_slugs))
    found_slugs = {t.slug for t in found}

    if found_slugs != set(test_slugs):
        raise RuntimeError(
            f"Safety check failed. Expected {test_slugs}; found {sorted(found_slugs)}"
        )

    for title in found:
        title.is_published = False
        title.is_featured = False
        title.save(update_fields=["is_published", "is_featured"])
        print(f"UNPUBLISHED: {title.title}")

    genre_names = {
        "comedy": "Comedy",
        "romance": "Romance",
        "crime": "Crime",
        "superhero": "Superhero",
    }

    for old_name, new_name in genre_names.items():
        genre = Genre.objects.filter(name__iexact=old_name).first()
        if genre and genre.name != new_name:
            genre.name = new_name
            genre.save(update_fields=["name"])
            print(f"GENRE NORMALIZED: {old_name} -> {new_name}")

print("\nSAFE CLEANUP COMPLETE")
print("Published titles:", Title.objects.filter(is_published=True).count())
print("Unpublished titles:", Title.objects.filter(is_published=False).count())