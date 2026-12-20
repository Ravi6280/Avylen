from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.contrib.auth.models import AnonymousUser

from movies.models import Title, UserRating
from recommendations.ml_engine import (
    get_personalized_recommendations,
    load_recommendation_artifacts,
)

User = get_user_model()


class MovieMLIntegrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.artifacts = load_recommendation_artifacts()

        # Select genuine movie IDs supported by both trained models.
        cls.model_ids = [
            int(movie_id)
            for movie_id in cls.artifacts["common_ids"][:8]
        ]

        if len(cls.model_ids) < 5:
            raise AssertionError(
                "Not enough common movie IDs for integration testing."
            )

        cls.user = User.objects.create_user(
            username="mltestuser",
            password="TestPassword123!",
        )

        cls.titles = []

        for index, tmdb_id in enumerate(cls.model_ids):
            title = Title.objects.create(
                title=f"ML Integration Movie {index + 1}",
                slug=f"ml-integration-movie-{index + 1}",
                content_type=Title.ContentType.MOVIE,
                tmdb_id=tmdb_id,
                description="Temporary ML integration test movie.",
                is_published=True,
            )
            cls.titles.append(title)

    def test_anonymous_user_gets_no_personalized_recommendations(self):
        results = get_personalized_recommendations(
            AnonymousUser(),
            limit=5,
        )
        self.assertEqual(results, [])

    def test_user_without_ratings_gets_no_personalized_recommendations(self):
        results = get_personalized_recommendations(
            self.user,
            limit=5,
        )
        self.assertEqual(results, [])

    def test_real_ml_model_generates_recommendations(self):
        # Three genuine model-supported ratings.
        for title, rating in zip(
            self.titles[:3],
            [Decimal("5.0"), Decimal("4.5"), Decimal("4.0")],
        ):
            UserRating.objects.create(
                user=self.user,
                title=title,
                rating=rating,
            )

        results = get_personalized_recommendations(
            self.user,
            limit=5,
        )

        self.assertTrue(
            results,
            "The trained ML model returned no recommendations.",
        )

        self.assertLessEqual(len(results), 5)

        for result in results:
            self.assertTrue(result.is_published)
            self.assertEqual(
                result.content_type,
                Title.ContentType.MOVIE,
            )
            self.assertNotIn(result, self.titles[:3])

        print("\nACTUAL ML RECOMMENDATIONS:")
        for result in results:
            print(f"- {result.title} | TMDB ID: {result.tmdb_id}")

    def test_unpublished_movies_are_never_recommended(self):
        for title in self.titles[:3]:
            UserRating.objects.create(
                user=self.user,
                title=title,
                rating=Decimal("4.5"),
            )

        unpublished = self.titles[3]
        unpublished.is_published = False
        unpublished.save(update_fields=["is_published"])

        results = get_personalized_recommendations(
            self.user,
            limit=8,
        )

        self.assertNotIn(unpublished, results)
        self.assertTrue(
            all(item.is_published for item in results)
        )

    def test_unknown_tmdb_id_is_ignored(self):
        unknown_title = Title.objects.create(
            title="Unknown Model Movie",
            slug="unknown-model-movie",
            content_type=Title.ContentType.MOVIE,
            tmdb_id=999999999,
            is_published=True,
        )

        UserRating.objects.create(
            user=self.user,
            title=unknown_title,
            rating=Decimal("5.0"),
        )

        results = get_personalized_recommendations(
            self.user,
            limit=5,
        )

        self.assertEqual(results, [])


