
from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Genre(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(unique=True)

    def __str__(self):
        return self.name


class ContentTag(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(unique=True)

    def __str__(self):
        return self.name


class Title(models.Model):

    class ContentType(models.TextChoices):
        MOVIE = "movie", "Movie"
        SERIES = "series", "TV Series"

    class Status(models.TextChoices):
        RELEASED = "released", "Released"
        UPCOMING = "upcoming", "Upcoming"
        RETURNING = "returning", "Returning Series"
        ENDED = "ended", "Ended"
        CANCELED = "canceled", "Canceled"
        IN_PRODUCTION = "in_production", "In Production"
        PLANNED = "planned", "Planned"

    title = models.CharField(max_length=255)
    original_title = models.CharField(max_length=255, blank=True)
    slug = models.SlugField(unique=True)

    content_type = models.CharField(
        max_length=10,
        choices=ContentType.choices
    )

    # Preserve this field for the existing MovieLens ML integration.
    tmdb_id = models.PositiveIntegerField(
        unique=True,
        null=True,
        blank=True,
        help_text="Verified TMDB movie ID used by the existing ML model"
    )

    tagline = models.CharField(max_length=500, blank=True)
    description = models.TextField(blank=True)

    release_date = models.DateField(null=True, blank=True)
    last_air_date = models.DateField(null=True, blank=True)

    original_language = models.CharField(
        max_length=10,
        blank=True,
        help_text="Original language code, e.g. en, hi, ko, ja"
    )

    origin_country = models.CharField(
        max_length=100,
        blank=True,
        help_text="Country or region of origin"
    )

    age_certification = models.CharField(
        max_length=30,
        blank=True,
        help_text="e.g. U, UA 16+, PG-13, TV-MA"
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        blank=True
    )

    poster_url = models.URLField(max_length=1000, blank=True)
    backdrop_url = models.URLField(max_length=1000, blank=True)
    trailer_youtube_id = models.CharField(max_length=50, blank=True)

    runtime_minutes = models.PositiveIntegerField(
        null=True,
        blank=True
    )

    genres = models.ManyToManyField(
        Genre,
        related_name="titles",
        blank=True
    )

    tags = models.ManyToManyField(
        ContentTag,
        related_name="titles",
        blank=True
    )

    average_rating = models.DecimalField(
        max_digits=3,
        decimal_places=1,
        default=0
    )

    is_featured = models.BooleanField(default=False)
    is_published = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["content_type", "is_published"]),
            models.Index(fields=["title"]),
            models.Index(fields=["original_language"]),
            models.Index(fields=["origin_country"]),
        ]

    def __str__(self):
        return f"{self.title} ({self.get_content_type_display()})"


class ExternalTitleID(models.Model):

    class Provider(models.TextChoices):
        TMDB = "tmdb", "The Movie Database"
        TRAKT = "trakt", "Trakt"
        IMDB = "imdb", "IMDb"
        TVDB = "tvdb", "The TV Database"
        ANILIST = "anilist", "AniList"
        MAL = "mal", "MyAnimeList"
        OTHER = "other", "Other"

    class MediaType(models.TextChoices):
        MOVIE = "movie", "Movie"
        SERIES = "series", "TV Series"

    title = models.ForeignKey(
        Title,
        on_delete=models.CASCADE,
        related_name="external_ids"
    )

    provider = models.CharField(
        max_length=20,
        choices=Provider.choices
    )

    media_type = models.CharField(
        max_length=10,
        choices=MediaType.choices
    )

    external_id = models.CharField(max_length=100)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "media_type", "external_id"],
                name="unique_external_title_identifier"
            )
        ]

    def __str__(self):
        return f"{self.provider}: {self.external_id} ({self.media_type})"


class Person(models.Model):
    name = models.CharField(max_length=200)
    profile_url = models.URLField(max_length=1000, blank=True)

    def __str__(self):
        return self.name


class Credit(models.Model):

    class Role(models.TextChoices):
        ACTOR = "actor", "Actor"
        DIRECTOR = "director", "Director"
        WRITER = "writer", "Writer"
        PRODUCER = "producer", "Producer"

    title = models.ForeignKey(
        Title,
        on_delete=models.CASCADE,
        related_name="credits"
    )

    person = models.ForeignKey(
        Person,
        on_delete=models.CASCADE,
        related_name="credits"
    )

    role = models.CharField(max_length=20, choices=Role.choices)
    character_name = models.CharField(max_length=200, blank=True)

    class Meta:
        unique_together = ("title", "person", "role")

    def __str__(self):
        return f"{self.person} - {self.role}"


class Season(models.Model):
    series = models.ForeignKey(
        Title,
        on_delete=models.CASCADE,
        related_name="seasons"
    )

    season_number = models.PositiveIntegerField()
    name = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["season_number"]
        unique_together = ("series", "season_number")

    def __str__(self):
        return f"{self.series.title} - Season {self.season_number}"


class Episode(models.Model):
    season = models.ForeignKey(
        Season,
        on_delete=models.CASCADE,
        related_name="episodes"
    )

    episode_number = models.PositiveIntegerField()
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)

    runtime_minutes = models.PositiveIntegerField(
        null=True,
        blank=True
    )

    release_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["episode_number"]
        unique_together = ("season", "episode_number")

    def __str__(self):
        return f"{self.season} - Episode {self.episode_number}"


