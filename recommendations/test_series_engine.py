from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase

from movies.models import ContentTag, Genre, Title, UserRating, WatchlistItem
from recommendations.series_engine import (
    _series_features,
    get_series_recommendations,
    get_similar_series,
)

User = get_user_model()


class SeriesRecommendationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="seriesuser",
            password="TestPassword123!",
        )

        self.action = Genre.objects.create(
            name="Action",
            slug="action",
        )
        self.comedy = Genre.objects.create(
            name="Comedy",
            slug="comedy",
        )

        self.series_a = self.make_series(
            "Action Heroes",
            "action-heroes",
            "Action heroes defending the world",
            self.action,
        )
        self.series_b = self.make_series(
            "The Action Squad",
            "action-squad",
            "Action heroes fighting dangerous enemies",
            self.action,
        )
        self.series_c = self.make_series(
            "Funny Neighbours",
            "funny-neighbours",
            "A comedy about neighbours and friendship",
            self.comedy,
        )

    def make_series(self, title, slug, description, genre):
        series = Title.objects.create(
            title=title,
            slug=slug,
            content_type=Title.ContentType.SERIES,
            description=description,
            average_rating=Decimal("4.0"),
            is_published=True,
        )
        series.genres.add(genre)
        return series

    def test_anonymous_user_gets_published_series(self):
        results = get_series_recommendations(None, limit=12)

        self.assertTrue(results)
        self.assertTrue(
            all(item.is_published for item in results)
        )
        self.assertTrue(
            all(item.content_type == Title.ContentType.SERIES
                for item in results)
        )

    def test_user_without_activity_gets_popular_series(self):
        results = get_series_recommendations(self.user, limit=12)

        self.assertEqual(len(results), 3)

    def test_zero_limit_returns_empty_list(self):
        self.assertEqual(
            get_series_recommendations(self.user, limit=0),
            [],
        )

    def test_rated_series_is_excluded(self):
        UserRating.objects.create(
            user=self.user,
            title=self.series_a,
            rating=Decimal("5.0"),
        )

        results = get_series_recommendations(self.user)

        self.assertNotIn(self.series_a, results)

    def test_watchlisted_series_is_excluded(self):
        WatchlistItem.objects.create(
            user=self.user,
            title=self.series_a,
        )

        results = get_series_recommendations(self.user)

        self.assertNotIn(self.series_a, results)

    def test_features_reuse_prefetched_genres_and_tags(self):
        self.series_a.tags.add(ContentTag.objects.create(name="Rescue", slug="rescue"))
        titles = list(Title.objects.prefetch_related("genres", "tags"))
        with self.assertNumQueries(0):
            features = {item.pk: _series_features(item) for item in titles}
        self.assertIn("Action Rescue", features[self.series_a.pk])

    def test_similar_series_query_count_is_constant(self):
        for size in (3, 4):
            if size == 4:
                self.make_series("Extra", "extra", "Unrelated", self.comedy)
            with self.subTest(size=size), self.assertNumQueries(5):
                results = get_similar_series(self.series_a, limit=2)
            self.assertEqual(results[0], self.series_b)

    def test_similar_series_returns_series(self):
        results = get_similar_series(self.series_a, limit=2)

        self.assertTrue(results)
        self.assertNotIn(self.series_a, results)
        self.assertIn(self.series_b, results)
        self.assertTrue(
            all(item.content_type == Title.ContentType.SERIES
                for item in results)
        )

    def test_similar_series_rejects_movie(self):
        movie = Title.objects.create(
            title="Test Movie",
            slug="series-test-movie",
            content_type=Title.ContentType.MOVIE,
            is_published=True,
        )

        self.assertEqual(get_similar_series(movie), [])

    def test_similar_series_zero_limit_returns_empty(self):
        self.assertEqual(
            get_similar_series(self.series_a, limit=0),
            [],
        )
