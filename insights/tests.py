from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db import DatabaseError
from django.test import TestCase, override_settings

from movies.models import Title
from .models import Event
from .tracking import COOKIE


@override_settings(INSIGHTS_ENABLED=True)
class AnalyticsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.viewer = get_user_model().objects.create_user(username="reader")
        cls.viewer.user_permissions.add(Permission.objects.get(
            content_type__app_label="insights", codename="view_event"))
        cls.movie = Title.objects.create(title="Sample", slug="sample", tmdb_id=123,
                                         content_type="movie", is_published=True)

    def setUp(self):
        self.client.defaults["HTTP_USER_AGENT"] = "Mozilla/5.0 Android Mobile"

    def test_private(self):
        self.assertEqual(self.client.get("/analytics/").status_code, 302)
        self.client.force_login(get_user_model().objects.create_user(username="other"))
        self.assertEqual(self.client.get("/analytics/").status_code, 403)
        self.client.force_login(self.viewer)
        response = self.client.get("/analytics/")
        self.assertContains(response, "Audience overview")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertFalse(self.viewer.is_staff)
        self.assertContains(self.client.get("/accounts/profile/"), "/analytics/")
        self.assertFalse(Event.objects.exists())

    def test_exclusions(self):
        for url in ("/health/", "/search/titles/", "/missing/", "/analytics/"):
            self.client.get(url)
        self.client.get("/search/", HTTP_DNT="1")
        self.client.get("/search/", HTTP_SEC_GPC="1")
        self.client.get("/search/", HTTP_USER_AGENT="Googlebot")
        self.client.get("/search/", HTTP_SEC_PURPOSE="prefetch")
        self.assertFalse(Event.objects.exists())

    def test_repeated_requests_and_empty_search(self):
        r = self.client.get("/search/", {"q": "confidential"})
        self.assertTrue(r.cookies[COOKIE]["httponly"])
        self.client.get("/search/", {"q": "Sample"})
        self.assertEqual(Event.objects.values("visitor").distinct().count(), 1)
        self.assertEqual(Event.objects.filter(searched=True).count(), 2)
        self.assertEqual(Event.objects.filter(empty=True, device="Mobile").count(), 1)
        self.assertNotIn("confidential", str(list(Event.objects.values())))

    @override_settings(NEXSTREAM_ENABLED=True, NEXSTREAM_API_KEY="dummy", IS_PRODUCTION=False)
    def test_play_only_when_valid(self):
        self.client.get("/watch/sample/")
        self.client.post("/watch/sample/", {"action": "invalid"})
        self.client.post("/watch/sample/", {"action": "play"})
        self.client.post("/watch/sample/?trial=vidcore", {"action": "vidcore"})
        self.assertEqual(Event.objects.count(), 3)
        self.assertEqual(Event.objects.filter(title_id=self.movie.pk).count(), 2)
        self.client.force_login(self.viewer)
        r = self.client.get("/analytics/?days=30")
        self.assertContains(r, "NexStream")
        self.assertContains(r, "VidCore")
        self.assertContains(r, "Sample")
        self.assertEqual(r.context["cards"][:3], [("Browser sessions", 1), ("Page views", 1), ("Play clicks", 2)])

    def test_midnight_ist(self):
        now = datetime(2026, 12, 20, 18, 32, tzinfo=timezone.utc)
        for offset in (1, 4, 60):
            Event.objects.create(visitor=uuid4(), page="home", device="Desktop",
                                 occurred=now - timedelta(minutes=offset))
        self.client.force_login(self.viewer)
        with patch("insights.views.timezone.now", return_value=now):
            r = self.client.get("/analytics/?days=1")
            self.assertEqual(r.context["bars"], [("00:00", 1, 100)])
            self.assertEqual(r.context["active"], 2)
            self.assertEqual(self.client.get("/analytics/?days=bad").context["days"], 7)

    @patch("insights.tracking.Event.objects.create", side_effect=DatabaseError)
    def test_failure_does_not_block_pages(self, create):
        self.assertEqual(self.client.get("/search/").status_code, 200)
        create.assert_called_once()

    def test_browser_opt_out(self):
        self.client.get("/search/")
        self.client.post("/analytics/preferences/", {"tracking": "off"})
        self.client.get("/search/")
        self.assertEqual(Event.objects.count(), 1)
        self.client.post("/analytics/preferences/", {"tracking": "on"})
        self.client.get("/search/")
        self.assertEqual(Event.objects.count(), 2)
