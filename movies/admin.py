from .models import CatalogueCandidate
from django import forms
from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.utils.html import format_html
from django.db.models import Count, Exists, OuterRef, Q

from .models import (
    ArtworkAsset,
    ContentTag,
    Episode,
    ExternalTitleID,
    Genre,
    MetadataSource,
    Season,
    Title,
)


# --------------------------------------------------
# INLINES
# --------------------------------------------------

class SeasonInline(admin.TabularInline):
    model = Season
    extra = 0
    show_change_link = True
    fields = ("season_number", "name")
    ordering = ("season_number",)


class ExternalTitleIDInline(admin.TabularInline):
    model = ExternalTitleID
    extra = 0
    fields = ("provider", "media_type", "external_id")


class MetadataSourceInline(admin.TabularInline):
    model = MetadataSource
    extra = 0
    fields = (
        "provider",
        "external_id",
        "field_name",
        "source_url",
        "licence_name",
        "licence_url",
        "fetched_at",
    )
    readonly_fields = ("fetched_at",)


class ArtworkAssetInline(admin.TabularInline):
    model = ArtworkAsset
    extra = 0
    fields = (
        "asset_type",
        "source_name",
        "licence_name",
        "commercial_use_allowed",
        "status",
        "is_primary",
    )


class EpisodeInline(admin.TabularInline):
    model = Episode
    extra = 0
    fields = (
        "episode_number",
        "title",
        "runtime_minutes",
        "release_date",
    )
    ordering = ("episode_number",)


# --------------------------------------------------
# TITLE ADMIN
# --------------------------------------------------

class CatalogueReviewFilter(admin.SimpleListFilter):
    title = "Catalogue review"
    parameter_name = "catalogue_review"

    def lookups(self, request, model_admin):
        return (
            ("description", "Missing description"),
            ("release", "Missing release date"),
            ("genres", "Missing genres"),
            ("poster", "Missing approved poster"),
            ("backdrop", "Missing approved backdrop"),
            ("ready", "Complete review checklist"),
        )

    def queryset(self, request, queryset):
        value = self.value()

        if value == "description":
            return queryset.filter(Q(description="") | Q(description__isnull=True))

        if value == "release":
            return queryset.filter(release_date__isnull=True)

        if value == "genres":
            return queryset.filter(genre_count=0)

        if value == "poster":
            return queryset.filter(has_approved_poster=False)

        if value == "backdrop":
            return queryset.filter(has_approved_backdrop=False)

        if value == "ready":
            return queryset.filter(
                description__gt="",
                release_date__isnull=False,
                genre_count__gt=0,
                has_approved_poster=True,
                has_approved_backdrop=True,
            )

        return queryset

    

@admin.register(Title)
class TitleAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "content_type",
        "release_date",
        "description_status",
        "genre_status",
        "poster_status",
        "backdrop_status",
        "status",
        "is_published",
    )

    list_filter = (
        CatalogueReviewFilter,
        "content_type",
        "status",
        "is_featured",
        "is_published",
        "original_language",
    )

    search_fields = (
        "title",
        "original_title",
        "slug",
        "tmdb_id",
    )

    filter_horizontal = ("genres", "tags")
    readonly_fields = ("created_at", "updated_at")

    inlines = (
        SeasonInline,
        ExternalTitleIDInline,
        MetadataSourceInline,
        ArtworkAssetInline,
    )

    ordering = ("-created_at",)

    fieldsets = (
        ("Basic Information", {
            "fields": (
                "title",
                "original_title",
                "slug",
                "content_type",
                "tagline",
                "description",
            )
        }),
        ("Release Information", {
            "fields": (
                "release_date",
                "last_air_date",
                "runtime_minutes",
                "status",
                "age_certification",
            )
        }),
        ("Language and Classification", {
            "fields": (
                "original_language",
                "origin_country",
                "genres",
                "tags",
            )
        }),
        ("Artwork and Trailer", {
            "fields": (
                "poster_url",
                "backdrop_url",
                "trailer_youtube_id",
            )
        }),
        ("Ratings and Publishing", {
            "fields": (
                "average_rating",
                "is_featured",
                "is_published",
            )
        }),
        ("External Database", {
            "fields": ("tmdb_id",)
        }),
        ("Timestamps", {
            "fields": ("created_at", "updated_at"),
            "classes": ("collapse",),
        }),
    )

    def get_queryset(self, request):
        queryset = super().get_queryset(request)

        approved_artwork = ArtworkAsset.objects.filter(
            title_id=OuterRef("pk"),
            status=ArtworkAsset.Status.APPROVED,
            commercial_use_allowed=True,
            verified_at__isnull=False,
        )

        return queryset.annotate(
            genre_count=Count("genres", distinct=True),
            has_approved_poster=Exists(
                approved_artwork.filter(
                    asset_type=ArtworkAsset.AssetType.POSTER
                )
            ),
            has_approved_backdrop=Exists(
                approved_artwork.filter(
                    asset_type=ArtworkAsset.AssetType.BACKDROP
                )
            ),
        )

    @admin.display(description="Description")
    def description_status(self, obj):
        return "COMPLETE" if obj.description.strip() else "MISSING"

    @admin.display(description="Genres")
    def genre_status(self, obj):
        return "ASSIGNED" if obj.genre_count else "MISSING"

    @admin.display(description="Approved poster")
    def poster_status(self, obj):
        return "AVAILABLE" if obj.has_approved_poster else "MISSING"

    @admin.display(description="Approved backdrop")
    def backdrop_status(self, obj):
        return "AVAILABLE" if obj.has_approved_backdrop else "MISSING"


