import json
import re

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from .models import Genre, Title


@override_settings(INSIGHTS_ENABLED=False, ADS_ENABLED=False, ADS_TEST_MODE=False)
class DeliveryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.genre = Genre.objects.create(name="Drama", slug="drama")
        titles = Title.objects.bulk_create([
            Title(title=f"Film {n:03d}", slug=f"film-{n}", content_type="movie", is_published=True)
            for n in range(40)
        ])
        cls.genre.titles.add(*titles)
        cls.genre.titles.create(title="Film 001", slug="hidden", content_type="movie",
                                is_published=False)

    def test_search_budget_and_stable_filters(self):
        with self.assertNumQueries(4):
            first = self.client.get("/search/?q=Film&genre=drama&type=movie")
        self.assertContains(first, "40 titles")
        self.assertContains(first, "q=Film&amp;genre=drama&amp;type=movie&amp;page=2")
        second = self.client.get("/search/?q=Film&genre=drama&type=movie&page=2")
        self.assertEqual(len(first.context["results"]), 36)
        self.assertEqual(len(second.context["results"]), 4)
        self.assertEqual(len(set(first.context["results"] + second.context["results"])), 40)
        self.assertNotContains(first, "/title/hidden/")

    def test_genre_page_canonical_and_schema(self):
        with self.assertNumQueries(4):
            page = self.client.get("/genres/drama/?page=2")
        self.assertContains(page, 'rel="canonical" href="http://testserver/genres/drama/?page=2"')
        obj = json.loads(re.search(r'application/ld\+json">(.*?)</script>', page.content.decode(), re.S)[1])
        self.assertEqual(len(obj["itemListElement"]), 4)
        self.assertContains(page, "Film 039")
        filtered = self.client.get("/genres/drama/?q=Film&page=2")
        self.assertEqual(filtered.headers["X-Robots-Tag"], "noindex")
        self.assertContains(filtered, 'rel="canonical" href="http://testserver/genres/drama/"')

    def test_invalid_pages_and_empty_results(self):
        for page in ("abc", "9999", "0"):
            self.assertEqual(self.client.get("/search/", {"page": page}).status_code, 200)
        self.assertContains(self.client.get("/search/?q=unknown&page=99"), "No titles found")

    def test_suggestions_revalidate_after_unpublishing(self):
        url = "/search/titles/"
        tag = self.client.get(url).headers["ETag"]
        self.assertEqual(self.client.get(url, HTTP_IF_NONE_MATCH=tag).status_code, 304)
        Title.objects.filter(slug="film-1").update(is_published=False)
        changed = self.client.get(url, HTTP_IF_NONE_MATCH=tag)
        self.assertNotContains(changed, "/title/film-1/")

    def test_private_pages(self):
        self.client.force_login(get_user_model().objects.create(username="viewer"))
        for path in ("/accounts/profile/", "/title/film-0/", "/watchlist/history/"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertIn("no-store", response.headers["Cache-Control"])

    def test_browser_headers(self):
        page = self.client.get("/watch/film-0/")
        policy = page.headers["Content-Security-Policy"]
        self.assertIn("frame-ancestors 'none'", policy)
        self.assertIn("object-src 'none'", policy)
        self.assertNotIn("frame-src", policy)
        self.assertIn("camera=()", page.headers["Permissions-Policy"])
        self.assertNotIn("fullscreen", page.headers["Permissions-Policy"])

    def test_home_series_count_is_not_limited_by_shelf(self):
        Title.objects.bulk_create([Title(title=str(i), slug=f"series-{i}", content_type="series",
                                         is_published=True) for i in range(15)])
        page = self.client.get("/")
        self.assertEqual(page.context["series_count"], 15)
        self.assertEqual(len(page.context["popular_series"]), 12)
