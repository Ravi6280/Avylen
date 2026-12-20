from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from movies.models import Title, WatchlistItem

User = get_user_model()


class WatchlistTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="watchuser",
            password="TestPassword123!"
        )

        self.other_user = User.objects.create_user(
            username="otheruser",
            password="TestPassword123!"
        )

        self.movie = Title.objects.create(
            title="Watchlist Movie",
            slug="watchlist-movie",
            content_type="movie",
            is_published=True,
        )

        self.unpublished = Title.objects.create(
            title="Hidden Watchlist Movie",
            slug="hidden-watchlist-movie",
            content_type="movie",
            is_published=False,
        )

    def test_watchlist_requires_login(self):
        response = self.client.get(reverse("my_watchlist"))
        self.assertEqual(response.status_code, 302)

    def test_user_can_open_watchlist(self):
        self.client.login(
            username="watchuser",
            password="TestPassword123!"
        )
        response = self.client.get(reverse("my_watchlist"))
        self.assertEqual(response.status_code, 200)

    def test_user_can_add_title(self):
        self.client.login(
            username="watchuser",
            password="TestPassword123!"
        )

        response = self.client.post(
            reverse("toggle_watchlist", kwargs={"title_id": self.movie.id})
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            WatchlistItem.objects.filter(
                user=self.user,
                title=self.movie
            ).exists()
        )

    def test_user_can_remove_title(self):
        WatchlistItem.objects.create(
            user=self.user,
            title=self.movie
        )

        self.client.login(
            username="watchuser",
            password="TestPassword123!"
        )

        self.client.post(
            reverse("toggle_watchlist", kwargs={"title_id": self.movie.id})
        )

        self.assertFalse(
            WatchlistItem.objects.filter(
                user=self.user,
                title=self.movie
            ).exists()
        )

    def test_watchlist_is_private_to_each_user(self):
        WatchlistItem.objects.create(
            user=self.user,
            title=self.movie
        )

        self.client.login(
            username="otheruser",
            password="TestPassword123!"
        )

        response = self.client.get(reverse("my_watchlist"))
        self.assertNotIn(self.movie, [
            item.title for item in response.context["items"]
        ])

    def test_unpublished_title_cannot_be_added(self):
        self.client.login(
            username="watchuser",
            password="TestPassword123!"
        )

        response = self.client.post(
            reverse("toggle_watchlist", kwargs={"title_id": self.unpublished.id})
        )

        self.assertEqual(response.status_code, 404)
        self.assertFalse(
            WatchlistItem.objects.filter(
                user=self.user,
                title=self.unpublished
            ).exists()
        )

    def test_watchlist_toggle_requires_post(self):
        self.client.login(
            username="watchuser",
            password="TestPassword123!"
        )

        response = self.client.get(
            reverse("toggle_watchlist", kwargs={"title_id": self.movie.id})
        )

        self.assertEqual(response.status_code, 405)
