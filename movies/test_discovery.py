import json
import re
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.db import DatabaseError
from django.test import TestCase, override_settings
from django.utils import timezone

from insights.models import Event
from .discovery import related, weekly_lists
from .models import Genre, Title


@override_settings(INSIGHTS_ENABLED=True)
class DiscoveryTests(TestCase):
    def setUp(self):
        self.genre = Genre.objects.create(name="Drama", slug="drama")
        self.film = self.title("inception")
        self.series = self.title("chernobyl", "series")
        self.hidden = self.title("hidden", published=False)
        self.hidden.genres.create(name="Private", slug="private")

    def title(self, slug, kind="movie", published=True):
        item = Title.objects.create(title=slug, slug=slug, content_type=kind, is_published=published)
        item.genres.add(self.genre)
        return item

    def visit(self, item, count, **kwargs):
        for _ in range(count):
            values = dict(visitor=uuid4(), title_id=item.pk, page="movie_detail", device="Mobile")
            Event.objects.create(**{**values, **kwargs})

    def test_repeats_old_and_wrong_events(self):
        self.visit(self.film, 6, visitor=uuid4())
        self.visit(self.film, 4, occurred=timezone.now() - timedelta(days=8))
        self.visit(self.series, 5, page="watch_title")
        self.visit(self.hidden, 8)
        self.assertNotContains(self.client.get("/"), "Trending this week")

    def test_separate_rankings_and_cap(self):
        self.visit(self.series, 3)
        self.visit(self.film, 5)
        movies = [self.title(f"film-{i}") for i in range(10)]
        for movie in movies:
            self.visit(movie, 3)
        page = self.client.get("/")
        self.assertContains(page, "Trending this week")
        self.assertEqual(page.context["weekly"]["movie"], [self.film] + movies[:9])
        self.assertEqual(page.context["weekly"]["series"], [self.series])

    @override_settings(INSIGHTS_ENABLED=False)
    def test_disabled_analytics(self):
        with self.assertNumQueries(0):
            self.assertEqual(weekly_lists(), {"movie": [], "series": []})

    @patch("movies.discovery.Event.objects.filter", side_effect=DatabaseError)
    def test_analytics_outage(self, mocked):
        self.assertEqual(weekly_lists()["movie"], [])

    def test_genre_and_sitemap(self):
        page = self.client.get("/genres/drama/")
        self.assertContains(page, "/title/inception/")
        self.assertContains(page, "/title/chernobyl/")
        self.assertNotContains(page, "/title/hidden/")
        self.assertNotIn("X-Robots-Tag", page.headers)
        self.assertEqual(self.client.get("/genres/private/").status_code, 404)
        sitemap = self.client.get("/sitemap.xml")
        self.assertContains(sitemap, "/genres/drama/", count=1)
        self.assertNotContains(sitemap, "/genres/private/")
        self.assertContains(sitemap, "/guides/reality-bending-films/")
        self.assertNotContains(sitemap, "/guides/family-movie-night/")

    def test_genre_filter_and_canonical(self):
        page = self.client.get("/genres/drama/?q=INCEP")
        self.assertContains(page, "/title/inception/")
        self.assertNotContains(page, "/title/chernobyl/")
        self.assertContains(page, 'rel="canonical" href="http://testserver/genres/drama/"')
        self.assertEqual(page.headers["X-Robots-Tag"], "noindex")

    def test_schema_and_share_use_clean_urls(self):
        self.film.title = "A & B </script>"
        self.film.save()
        for path in ("/genres/drama/", "/guides/reality-bending-films/"):
            page = self.client.get(path + "?utm_source=secret")
            data = json.loads(re.search(r'application/ld\+json">(.*?)</script>',
                                        page.content.decode(), re.S)[1])
            self.assertEqual(data["@type"], "ItemList")
            self.assertIn(self.film.title, [item["name"] for item in data["itemListElement"]])
            self.assertNotContains(page, "utm_source")
            for service in ("wa.me/", "facebook.com/sharer", "twitter.com/intent"):
                self.assertContains(page, service)

    def test_related_filters_and_fills(self):
        first = self.title("first")
        second = self.title("second")
        self.assertEqual(related(self.film, [self.series, self.film, self.hidden, second, second]),
                         [second, first])
