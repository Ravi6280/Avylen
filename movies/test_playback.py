from django.test import Client, TestCase, override_settings

from movies.models import Episode, Season, Title


@override_settings(
    IS_PRODUCTION=True,
    NEXSTREAM_ENABLED=True,
    NEXSTREAM_API_KEY="dummy&embed",
    NEXSTREAM_ALLOWED_SLUGS={"film", "show"},
)
class PlaybackTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.film = Title.objects.create(title="Film", slug="film", content_type="movie",
                                        tmdb_id=21, is_published=True)
        show = Title.objects.create(title="Show", slug="show", content_type="series",
                                    tmdb_id=32, is_published=True)
        for number in (0, 1, 2):
            season = Season.objects.create(series=show, season_number=number)
            if number != 1:
                Episode.objects.create(season=season, episode_number=3, title="Pilot")

    def play(self, url):
        return self.client.post(url, {"action": "play"})

    def test_movie_requires_explicit_play(self):
        response = self.client.get("/watch/film/")
        self.assertContains(response, "Play movie")
        self.assertNotContains(response, "apikey")
        self.assertNotContains(response, "<iframe")
        self.assertNotContains(self.client.post("/watch/film/"), "<iframe")
        response = self.play("/watch/film/")
        self.assertContains(response, "/embed/movie/21?apikey=dummy%26embed")
        self.assertContains(response, 'sandbox="allow-scripts allow-same-origin allow-presentation"')
        self.assertNotContains(response, "allow-popups")
        self.assertIn("no-store", response["Cache-Control"])

    def test_unsandboxed_retry_only_for_explicit_post(self):
        url = "/watch/show/?season=0&episode=3"
        response = self.client.post(url, {"action": "play_unsandboxed"})
        self.assertContains(response, "/embed/tv/32/0/3?")
        self.assertNotContains(response, "sandbox=")
        self.assertContains(response, "Restore sandbox")
        self.assertContains(self.play(url), "sandbox=")
        self.assertNotContains(self.client.get(url + "&action=play_unsandboxed"), "<iframe")
        with self.settings(NEXSTREAM_ALLOWED_SLUGS=set()):
            self.assertNotContains(self.client.post(url, {"action": "play_unsandboxed"}), "<iframe")

    def test_csrf(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post("/watch/film/", {"action": "play"}).status_code, 403)

    def test_series_skips_specials_and_empty_seasons_by_default(self):
        self.assertContains(self.play("/watch/show/"), "/embed/tv/32/2/3?")

    def test_explicit_special(self):
        self.assertContains(self.play("/watch/show/?season=0&episode=3"), "/embed/tv/32/0/3?")

    def test_invalid_selection_does_not_embed(self):
        for query in ("season=x", "season=1", "episode=9", "episode=bad"):
            with self.subTest(query=query):
                self.assertNotContains(self.play("/watch/show/?" + query), "<iframe")

    def test_missing_permission_or_configuration(self):
        for options in ({"NEXSTREAM_ENABLED": False}, {"NEXSTREAM_API_KEY": ""},
                        {"NEXSTREAM_ALLOWED_SLUGS": set()}, {"NEXSTREAM_ALLOWED_SLUGS": {"show"}}):
            with self.subTest(options=options), self.settings(**options):
                response = self.play("/watch/film/")
                self.assertContains(response, "Playback unavailable")
                self.assertNotContains(response, "apikey")

    def test_unpublished_movie(self):
        self.film.is_published = False
        self.film.save()
        self.assertEqual(self.play("/watch/film/").status_code, 404)
