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
        self.assertNotContains(response, "sandbox")
        self.assertIn("no-store", response["Cache-Control"])

    def test_episode_plays_directly_without_sandbox(self):
        response = self.play("/watch/show/?season=0&episode=3")
        self.assertContains(response, "/embed/tv/32/0/3?")
        self.assertNotContains(response, "sandbox")
        self.assertNotContains(response, "Retry without")

    def test_fullscreen_control_only_with_active_player(self):
        for url in ("/watch/film/", "/watch/show/?season=0&episode=3"):
            with self.subTest(url=url):
                self.assertNotContains(self.client.get(url), 'id="screen-toggle"')
                response = self.play(url)
                self.assertContains(response, 'id="screen-toggle"', count=1)
                self.assertContains(response, 'id="player-shell"', count=1)
                self.assertContains(response, 'js/fullscreen.js')
                self.assertContains(response, 'allowfullscreen')
        self.assertNotContains(self.play("/watch/show/?season=999"), 'id="screen-toggle"')

    def test_vidcore_trial_is_opt_in(self):
        url = "/watch/film/?trial=vidcore"
        self.assertNotContains(self.client.get("/watch/film/"), "VidCore")
        self.assertNotContains(self.client.post("/watch/film/?trial=stellar", {"action": "stellar"}), "<iframe")
        self.assertNotContains(self.client.post("/watch/film/", {"action": "vidcore"}), "<iframe")
        self.assertNotContains(self.client.get(url), "<iframe")
        response = self.client.post(url, {"action": "vidcore"})
        self.assertContains(response, "https://vidcore.org/embed/movie/21")
        self.assertNotContains(response, "apikey")
        self.assertContains(response, 'id="screen-toggle"')
        self.assertContains(self.play(url), "api.codespecters.com/embed/movie/21")

    def test_vidcore_episode_and_restrictions(self):
        url = "/watch/show/?trial=vidcore&season=2&episode=3"
        data = {"action": "vidcore"}
        response = self.client.post(url, data)
        self.assertContains(response, "https://vidcore.org/embed/tv/32/2/3")
        self.assertContains(response, "&amp;trial=vidcore")
        self.assertNotContains(self.client.post(url + "&episode=99", data), "<iframe")
        with self.settings(NEXSTREAM_ALLOWED_SLUGS=set()):
            self.assertNotContains(self.client.post(url, data), "<iframe")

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
