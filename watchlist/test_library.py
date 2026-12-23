from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from movies.models import Episode, Genre, Season, Title, UserRating, WatchlistItem
from .discovery import continue_watching, next_episode, watchlist_picks
from .models import HistoryEntry


@override_settings(NEXSTREAM_ENABLED=True, NEXSTREAM_API_KEY="dummy", IS_PRODUCTION=False,
                   COMMERCIAL_MODE=False, ADS_ENABLED=False)
class LibraryTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create(username="viewer")
        self.other = get_user_model().objects.create(username="other")
        self.client.force_login(self.user)
        self.film = Title.objects.create(title="Film", slug="film", tmdb_id=42,
                                         content_type="movie", is_published=True)
        self.show = Title.objects.create(title="Show", slug="show", tmdb_id=43,
                                         content_type="series", is_published=True)
        self.special, self.first, self.last = [
            Episode.objects.create(season=Season.objects.create(series=self.show, season_number=i),
                                   title=f"Part {i}", episode_number=3, release_date=timezone.localdate())
            for i in range(3)
        ]
        self.data = {"action": "play", "remember": "yes"}

    def test_explicit_opt_in(self):
        url = "/watch/film/"
        self.assertContains(self.client.get(url), 'name="remember"')
        self.client.post(url, {"action": "play"})
        self.client.post(url, {"remember": "yes"})
        self.assertFalse(HistoryEntry.objects.exists())
        for _ in range(2):
            self.assertContains(self.client.post(url, self.data), "Saved to")
        self.assertEqual(HistoryEntry.objects.get().watch_url, url)

    def test_anonymous(self):
        self.client.logout()
        self.assertNotContains(self.client.get("/watch/film/"), 'name="remember"')
        self.client.post("/watch/film/", self.data)
        self.assertFalse(HistoryEntry.objects.exists())
        self.assertEqual(self.client.get("/watchlist/history/").status_code, 302)

    def test_invalid_or_blocked(self):
        self.client.post("/watch/show/?episode=900", self.data)
        with self.settings(COMMERCIAL_MODE=True, COMMERCIAL_PLAYBACK_RIGHTS={}):
            self.client.post("/watch/film/", self.data)
        self.assertFalse(HistoryEntry.objects.exists())

    def test_latest_per_series_and_specials(self):
        for i in [1, 0]:
            self.client.post(f"/watch/show/?season={i}&episode=3", self.data)
        self.assertEqual(HistoryEntry.objects.count(), 2)
        recent = continue_watching(self.user)
        self.assertEqual(len(recent), 1)
        self.assertEqual(recent[0].episode, self.special)
        page = self.client.get("/watchlist/history/")
        self.assertContains(page, "/watch/show/?season=0&amp;episode=3")
        self.assertIn("no-store", page.headers["Cache-Control"])

    def test_next_episode(self):
        self.assertIsNone(next_episode(self.special))
        self.assertEqual(next_episode(self.first), self.last)
        self.assertContains(self.client.get("/watch/show/?season=1&episode=3"),
                            "Next released episode")
        self.last.release_date = timezone.localdate() + timedelta(days=1)
        self.last.save()
        self.assertIsNone(next_episode(self.first))

    @patch("movies.views.get_personalized_recommendations", return_value=[])
    def test_home_shelf_and_restricted_fallback(self, mocked):
        self.client.post("/watch/film/", self.data)
        self.assertContains(self.client.get("/"), "Continue watching")
        with self.settings(NEXSTREAM_ENABLED=False):
            page = self.client.get("/watchlist/history/")
            self.assertContains(page, "/title/film/")
            self.assertNotContains(page, "/watch/film/")
        self.film.is_published = False
        self.film.save()
        self.assertNotContains(self.client.get("/"), "Continue watching")
        self.assertNotContains(self.client.get("/watchlist/history/"), "/title/film/")

    def test_private_removal(self):
        entry = HistoryEntry.objects.create(user=self.other, title=self.film)
        saved = WatchlistItem.objects.create(user=self.other, title=self.film)
        self.assertNotContains(self.client.get("/watchlist/history/"), "/watch/film/")
        for path in [f"/watchlist/history/{entry.pk}/forget/", f"/watchlist/remove/{saved.pk}/"]:
            self.assertEqual(self.client.get(path).status_code, 405)
            self.assertEqual(self.client.post(path).status_code, 404)
        self.client.force_login(self.other)
        self.client.post(f"/watchlist/history/{entry.pk}/forget/")
        self.assertFalse(HistoryEntry.objects.exists())
        self.assertTrue(WatchlistItem.objects.exists())
        self.client.post(f"/watchlist/remove/{saved.pk}/")
        self.assertFalse(WatchlistItem.objects.exists())

    def test_saved_genre_picks(self):
        genre = Genre.objects.create(name="Drama", slug="drama")
        genre.titles.add(self.film, self.show)
        WatchlistItem.objects.create(user=self.user, title=self.film)
        self.assertEqual(watchlist_picks(self.user), [self.show])
        self.assertEqual(watchlist_picks(self.other), [])
        self.assertContains(self.client.get("/watchlist/"), "Based on your saved genres")
        UserRating.objects.create(user=self.user, title=self.show, rating=4)
        self.assertFalse(watchlist_picks(self.user))

    def test_watchlist_controls(self):
        for title in [self.show, self.film]:
            WatchlistItem.objects.create(user=self.user, title=title)
        page = self.client.get("/watchlist/?sort=title")
        self.assertEqual([item.title for item in page.context["items"]], [self.film, self.show])
        page = self.client.get("/watchlist/?kind=series&q=sho")
        self.assertEqual([item.title for item in page.context["items"]], [self.show])
        self.show.is_published = False
        self.show.save()
        self.assertNotContains(self.client.get("/watchlist/"), "/title/show/")
