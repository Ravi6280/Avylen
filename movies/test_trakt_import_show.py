from io import StringIO
from unittest.mock import patch

from django.core.management import call_command, CommandError
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from movies.models import (
    CatalogueCandidate, Episode, ExternalTitleID, Genre, MetadataSource, Season, Title,
)


class SeriesImportTests(TestCase):
    def setUp(self):
        self.show = {
            "title": "Sample", "ids": {"trakt": 42, "tmdb": 72},
            "genres": ["Drama"], "first_aired": "2020-01-01", "aired_episodes": 1,
        }
        self.seasons = [{"number": 1, "aired_episodes": 1}]
        self.episodes = {1: [{"season": 1, "number": 3, "title": "Start"}]}
        for command in ("trakt_import_show", "import_approved_candidate"):
            client = self.mock_client(command)
            client.get_show.return_value = self.show
            client.get_show_seasons.return_value = self.seasons
            client.get_season_episodes.side_effect = lambda _, n: self.episodes[n]
        self.out = StringIO()
        self.err = StringIO()

    def mock_client(self, command):
        mock = patch(f"movies.management.commands.{command}.TraktClient")
        self.addCleanup(mock.stop)
        return mock.start().return_value

    def run_show(self, apply=True):
        call_command("trakt_import_show", "42", create=True, apply=apply,
                     stdout=self.out, stderr=self.err)

    def reject(self, message):
        for apply in (False, True):
            with self.subTest(apply=apply), self.assertRaisesRegex(CommandError, message):
                self.run_show(apply)
        self.assertFalse(Title.objects.exists())

    def test_genres(self):
        self.show["genres"] += ["  Science   Fiction ", "", None, 5, "!!!", "x" * 101]
        self.run_show()
        self.assertCountEqual(Title.objects.get().genres.values_list("slug", flat=True),
                              ["drama", "science-fiction"])

    def test_reuse_without_rename(self):
        genre = Genre.objects.create(name="DRAMA", slug="drama")
        self.run_show()
        self.assertEqual(Title.objects.get().genres.get(), genre)
        genre.refresh_from_db()
        self.assertEqual(genre.name, "DRAMA")

    def test_idempotent_genres(self):
        self.show["genres"] += [" drama ", "DRAMA"]
        self.run_show()
        self.run_show()
        self.assertEqual(Genre.objects.count(), 1)
        self.assertEqual(Title.objects.get().genres.count(), 1)
        self.assertEqual(MetadataSource.objects.filter(field_name="genres").count(), 1)

    def test_enrichment_preserves_genres(self):
        title = Title.objects.create(title="Local", slug="local", content_type="series", tmdb_id=72)
        title.genres.create(name="Comedy", slug="comedy")
        self.run_show()
        self.assertCountEqual(title.genres.values_list("slug", flat=True), ["comedy", "drama"])

    def test_genre_provenance(self):
        self.run_show()
        source = MetadataSource.objects.get(title=Title.objects.get(), field_name="genres")
        self.assertEqual((source.provider, source.external_id), ("trakt", "42"))
        self.assertEqual(source.source_url, "https://api.trakt.tv/shows/42?extended=full")

    def test_empty_seasons(self):
        self.seasons.clear()
        self.reject("Series: expected")

    def test_empty_aired_season(self):
        self.episodes[1].clear()
        self.reject("Season 1: expected")

    def test_incomplete_season(self):
        self.seasons[0]["aired_episodes"] = 2
        self.episodes[1].append({"number": 7, "first_aired": "2099-01-01"})
        self.reject("expected at least 2")

    def test_duplicate_episode(self):
        self.episodes[1].append({"number": "3"})
        self.reject("Duplicate episode")

    def test_duplicate_season(self):
        self.seasons.append({"number": "1"})
        self.reject("Duplicate season")

    def test_missing_season_number(self):
        self.seasons.append({})
        self.reject("invalid season number")

    def test_missing_episode_number(self):
        self.episodes[1].append({})
        self.reject("invalid episode number")

    def test_wrong_season(self):
        self.episodes[1][0]["season"] = 2
        self.reject("different season")

    def test_specials(self):
        self.seasons.append({"number": 0})
        self.episodes[0] = [{"number": 3, "season": 0}]
        self.run_show()
        self.assertEqual(Episode.objects.filter(season__season_number=0).count(), 1)

    def test_future_season_and_unreleased_episode(self):
        self.seasons.append({"number": 2, "aired_episodes": 0, "episode_count": 8,
                             "first_aired": "2099-01-01"})
        self.episodes[2] = []
        self.episodes[1].append({"number": 9, "first_aired": "2099-01-01"})
        self.run_show()
        self.assertEqual(Season.objects.count(), 2)
        self.assertEqual(Episode.objects.count(), 2)

    def test_upcoming_series(self):
        self.show.update(first_aired="2099-01-01", aired_episodes=0)
        self.seasons.clear()
        self.run_show()
        self.assertIn("No seasons", self.err.getvalue())
        self.assertTrue(Title.objects.exists())

    def test_unknown_episode_date(self):
        self.run_show(False)
        self.assertIn("air status unverified", self.err.getvalue())

    def test_unknown_count(self):
        self.seasons[0].pop("aired_episodes")
        self.run_show(False)
        self.assertIn("Cannot verify completeness", self.err.getvalue())

    def test_preview_only_reads(self):
        with CaptureQueriesContext(connection) as queries:
            self.run_show(False)
        self.assertTrue(all(q["sql"].lstrip().upper().startswith("SELECT") for q in queries))
        self.assertIn("Drama (drama)", self.out.getvalue())
        self.assertFalse(Genre.objects.exists())
        self.assertFalse(Title.objects.exists())

    def test_unpublished_and_linked(self):
        self.run_show()
        title = Title.objects.get()
        self.assertFalse(title.is_published)
        self.assertEqual(Episode.objects.get().season.series, title)

    def test_rollback(self):
        with patch.object(Episode.objects, "get_or_create", side_effect=RuntimeError("late failure")):
            with self.assertRaisesRegex(RuntimeError, "late failure"):
                self.run_show()
        for model in (Genre, Title, ExternalTitleID, MetadataSource, Season, Episode):
            self.assertFalse(model.objects.exists(), model.__name__)

    def test_candidate_failure(self):
        candidate = CatalogueCandidate.objects.create(
            title="Sample", trakt_id="42", content_type="series", import_status="approved",
        )
        with patch.object(Episode.objects, "get_or_create", side_effect=RuntimeError("late failure")):
            with self.assertRaisesRegex(RuntimeError, "late failure"):
                call_command("import_approved_candidate", str(candidate.pk), apply=True, stdout=self.out)
        candidate.refresh_from_db()
        self.assertEqual(candidate.import_status, "approved")
        self.assertFalse(Title.objects.exists())
