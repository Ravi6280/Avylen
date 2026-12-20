from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from movies.forms import RatingForm
from movies.models import Genre, Title, UserRating


User = get_user_model()


class MovieViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="movieuser",
            password="TestPassword123!"
        )

        self.genre = Genre.objects.create(
            name="Action",
            slug="action"
        )

        self.movie = Title.objects.create(
            title="Test Movie",
            slug="test-movie",
            content_type="movie",
            description="A test movie",
            is_published=True,
        )
        self.movie.genres.add(self.genre)

        self.series = Title.objects.create(
            title="Test Series",
            slug="test-series",
            content_type="series",
            description="A test series",
            is_published=True,
        )

        self.unpublished = Title.objects.create(
            title="Hidden Movie",
            slug="hidden-movie",
            content_type="movie",
            is_published=False,
        )

    def test_homepage_loads(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test Movie")

    def test_homepage_separates_movies_and_series(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertIn(self.movie, response.context["trending_movies"])
        self.assertIn(self.series, response.context["popular_series"])

    def test_series_recommendations_hidden_with_only_one_series(self):
        self.client.login(username="movieuser", password="TestPassword123!")
        response = self.client.get(reverse("home"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["series_count"], 1)
        self.assertNotContains(response, 'id="series-for-you"')

    def test_series_recommendations_appear_with_two_series(self):
        Title.objects.create(
            title="Second Test Series",
            slug="second-test-series",
            content_type="series",
            description="Another test series",
            is_published=True,
        )
        self.client.login(username="movieuser", password="TestPassword123!")
        response = self.client.get(reverse("home"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["series_count"], 2)
        self.assertContains(response, 'id="series-for-you"')

    def test_mood_links_only_published_genres(self):
        self.unpublished.genres.create(name="Hidden", slug="hidden")
        response = self.client.get(reverse("home"))
        self.assertContains(response, reverse("search_movies") + "?genre=action")
        self.assertNotContains(response, "?genre=hidden")

    def test_mood_filters_and_keyword_search(self):
        self.unpublished.genres.add(self.genre)
        url = reverse("search_movies")
        response = self.client.get(url, {"genre": "action"})
        self.assertEqual(response.context["results"], [self.movie])
        self.assertContains(response, 'value="action" selected')
        self.series.genres.add(self.genre)
        self.movie.genres.create(name="Adventure", slug="adventure")
        for filters, expected in [
            ({"genre": "action", "type": "series"}, [self.series]),
            ({"genre": "action", "q": "movie"}, [self.movie]),
            ({"genre": "adventure", "q": "Action"}, [self.movie]),
            ({"genre": "unknown"}, []),
        ]:
            with self.subTest(filters=filters):
                self.assertEqual(self.client.get(url, filters).context["results"], expected)

    def test_search_finds_movie(self):
        response = self.client.get(
            reverse("search_movies"),
            {"q": "Test Movie"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Test Movie")

    def test_search_filters_movies(self):
        response = self.client.get(
            reverse("search_movies"),
            {"type": "movie"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(self.movie, response.context["results"])
        self.assertNotIn(self.series, response.context["results"])

    def test_search_filters_series(self):
        response = self.client.get(
            reverse("search_movies"),
            {"type": "series"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(self.series, response.context["results"])
        self.assertNotIn(self.movie, response.context["results"])

    def test_unpublished_title_not_in_search(self):
        response = self.client.get(
            reverse("search_movies"),
            {"q": "Hidden Movie"}
        )
        self.assertNotIn(
            self.unpublished,
            response.context["results"]
        )

    @patch("movies.views.get_similar_titles", return_value=[])
    def test_movie_detail_loads(self, mock_similar):
        response = self.client.get(
            reverse("movie_detail", kwargs={"slug": self.movie.slug})
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["movie"], self.movie)

    @patch("movies.views.get_similar_series", return_value=[])
    def test_series_detail_loads(self, mock_similar):
        response = self.client.get(
            reverse("movie_detail", kwargs={"slug": self.series.slug})
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["movie"], self.series)
        self.assertEqual(response.context["seasons"].count(),0)

    def test_unpublished_detail_returns_404(self):
        response = self.client.get(
            reverse("movie_detail", kwargs={"slug": self.unpublished.slug})
        )
        self.assertEqual(response.status_code, 404)

    def test_rating_requires_login(self):
        response = self.client.post(
            reverse("rate_title", kwargs={"slug": self.movie.slug}),
            {"rating": "4.5"}
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(UserRating.objects.filter(title=self.movie).exists())

    def test_rating_requires_post(self):
        self.client.login(username="movieuser", password="TestPassword123!")
        response = self.client.get(
            reverse("rate_title", kwargs={"slug": self.movie.slug})
        )
        self.assertEqual(response.status_code, 405)

    def test_user_can_rate_movie(self):
        self.client.login(username="movieuser", password="TestPassword123!")
        response = self.client.post(
            reverse("rate_title", kwargs={"slug": self.movie.slug}),
            {"rating": "4.5"}
        )
        self.assertEqual(response.status_code, 302)
        rating = UserRating.objects.get(
            user=self.user,
            title=self.movie
        )
        self.assertEqual(rating.rating, Decimal("4.5"))

    def test_rating_updates_existing_rating(self):
        UserRating.objects.create(
            user=self.user,
            title=self.movie,
            rating=Decimal("3.0")
        )
        self.client.login(username="movieuser", password="TestPassword123!")
        self.client.post(
            reverse("rate_title", kwargs={"slug": self.movie.slug}),
            {"rating": "5.0"}
        )
        self.assertEqual(
            UserRating.objects.get(
                user=self.user,
                title=self.movie
            ).rating,
            Decimal("5.0")
        )

    def test_user_can_rate_series(self):
        self.client.login(username="movieuser", password="TestPassword123!")
        response = self.client.post(
            reverse("rate_title", kwargs={"slug": self.series.slug}),
            {"rating": "4.0"}
        )

        self.assertEqual(response.status_code, 302)
        rating = UserRating.objects.get(
            user=self.user,
            title=self.series,
        )
        self.assertEqual(rating.rating, Decimal("4.0"))


class RatingFormTests(TestCase):
    def test_accepts_valid_half_star_rating(self):
        form = RatingForm({"rating": "4.5"})
        self.assertTrue(form.is_valid())

    def test_rejects_rating_below_minimum(self):
        form = RatingForm({"rating": "0.0"})
        self.assertFalse(form.is_valid())

    def test_rejects_rating_above_maximum(self):
        form = RatingForm({"rating": "5.5"})
        self.assertFalse(form.is_valid())

    def test_rejects_non_half_star_increment(self):
        form = RatingForm({"rating": "4.2"})
        self.assertFalse(form.is_valid())
