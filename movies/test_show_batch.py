from io import StringIO
from unittest.mock import patch

from django.core.management import call_command, CommandError
from django.test import TestCase

from movies.models import CatalogueCandidate, Title


class SeriesBatchTests(TestCase):
    def setUp(self):
        for cmd in ("trakt_import_show_batch", "trakt_import_show",
                    "trakt_stage_candidate", "import_approved_candidate"):
            mocked = patch(f"movies.management.commands.{cmd}.TraktClient")
            self.addCleanup(mocked.stop)
            api = mocked.start().return_value
            api.get_show.side_effect = lambda key: {
                "title": f"Sample {key}", "ids": {"trakt": int(key)}, "aired_episodes": 1,
            }
            api.get_show_seasons.return_value = [{"number": 1, "aired_episodes": 1}]
            api.get_season_episodes.return_value = [{"number": 1, "first_aired": "2020-01-01"}]

    def batch(self, *ids, **kwargs):
        call_command("trakt_import_show_batch", *ids, stdout=StringIO(), **kwargs)

    def test_preview(self):
        self.batch("1", "2")
        self.assertFalse(CatalogueCandidate.objects.exists())
        self.assertFalse(Title.objects.exists())

    def test_duplicate(self):
        with self.assertRaises(CommandError):
            self.batch("1", "1", stage=True)
        self.assertFalse(CatalogueCandidate.objects.exists())

    def test_stage_and_block_pending(self):
        self.batch("1", "2", stage=True)
        self.assertEqual(CatalogueCandidate.objects.filter(import_status="pending").count(), 2)
        with self.assertRaises(CommandError):
            self.batch("1", "2", apply=True)
        self.assertFalse(Title.objects.exists())

    def test_mixed_batch(self):
        self.batch("1", stage=True)
        CatalogueCandidate.objects.update(import_status="approved")
        with self.assertRaises(CommandError):
            self.batch("1", "2", apply=True)
        self.assertFalse(Title.objects.exists())
        self.batch("1", "2", stage=True)
        self.assertEqual(CatalogueCandidate.objects.count(), 2)
        CatalogueCandidate.objects.update(import_status="approved")
        self.batch("1", "2", apply=True)
        self.assertEqual(Title.objects.filter(is_published=False).count(), 2)
        self.assertEqual(CatalogueCandidate.objects.filter(import_status="imported").count(), 2)

    def test_second_import_fails(self):
        self.batch("1", "2", stage=True)
        CatalogueCandidate.objects.update(import_status="approved")
        original = Title.save

        def fail_second(obj, *args, **kwargs):
            if obj.title == "Sample 2":
                raise CommandError("forced failure")
            return original(obj, *args, **kwargs)

        with patch.object(Title, "save", fail_second), self.assertRaisesRegex(CommandError, "forced"):
            self.batch("1", "2", apply=True)
        self.assertEqual(Title.objects.get().title, "Sample 1")
        self.assertEqual(CatalogueCandidate.objects.get(trakt_id="2").import_status, "approved")
