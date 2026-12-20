from collections import Counter
from movies.models import Title, Genre, ArtworkAsset, MetadataSource, ExternalTitleID

titles = Title.objects.all().prefetch_related("genres").order_by("content_type", "title")
published = titles.filter(is_published=True)

print("\n" + "=" * 76)
print("AVYLEN PRODUCT COMPLETION REPORT")
print("=" * 76)

print(f"\nTOTAL TITLES: {titles.count()} | PUBLISHED: {published.count()} | UNPUBLISHED: {titles.filter(is_published=False).count()}")
print("CONTENT TYPES:", dict(Counter(titles.values_list("content_type", flat=True))))
print(f"GENRES: {Genre.objects.count()} | EXTERNAL IDs: {ExternalTitleID.objects.count()}")
print(f"METADATA SOURCE RECORDS: {MetadataSource.objects.count()}")

fields = [
    "description", "release_date", "original_language", "origin_country",
    "age_certification", "status", "poster_url", "backdrop_url",
    "trailer_youtube_id"
]

print("\n" + "-" * 76)
print("PUBLISHED CATALOGUE — FIELD COVERAGE")
print("-" * 76)

for field in fields:
    missing = sum(
        1 for t in published
        if not getattr(t, field)
    )
    total = published.count()
    print(f"{field:24} missing: {missing:3}/{total:3}  filled: {total-missing:3}/{total:3}")

print("\n" + "-" * 76)
print("PUBLISHED TITLES — REVIEW")
print("-" * 76)

for t in published:
    genres = ", ".join(t.genres.values_list("name", flat=True))
    ext = list(t.external_ids.values_list("provider", "external_id"))
    sources = list(t.metadata_sources.values_list("provider", flat=True).distinct())
    seasons = t.seasons.count() if t.content_type == "series" else "-"
    episodes = sum(s.episodes.count() for s in t.seasons.all()) if t.content_type == "series" else "-"
    missing = [f for f in fields if not getattr(t, f)]

    print(f"\n[{t.content_type.upper()}] {t.title} | slug={t.slug}")
    print(f"  Release: {t.release_date} | Rating: {t.average_rating} | Featured: {t.is_featured}")
    print(f"  Genres: {genres or 'NONE'}")
    print(f"  TMDB ID: {t.tmdb_id} | External IDs: {ext or 'NONE'}")
    print(f"  Metadata providers: {sources or 'NONE'}")
    print(f"  Seasons: {seasons} | Episodes: {episodes}")
    print(f"  Missing fields: {', '.join(missing) if missing else 'NONE'}")

print("\n" + "-" * 76)
print("UNPUBLISHED TITLES")
print("-" * 76)
for t in titles.filter(is_published=False):
    print(f"[{t.content_type}] {t.title} | TMDB={t.tmdb_id} | release={t.release_date}")

print("\n" + "-" * 76)
print("ARTWORK RIGHTS STATUS")
print("-" * 76)

artworks = ArtworkAsset.objects.select_related("title")
print("Total artwork records:", artworks.count())
print("Approved:", artworks.filter(status="approved").count())
print("Commercial permission marked true:", artworks.filter(commercial_use_allowed=True).count())
print("Verified:", artworks.filter(verified_at__isnull=False).count())
print("Actually eligible for display:", artworks.filter(
    status="approved",
    commercial_use_allowed=True,
    verified_at__isnull=False
).count())

for a in artworks:
    print(
        f"{a.title.title} | {a.asset_type} | {a.source_name} | "
        f"licence={a.licence_name or 'MISSING'} | "
        f"commercial={a.commercial_use_allowed} | status={a.status} | "
        f"verified={bool(a.verified_at)}"
    )

print("\n" + "-" * 76)
print("METADATA PROVENANCE")
print("-" * 76)
print("By provider:", dict(Counter(MetadataSource.objects.values_list("provider", flat=True))))
print("By field:", dict(Counter(MetadataSource.objects.values_list("field_name", flat=True))))

print("\nREPORT COMPLETE — NO DATABASE CHANGES MADE")