# --------------------------------------------------
# SEASON AND EPISODE ADMIN
# --------------------------------------------------

@admin.register(Season)
class SeasonAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "series",
        "season_number",
        "episode_count",
    )

    list_filter = ("season_number",)

    search_fields = (
        "name",
        "series__title",
    )

    ordering = ("series__title", "season_number")

    autocomplete_fields = ("series",)

    inlines = (EpisodeInline,)

    @admin.display(description="Episodes")
    def episode_count(self, obj):
        return obj.episodes.count()


@admin.register(Episode)
class EpisodeAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "season",
        "episode_number",
        "runtime_minutes",
        "release_date",
    )

    list_filter = (
        "season__series",
        "season__season_number",
    )

    search_fields = (
        "title",
        "description",
        "season__series__title",
    )

    ordering = (
        "season__series__title",
        "season__season_number",
        "episode_number",
    )

    autocomplete_fields = ("season",)


# --------------------------------------------------
# EXTERNAL IDs
# --------------------------------------------------

@admin.register(ExternalTitleID)
class ExternalTitleIDAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "provider",
        "media_type",
        "external_id",
    )

    list_filter = ("provider", "media_type")

    search_fields = (
        "title__title",
        "external_id",
    )

    autocomplete_fields = ("title",)


# --------------------------------------------------
# METADATA SOURCES
# --------------------------------------------------

@admin.register(MetadataSource)
class MetadataSourceAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "provider",
        "field_name",
        "licence_name",
        "fetched_at",
    )

    list_filter = (
        "provider",
        "licence_name",
    )

    search_fields = (
        "title__title",
        "external_id",
        "field_name",
    )

    readonly_fields = ("fetched_at",)

    autocomplete_fields = ("title",)


# --------------------------------------------------
# ARTWORK APPROVAL
# --------------------------------------------------

class ArtworkAssetAdminForm(forms.ModelForm):
    class Meta:
        model = ArtworkAsset
        fields = "__all__"

    def clean(self):
        cleaned_data = super().clean()

        status = cleaned_data.get("status")
        commercial_allowed = cleaned_data.get("commercial_use_allowed")
        licence_name = cleaned_data.get("licence_name")
        licence_url = cleaned_data.get("licence_url")
        source_url = cleaned_data.get("source_url")
        image_file = cleaned_data.get("image_file")
        image_url = cleaned_data.get("image_url")
        verified_at = cleaned_data.get("verified_at")

        if status == ArtworkAsset.Status.APPROVED:
            missing = []

            if not image_file and not image_url:
                missing.append("An image file or image URL is required.")

            if not commercial_allowed:
                missing.append("Commercial use must be explicitly allowed.")

            if not licence_name:
                missing.append("A licence name is required.")

            if not licence_url:
                missing.append("A licence URL is required.")

            if not source_url:
                missing.append("A source URL is required.")

            if not verified_at:
                missing.append("A verification date is required.")

            if missing:
                raise ValidationError(missing)

        return cleaned_data


