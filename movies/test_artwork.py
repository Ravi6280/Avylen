from django.test import TestCase
from django.utils import timezone

from movies.artwork import get_approved_artwork
from movies.models import ArtworkAsset, Title


class ApprovedArtworkTests(TestCase):
    def setUp(self):
        self.title = Title.objects.create(
            title="AVYLEN Artwork Test",
            slug="avylen-artwork-test",
            content_type=Title.ContentType.MOVIE,
        )

    def create_asset(self, **overrides):
        values = {
            "title": self.title,
            "asset_type": ArtworkAsset.AssetType.POSTER,
            "image_url": "https://example.com/poster.jpg",
            "source_name": "Test Source",
            "status": ArtworkAsset.Status.PENDING,
            "commercial_use_allowed": False,
        }
        values.update(overrides)
        return ArtworkAsset.objects.create(**values)

    def test_pending_artwork_is_not_returned(self):
        self.create_asset()
        self.assertIsNone(get_approved_artwork(self.title))

    def test_rejected_artwork_is_not_returned(self):
        self.create_asset(status=ArtworkAsset.Status.REJECTED)
        self.assertIsNone(get_approved_artwork(self.title))

    def test_noncommercial_artwork_is_not_returned(self):
        self.create_asset(
            status=ArtworkAsset.Status.APPROVED,
            commercial_use_allowed=False,
            verified_at=timezone.now(),
        )
        self.assertIsNone(get_approved_artwork(self.title))

    def test_unverified_artwork_is_not_returned(self):
        self.create_asset(
            status=ArtworkAsset.Status.APPROVED,
            commercial_use_allowed=True,
            verified_at=None,
        )
        self.assertIsNone(get_approved_artwork(self.title))

    def test_approved_commercially_permitted_artwork_is_returned(self):
        asset = self.create_asset(
            status=ArtworkAsset.Status.APPROVED,
            commercial_use_allowed=True,
            verified_at=timezone.now(),
        )
        self.assertEqual(get_approved_artwork(self.title), asset)

    def test_primary_artwork_is_preferred(self):
        self.create_asset(
            status=ArtworkAsset.Status.APPROVED,
            commercial_use_allowed=True,
            verified_at=timezone.now(),
        )
        primary = self.create_asset(
            status=ArtworkAsset.Status.APPROVED,
            commercial_use_allowed=True,
            verified_at=timezone.now(),
            is_primary=True,
            image_url="https://example.com/primary.jpg",
        )
        self.assertEqual(get_approved_artwork(self.title), primary)

    def test_backdrop_is_selected_separately(self):
        backdrop = self.create_asset(
            asset_type=ArtworkAsset.AssetType.BACKDROP,
            status=ArtworkAsset.Status.APPROVED,
            commercial_use_allowed=True,
            verified_at=timezone.now(),
        )
        self.assertEqual(
            get_approved_artwork(
                self.title,
                ArtworkAsset.AssetType.BACKDROP,
            ),
            backdrop,
        )
