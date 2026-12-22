from unittest.mock import patch

from django.core.management import call_command, CommandError
from django.test import TestCase, override_settings, RequestFactory
from django.utils import timezone

from movies.artwork import attach_display_posters, get_approved_artwork
from movies.models import ArtworkAsset, Episode, Season, Title


@override_settings(
    COMMERCIAL_MODE=True, ADS_ENABLED=False, IS_PRODUCTION=True,
    NEXSTREAM_ENABLED=True, NEXSTREAM_API_KEY="dummy",
    NEXSTREAM_ALLOWED_SLUGS={"film"}, COMMERCIAL_PLAYBACK_RIGHTS={},
    TMDB_NONCOMMERCIAL_POSTERS='{"movie/21":"/abc.jpg"}',
)
class CommercialTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.film = Title.objects.create(title="Film", slug="film", content_type="movie",
                                        tmdb_id=21, is_published=True)
        cls.grant = dict(provider="nexstream", territory="worldwide", scope="whole_title_avod",
                         reference="test", kind="movie", tmdb_id=21,
                         start="2000-01-01", end="2099-12-31")

    def assert_blocked(self):
        result = self.client.post("/watch/film/", {"action": "play"})
        self.assertContains(result, "Playback unavailable")
        self.assertNotContains(result, "apikey=")
        self.assertNotContains(result, "<iframe")

    def test_default_deny(self):
        self.assert_blocked()
        self.assertNotContains(self.client.get("/title/film/"), "Watch Now")

    def test_grant_boundaries(self):
        for change in ({"end": "2001-01-01"}, {"start": "2098-01-01"},
                       {"end": "bad"}, {"start": None}, {"reference": " "},
                       {"provider": "vidcore"}, {"territory": "IN"}, {"kind": "series"},
                       {"tmdb_id": 22}, {"scope": "episode"}):
            with self.subTest(change=change), self.settings(
                COMMERCIAL_PLAYBACK_RIGHTS={"film": {**self.grant, **change}}
            ):
                self.assert_blocked()

    def test_grant_requires_allowlist_even_locally(self):
        with self.settings(COMMERCIAL_PLAYBACK_RIGHTS={"film": self.grant},
                           IS_PRODUCTION=False, NEXSTREAM_ALLOWED_SLUGS=set()):
            self.assert_blocked()

    def test_grant_limits_provider(self):
        with self.settings(COMMERCIAL_PLAYBACK_RIGHTS={"film": self.grant}):
            self.assertContains(self.client.post("/watch/film/", {"action": "play"}), "<iframe")
            result = self.client.post("/watch/film/?trial=vidcore", {"action": "vidcore"})
            self.assertNotContains(result, "<iframe")
            self.assertNotContains(result, "Play with VidCore")

    @override_settings(COMMERCIAL_MODE=False, ADS_ENABLED=True)
    def test_ads_force_restrictions(self):
        self.assert_blocked()
        self.assertFalse(attach_display_posters(RequestFactory().get("/"), [self.film]))

    @patch.dict("os.environ", TMDB_API_KEY="dummy")
    @override_settings(DEBUG=True)
    def test_personal_index_denied(self):
        with self.assertRaisesMessage(CommandError, "non-commercial mode"):
            call_command("prepare_posters", personal=True)

    def test_poster_review(self):
        request = RequestFactory().get("/")
        asset = ArtworkAsset.objects.create(
            title=self.film, asset_type="poster", status=ArtworkAsset.Status.APPROVED,
            verified_at=timezone.now(), commercial_use_allowed=True, source_name="Example",
            source_url="https://example.org/source", image_url="https://example.org/image.jpg",
            licence_url="https://example.org/licence", licence_name=" ",
        )
        self.assertFalse(attach_display_posters(request, [self.film]))
        self.assertIsNone(self.film.display_poster_url)
        asset.licence_name = "Test"
        asset.attribution_text = "Credit required"
        asset.save()
        self.assertIsNone(get_approved_artwork(self.film))
        asset.attribution_text = ""
        asset.save()
        self.assertFalse(attach_display_posters(request, [self.film]))
        self.assertEqual(self.film.display_poster_url, asset.image_url)

    @override_settings(NEXSTREAM_ALLOWED_SLUGS={"show"})
    def test_series_and_specials_require_whole_series_rights(self):
        series = Title.objects.create(title="Show", slug="show", content_type="series",
                                      tmdb_id=32, is_published=True)
        for number in (0, 1):
            season = Season.objects.create(series=series, season_number=number)
            Episode.objects.create(season=season, episode_number=3, title="Pilot")
            url = f"/watch/show/?season={number}&episode=3"
            self.assertNotContains(self.client.post(url, {"action": "play"}), "<iframe")
            grant = dict(self.grant, kind="series", tmdb_id=32)
            with self.settings(COMMERCIAL_PLAYBACK_RIGHTS={"show": grant}):
                result = self.client.post(url, {"action": "play"})
                self.assertContains(result, f"/embed/tv/32/{number}/3")
