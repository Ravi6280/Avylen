from datetime import date
from unittest.mock import patch

from django.test import TestCase

from movies.models import Title
from movies.views import christmas_picks


class HolidayTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        for slug in ("frozen", "home-alone", "die-hard"):
            Title.objects.create(title=slug, slug=slug, is_published=slug != "die-hard",
                                 content_type="movie")

    def test_season_and_order(self):
        for day in (date(2026, 12, 1), date(2027, 1, 5)):
            with patch("movies.views.timezone.localdate", return_value=day), self.assertNumQueries(1):
                self.assertEqual([item.slug for item in christmas_picks()], ["home-alone", "frozen"])

    def test_outside_season(self):
        for day in (date(2026, 11, 30), date(2027, 1, 6)):
            with patch("movies.views.timezone.localdate", return_value=day), self.assertNumQueries(0):
                self.assertEqual(christmas_picks(), [])

    @patch("movies.views.timezone.localdate", return_value=date(2026, 12, 25))
    def test_home_fallback(self, _date):
        response = self.client.get("/")
        self.assertContains(response, 'id="holiday-picks"')
        self.assertContains(response, "christmas.js")
        self.assertContains(response, "/title/home-alone/")
        self.assertNotContains(response, "/title/die-hard/")
        Title.objects.update(is_published=False)
        response = self.client.get("/")
        self.assertNotContains(response, "christmas.js")
        self.assertContains(response, "hero-empty")
