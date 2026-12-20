from movies.services.trakt import TraktClient, TraktAPIError

movies = [
    ("Dune: Part Two", 2024),
    ("Fight Club", 1999),
    ("Gladiator", 2000),
    ("GoodFellas", 1990),
    ("Parasite", 2019),
    ("Pulp Fiction", 1994),
    ("Schindler's List", 1993),
    ("Se7en", 1995),
    ("Spider-Man: Across the Spider-Verse", 2023),
    ("The Dark Knight Rises", 2012),
    ("The Green Mile", 1999),
    ("The Lord of the Rings: The Fellowship of the Ring", 2001),
    ("The Lord of the Rings: The Return of the King", 2003),
    ("Whiplash", 2014),
]

client = TraktClient()

for name, expected_year in movies:
    print(f"\n{'=' * 75}")
    print(f"SEARCH: {name} ({expected_year})")

    try:
        results = client.search(name, media_type="movie", limit=5)

        if not results:
            print("NO RESULTS")
            continue

        for item in results:
            movie = item.get("movie") or {}
            ids = movie.get("ids") or {}

            print(
                f"Title: {movie.get('title')} | "
                f"Year: {movie.get('year')} | "
                f"Trakt: {ids.get('trakt')} | "
                f"TMDB: {ids.get('tmdb')} | "
                f"IMDb: {ids.get('imdb')}"
            )

    except (TraktAPIError, ValueError) as exc:
        print(f"SEARCH ERROR: {exc}")

print("\nSEARCH COMPLETE — no database records were changed.")
