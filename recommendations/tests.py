from django.contrib.auth import get_user_model
from django.test import TestCase

from movies.models import Title, UserRating
from recommendations.ml_engine import (
    _ordered_published_titles,
    get_personalized_recommendations,
)

User = get_user_model()


class RecommendationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="recommenduser",
            password="TestPassword123!"
        )

        self.movie1 = Title.objects.create(
            title="Recommended Movie One",
            slug="recommended-movie-one",
            content_type="movie",
            tmdb_id=101,
            is_published=True,
        )

        self.movie2 = Title.objects.create(
            title="Recommended Movie Two",
            slug="recommended-movie-two",
            content_type="movie",
            tmdb_id=102,
            is_published=True,
        )

        self.series = Title.objects.create(
            title="Recommendation Series",
            slug="recommendation-series",
            content_type="series",
            is_published=True,
        )

        self.unpublished = Title.objects.create(
            title="Unpublished Recommendation",
            slug="unpublished-recommendation",
            content_type="movie",
            tmdb_id=103,
            is_published=False,
        )

    def test_anonymous_user_gets_no_personalized_recommendations(self):
        result = get_personalized_recommendations(None)
        self.assertEqual(result, [])

    def test_user_without_ratings_gets_no_recommendations(self):
        result = get_personalized_recommendations(self.user)
        self.assertEqual(result, [])

    def test_ordered_titles_returns_only_published_movies(self):
        result = _ordered_published_titles(
            [102, 101, 103],
            limit=10
        )

        self.assertEqual(
            list(result),
            [self.movie2, self.movie1]
        )
        self.assertNotIn(self.unpublished, result)
        self.assertNotIn(self.series, result)

    def test_ordered_titles_excludes_current_title(self):
        result = _ordered_published_titles(
            [101, 102],
            limit=10,
            exclude_title_id=self.movie1.id
        )

        self.assertEqual(list(result), [self.movie2])

    def test_ordered_titles_respects_limit(self):
        result = _ordered_published_titles(
            [101, 102],
            limit=1
        )

        self.assertEqual(list(result), [self.movie1])

    def test_ordered_titles_handles_empty_ids(self):
        self.assertEqual(_ordered_published_titles([], limit=10), [])

    def test_movie_rating_is_stored_for_recommendation_input(self):
        UserRating.objects.create(
            user=self.user,
            title=self.movie1,
            rating=4.5
        )

        self.assertTrue(
            UserRating.objects.filter(
                user=self.user,
                title__content_type="movie"
            ).exists()
        )
