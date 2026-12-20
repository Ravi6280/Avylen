from io import StringIO
from unittest.mock import patch

from django.core.management import call_command, CommandError
from django.test import TestCase

from movies.artwork import attach_approved_artwork
from movies.models import ArtworkAsset, Title


class PosterTests(TestCase):
    def setUp(self):
        self.title = Title.objects.create(title="Example", slug="example",
                                          content_type="series", tmdb_id=45)
        env = patch.dict("os.environ", TMDB_API_KEY="test")
        env.start()
        self.addCleanup(env.stop)
        mock = patch("movies.management.commands.prepare_posters.fetch")
        self.fetch = mock.start()
        self.addCleanup(mock.stop)
        self.config = {"images": {"secure_base_url": "https://image.tmdb.org/t/p/",
                                  "poster_sizes": ["w500"]}}
        self.data = {"id": 45, "poster_path": "/abc.jpg"}
        self.fetch.side_effect = [self.config, self.data]

    def run_command(self, stage=True):
        call_command("prepare_posters", stage=stage, stdout=StringIO())

    def test_personal_index_and_display_boundaries(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from django.test import RequestFactory
        from movies.artwork import attach_display_posters

        request = RequestFactory().get("/", HTTP_HOST="localhost")
        with TemporaryDirectory() as folder, self.settings(
            BASE_DIR=Path(folder), DEBUG=True, ADS_ENABLED=False, ALLOWED_HOSTS=["localhost"]
        ):
            call_command("prepare_posters", personal=True, stdout=StringIO())
            self.assertFalse(ArtworkAsset.objects.exists())
            self.assertTrue(attach_display_posters(request, [self.title]))
            self.assertEqual(self.title.display_poster_url, "https://image.tmdb.org/t/p/w500/abc.jpg")
            self.assertIsNone(self.title.approved_poster_url)
            for flags in ({"DEBUG": False}, {"ADS_ENABLED": True}):
                with self.settings(**flags):
                    self.assertFalse(attach_display_posters(request, [self.title]))
                    self.assertIsNone(self.title.display_poster_url)
            request.META["REMOTE_ADDR"] = "192.0.2.1"
            self.assertFalse(attach_display_posters(request, [self.title]))

    def test_noncommercial_render_posters(self):
        from django.test import RequestFactory
        from django.template.loader import render_to_string
        from movies.artwork import attach_display_posters

        request = RequestFactory().get("/")
        paths = '{"movie/45":"/other.jpg","tv/45":"/example.jpg"}'
        with self.settings(DEBUG=False, ADS_ENABLED=False, TMDB_NONCOMMERCIAL_POSTERS=paths):
            self.assertTrue(attach_display_posters(request, [self.title]))
            self.assertEqual(self.title.display_poster_url, "https://image.tmdb.org/t/p/w500/example.jpg")
            self.assertIsNone(self.title.approved_poster_url)
            self.assertFalse(ArtworkAsset.objects.exists())
            html = render_to_string("poster_card.html", {"poster": self.title})
            self.assertIn('loading="lazy"', html)
            self.assertIn("onerror=", html)
            self.assertIn("TMDB", render_to_string("poster_credits.html", {"tmdb_credits": True}))
            with self.settings(ADS_ENABLED=True):
                self.assertFalse(attach_display_posters(request, [self.title]))
                self.assertIsNone(self.title.display_poster_url)

    def test_bad_or_missing_paths_keep_title_cover(self):
        from django.test import RequestFactory
        from movies.artwork import attach_display_posters

        for paths in ("bad", "[]", '{"tv/45":"https://example.com/a.jpg"}', '{"tv/45":5}', '{}'):
            with self.subTest(paths=paths), self.settings(DEBUG=False, TMDB_NONCOMMERCIAL_POSTERS=paths):
                self.assertFalse(attach_display_posters(RequestFactory().get("/"), [self.title]))
                self.assertIsNone(self.title.display_poster_url)

    def test_preview(self):
        self.run_command(False)
        self.assertFalse(ArtworkAsset.objects.exists())
        self.assertEqual(self.fetch.call_args.args[1], "tv/45")

    def test_pending_and_repeat(self):
        self.run_command()
        self.fetch.side_effect = [self.config]
        self.run_command()
        asset = ArtworkAsset.objects.get()
        self.assertEqual(asset.status, "pending")
        self.assertFalse(asset.commercial_use_allowed)
        self.assertIsNone(asset.verified_at)
        self.assertEqual(asset.image_url, "https://image.tmdb.org/t/p/w500/abc.jpg")
        self.assertIsNone(attach_approved_artwork([self.title])[0].approved_poster_url)

    def test_wrong_id(self):
        self.data["id"] = 5
        with self.assertRaises(CommandError):
            self.run_command()
        self.assertFalse(ArtworkAsset.objects.exists())

    def test_invalid_path(self):
        self.data["poster_path"] = "//other.example/image.jpg"
        self.run_command()
        self.assertFalse(ArtworkAsset.objects.exists())

    def test_movie_and_missing_id(self):
        self.title.tmdb_id = None
        self.title.save()
        Title.objects.create(title="Movie", slug="movie", content_type="movie", tmdb_id=21)
        self.data["id"] = 21
        self.run_command()
        self.assertEqual(ArtworkAsset.objects.get().source_url, "https://www.themoviedb.org/movie/21")
