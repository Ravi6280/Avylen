
from django.contrib.auth import get_user_model
from django.db import transaction

from movies.models import Title, UserRating
from recommendations.ml_engine import get_personalized_recommendations

User = get_user_model()

with transaction.atomic():

    # Required movies from the AVYLEN catalogue
    required_ids = [27205, 157336, 155, 597, 19995, 24428]

    titles = {
        movie.tmdb_id: movie
        for movie in Title.objects.filter(
            tmdb_id__in=required_ids,
            content_type="movie",
            is_published=True
        )
    }

    missing = set(required_ids) - set(titles)

    if missing:
        raise ValueError(f"Missing movie IDs in catalogue: {missing}")

    # Create temporary test users
    user_a = User.objects.create_user(username="avylen_test_a")
    user_b = User.objects.create_user(username="avylen_test_b")
    cold_user = User.objects.create_user(username="avylen_test_cold")

    # Different rating preferences
    ratings_a = {
        27205: 5.0,    # Inception
        157336: 5.0,   # Interstellar
        155: 4.5       # The Dark Knight
    }

    ratings_b = {
        597: 5.0,      # Titanic
        19995: 5.0,    # Avatar
        24428: 4.5     # The Avengers
    }

    # Save temporary ratings
    for movie_id, rating in ratings_a.items():
        UserRating.objects.create(
            user=user_a,
            title=titles[movie_id],
            rating=rating
        )

    for movie_id, rating in ratings_b.items():
        UserRating.objects.create(
            user=user_b,
            title=titles[movie_id],
            rating=rating
        )

    # Generate recommendations
    recs_a = get_personalized_recommendations(user_a, limit=10)
    recs_b = get_personalized_recommendations(user_b, limit=10)
    recs_cold = get_personalized_recommendations(cold_user, limit=10)

    ids_a = {movie.tmdb_id for movie in recs_a}
    ids_b = {movie.tmdb_id for movie in recs_b}

    print("\n========== USER A ==========")
    for movie in recs_a:
        print(movie.title, "| TMDB:", movie.tmdb_id)

    print("\n========== USER B ==========")
    for movie in recs_b:
        print(movie.title, "| TMDB:", movie.tmdb_id)

    print("\n========== VALIDATION ==========")
    print("User A recommendation count:", len(recs_a))
    print("User B recommendation count:", len(recs_b))
    print("Different recommendation sets:", ids_a != ids_b)
    print(
        "User A rated movies excluded:",
        not bool(ids_a & set(ratings_a))
    )
    print(
        "User B rated movies excluded:",
        not bool(ids_b & set(ratings_b))
    )
    print("Cold-start recommendation count:", len(recs_cold))

    # Roll back all temporary users and ratings
    transaction.set_rollback(True)

print("\nTemporary test data rolled back successfully.")