@admin.register(ArtworkAsset)
class ArtworkAssetAdmin(admin.ModelAdmin):
    form = ArtworkAssetAdminForm

    list_display = (
        "title",
        "asset_type",
        "source_name",
        "licence_name",
        "commercial_use_allowed",
        "status",
        "is_primary",
        "verified_at",
    )

    list_filter = (
        "asset_type",
        "status",
        "commercial_use_allowed",
        "is_primary",
    )

    search_fields = (
        "title__title",
        "source_name",
        "licence_name",
        "creator",
    )

    autocomplete_fields = ("title",)

    readonly_fields = ("created_at",)

    fieldsets = (
        ("Title and Image", {
            "fields": (
                "title",
                "asset_type",
                "image_file",
                "image_url",
                "image_preview",
            )
        }),
        ("Source and Attribution", {
            "fields": (
                "source_name",
                "source_url",
                "creator",
                "attribution_text",
            )
        }),
        ("Licence Verification", {
            "fields": (
                "licence_name",
                "licence_url",
                "commercial_use_allowed",
                "verified_at",
            ),
            "description": (
                "Verify the actual licence and commercial-use rights "
                "before approving artwork. An image URL alone is not "
                "proof of permission."
            ),
        }),
        ("Approval", {
            "fields": (
                "status",
                "is_primary",
            )
        }),
        ("Timestamps", {
            "fields": ("created_at",),
            "classes": ("collapse",),
        }),
    )

    readonly_fields = ("created_at", "image_preview")
    @admin.display(description="Image preview")
    def image_preview(self, obj):
        if obj.image_file:
            try:
                image_url = obj.image_file.url
            except (ValueError, OSError):
                image_url = ""

        else:
            image_url = obj.image_url

        if not image_url:
            return "No image uploaded"

        return format_html(
            '<img src="{}" style="max-width:180px;'
            'max-height:240px;object-fit:contain;" />',
            image_url,
        )



    

# --------------------------------------------------
# GENRES AND TAGS
# --------------------------------------------------

@admin.register(Genre)
class GenreAdmin(admin.ModelAdmin):
    search_fields = ("name",)
    ordering = ("name",)


@admin.register(ContentTag)
class ContentTagAdmin(admin.ModelAdmin):
    search_fields = ("name",)
    ordering = ("name",)


# --------------------------------------------------
# CATALOGUE CANDIDATE STAGING
# --------------------------------------------------

@admin.register(CatalogueCandidate)
class CatalogueCandidateAdmin(admin.ModelAdmin):
    actions = (
        "approve_pending_candidates",
        "reject_candidates",
    )

    @admin.action(description="Approve selected pending candidates")
    def approve_pending_candidates(self, request, queryset):
        eligible = queryset.filter(import_status="pending")
        count = eligible.update(
            import_status="approved",
            matched_title=None,
            duplicate_reason="",
        )

        skipped = queryset.exclude(import_status="approved").count()

        self.message_user(
            request,
            f"{count} candidate(s) approved. "
            "No live catalogue records were imported. "
            f"Review other selected statuses separately.",
            level=messages.SUCCESS if count else messages.WARNING,
        )

    @admin.action(description="Reject selected pending/review candidates")
    def reject_candidates(self, request, queryset):
        eligible = queryset.filter(
            import_status__in=["pending", "needs_review"]
        )
        count = eligible.update(import_status="rejected")

        self.message_user(
            request,
            f"{count} candidate(s) rejected. "
            "Candidate records have been retained.",
            level=messages.SUCCESS if count else messages.WARNING,
        )

    list_display = (
        "title",
        "content_type",
        "trakt_id",
        "tmdb_id",
        "imdb_id",
        "import_status",
        "matched_title",
        "created_at",
    )

    list_filter = (
        "content_type",
        "import_status",
        "source_name",
    )

    search_fields = (
        "title",
        "original_title",
        "trakt_id",
        "tmdb_id",
        "imdb_id",
        "matched_title__title",
    )

    readonly_fields = (
        "created_at",
        "updated_at",
    )

    autocomplete_fields = ("matched_title",)

    ordering = ("-created_at",)

    fieldsets = (
        ("Candidate Information", {
            "fields": (
                "title",
                "original_title",
                "content_type",
                "release_date",
                "original_language",
                "genres",
            )
        }),
        ("External Identifiers", {
            "fields": (
                "trakt_id",
                "tmdb_id",
                "imdb_id",
            )
        }),
        ("Duplicate Review", {
            "fields": (
                "import_status",
                "matched_title",
                "duplicate_reason",
            )
        }),
        ("Source Information", {
            "fields": (
                "source_name",
                "source_url",
            )
        }),
        ("Collected Data", {
            "fields": (
                "metadata",
                "raw_data",
            ),
            "classes": ("collapse",),
        }),
        ("Timestamps", {
            "fields": (
                "created_at",
                "updated_at",
            ),
            "classes": ("collapse",),
        }),
    )