class UserRating(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE
    )

    title = models.ForeignKey(
        Title,
        on_delete=models.CASCADE,
        related_name="user_ratings"
    )

    rating = models.DecimalField(
        max_digits=2,
        decimal_places=1,
        validators=[
            MinValueValidator(Decimal("0.5")),
            MaxValueValidator(Decimal("5.0")),
        ],
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "title")
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} - {self.title}: {self.rating}"


class WatchlistItem(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE
    )

    title = models.ForeignKey(
        Title,
        on_delete=models.CASCADE,
        related_name="watchlisted_by"
    )

    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "title")
        ordering = ["-added_at"]

    def __str__(self):
        return f"{self.user} - {self.title}"

class MetadataSource(models.Model):
    """Records the origin and licence context of individual metadata fields."""

    class Provider(models.TextChoices):
        AVYLEN = "avylen", "AVYLEN Original"
        TRAKT = "trakt", "Trakt"
        WIKIDATA = "wikidata", "Wikidata"
        OTHER = "other", "Other"

    title = models.ForeignKey(
        Title,
        on_delete=models.CASCADE,
        related_name="metadata_sources",
    )
    provider = models.CharField(
        max_length=20,
        choices=Provider.choices,
    )
    external_id = models.CharField(max_length=150, blank=True)
    field_name = models.CharField(max_length=100)
    source_url = models.URLField(max_length=1000, blank=True)
    licence_name = models.CharField(max_length=150, blank=True)
    licence_url = models.URLField(max_length=1000, blank=True)
    notes = models.TextField(blank=True)
    fetched_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fetched_at"]
        indexes = [
            models.Index(fields=["provider", "field_name"]),
        ]

    def __str__(self):
        return f"{self.title.title}: {self.provider} / {self.field_name}"


class ArtworkAsset(models.Model):
    """Artwork with separately recorded commercial-use permission."""

    class AssetType(models.TextChoices):
        POSTER = "poster", "Poster"
        BACKDROP = "backdrop", "Backdrop"
        LOGO = "logo", "Logo"
        THUMBNAIL = "thumbnail", "Thumbnail"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending Review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        EXPIRED = "expired", "Expired"

    title = models.ForeignKey(
        Title,
        on_delete=models.CASCADE,
        related_name="artwork_assets",
    )
    asset_type = models.CharField(
        max_length=20,
        choices=AssetType.choices,
    )
    image_file = models.ImageField(
        upload_to="artwork/%Y/%m/",
        blank=True,
    )
    image_url = models.URLField(
        max_length=1000,
        blank=True,
    )
    source_name = models.CharField(max_length=200)
    source_url = models.URLField(max_length=1000, blank=True)
    creator = models.CharField(max_length=200, blank=True)
    licence_name = models.CharField(max_length=150, blank=True)
    licence_url = models.URLField(max_length=1000, blank=True)
    commercial_use_allowed = models.BooleanField(default=False)
    attribution_text = models.TextField(blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    is_primary = models.BooleanField(default=False)
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["title", "asset_type", "status"]),
        ]

    def __str__(self):
        return f"{self.title.title}: {self.get_asset_type_display()}"

    @property
    def is_safe_to_display(self):
        return (
            self.status == self.Status.APPROVED
            and self.commercial_use_allowed
            and self.verified_at is not None
        )

class CatalogueCandidate(models.Model):
    """Staging record for curated movie and series catalogue imports."""

    class ImportStatus(models.TextChoices):
        PENDING = "pending", "Pending Review"
        DUPLICATE = "duplicate", "Duplicate"
        NEEDS_REVIEW = "needs_review", "Needs Review"
        APPROVED = "approved", "Approved"
        IMPORTED = "imported", "Imported"
        REJECTED = "rejected", "Rejected"

    class ContentType(models.TextChoices):
        MOVIE = "movie", "Movie"
        SERIES = "series", "TV Series"

    title = models.CharField(max_length=255)
    original_title = models.CharField(max_length=255, blank=True)

    content_type = models.CharField(
        max_length=10,
        choices=ContentType.choices,
    )

    # External identifiers are optional in staging.
    # Duplicates are deliberately allowed here so they can be detected.
    trakt_id = models.CharField(max_length=100, null=True, blank=True)
    tmdb_id = models.PositiveIntegerField(null=True, blank=True)
    imdb_id = models.CharField(max_length=100, null=True, blank=True)

    release_date = models.DateField(null=True, blank=True)
    original_language = models.CharField(max_length=10, blank=True)

    # Structured metadata collected during discovery.
    metadata = models.JSONField(default=dict, blank=True)
    genres = models.JSONField(default=list, blank=True)
    raw_data = models.JSONField(default=dict, blank=True)

    import_status = models.CharField(
        max_length=20,
        choices=ImportStatus.choices,
        default=ImportStatus.PENDING,
    )

    matched_title = models.ForeignKey(
        "Title",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="catalogue_candidates",
    )

    duplicate_reason = models.TextField(blank=True)

    source_name = models.CharField(max_length=100, blank=True)
    source_url = models.URLField(max_length=1000, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["content_type", "import_status"]),
            models.Index(fields=["trakt_id"]),
            models.Index(fields=["tmdb_id"]),
            models.Index(fields=["imdb_id"]),
        ]

    def __str__(self):
        return f"{self.title} ({self.get_content_type_display()})"
