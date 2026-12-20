import re
import unicodedata

from django.core.management.base import BaseCommand
from django.db import transaction

from movies.models import CatalogueCandidate, ExternalTitleID, Title


def normalize_title(value):
    """Normalize a title for conservative exact-name comparison."""
    if not value:
        return ""

    value = unicodedata.normalize("NFKD", value)
    value = "".join(
        char for char in value
        if not unicodedata.combining(char)
    )
    value = value.casefold()
    value = re.sub(r"[^\w\s]", " ", value)
    return " ".join(value.split())


def get_title_variants(obj):
    """Return normalized display and original title variants."""
    return {
        normalize_title(value)
        for value in (obj.title, obj.original_title)
        if normalize_title(value)
    }


def get_release_year(obj):
    release_date = getattr(obj, "release_date", None)
    return release_date.year if release_date else None


def title_year_match(first, second):
    """Match exact title variants without letting unknown years override known years."""
    first_names = get_title_variants(first)
    second_names = get_title_variants(second)

    if not first_names.intersection(second_names):
        return False

    first_year = get_release_year(first)
    second_year = get_release_year(second)

    # The candidate has a known year: the comparison record must
    # also have that same known year.
    if first_year is not None:
        return second_year == first_year

    # The candidate has no year. A same-title record is a review signal.
    return True

def find_existing_matches(candidate):
    """Find existing AVYLEN titles using IDs and title/year."""
    media_type = candidate.content_type
    matches = {}

    def add_matches(queryset, reason):
        for title in queryset:
            matches.setdefault(title.pk, set()).add(reason)

    # 1. Trakt identifier.
    if candidate.trakt_id:
        links = ExternalTitleID.objects.filter(
            provider="trakt",
            media_type=media_type,
            external_id=str(candidate.trakt_id),
        ).select_related("title")

        for link in links:
            matches.setdefault(link.title_id, set()).add("Trakt ID")

    # 2. TMDB identifier.
    if candidate.tmdb_id:
        add_matches(
            Title.objects.filter(
                content_type=media_type,
                tmdb_id=candidate.tmdb_id,
            ),
            "TMDB ID",
        )

        tmdb_links = ExternalTitleID.objects.filter(
            provider="tmdb",
            media_type=media_type,
            external_id=str(candidate.tmdb_id),
        ).select_related("title")

        for link in tmdb_links:
            matches.setdefault(link.title_id, set()).add("TMDB ID")

    # 3. IMDb identifier.
    if candidate.imdb_id:
        imdb_links = ExternalTitleID.objects.filter(
            provider="imdb",
            media_type=media_type,
            external_id=str(candidate.imdb_id),
        ).select_related("title")

        for link in imdb_links:
            matches.setdefault(link.title_id, set()).add("IMDb ID")

    # 4. Exact normalized title/year comparison.
    existing_titles = Title.objects.filter(content_type=media_type)

    for title in existing_titles.iterator():
        if title_year_match(candidate, title):
            year = get_release_year(title)
            year_text = str(year) if year else "year unknown"

            matches.setdefault(title.pk, set()).add(
                f"Title/year match ({year_text})"
            )

    return matches


def find_staged_matches(candidate):
    """Find staged candidates sharing IDs or matching title/year."""
    identifiers = {
        "trakt_id": str(candidate.trakt_id) if candidate.trakt_id else None,
        "tmdb_id": candidate.tmdb_id,
        "imdb_id": str(candidate.imdb_id) if candidate.imdb_id else None,
    }

    filters = [
        (field, value)
        for field, value in identifiers.items()
        if value is not None
    ]

    eligible_statuses = [
        CatalogueCandidate.ImportStatus.PENDING,
        CatalogueCandidate.ImportStatus.DUPLICATE,
        CatalogueCandidate.ImportStatus.NEEDS_REVIEW,
        CatalogueCandidate.ImportStatus.APPROVED,
    ]

    queryset = CatalogueCandidate.objects.filter(
        content_type=candidate.content_type,
        import_status__in=eligible_statuses,
    ).exclude(pk=candidate.pk)

    matches = []

    for other in queryset.iterator():
        shared = [
            field for field, value in filters
            if getattr(other, field) == value
        ]

        if title_year_match(candidate, other):
            year = get_release_year(other)
            year_text = str(year) if year else "year unknown"
            shared.append(f"title/year match ({year_text})")

        if shared:
            matches.append((other, shared))

    return matches


class Command(BaseCommand):
    help = "Check staged catalogue candidates for existing and staged duplicates."

    def add_arguments(self, parser):
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Save duplicate statuses. Without this flag, preview only.",
        )

    def handle(self, *args, **options):
        apply_changes = options["apply"]

        eligible_statuses = [
            CatalogueCandidate.ImportStatus.PENDING,
            CatalogueCandidate.ImportStatus.DUPLICATE,
            CatalogueCandidate.ImportStatus.NEEDS_REVIEW,
        ]

        candidates = CatalogueCandidate.objects.filter(
            import_status__in=eligible_statuses
        ).order_by("pk")

        totals = {
            "duplicate": 0,
            "needs_review": 0,
            "pending": 0,
        }

        self.stdout.write(
            self.style.WARNING(
                "\nDUPLICATE CHECK — "
                + ("APPLY MODE" if apply_changes else "DRY RUN")
            )
        )

        with transaction.atomic():
            for candidate in candidates.iterator():
                existing = find_existing_matches(candidate)
                staged = find_staged_matches(candidate)

                existing_ids = set(existing.keys())

                if len(existing_ids) > 1:
                    matched_title = None
                    status = CatalogueCandidate.ImportStatus.NEEDS_REVIEW

                    details = []
                    for title_id, reasons in existing.items():
                        title = Title.objects.get(pk=title_id)
                        details.append(
                            f"{title.title} (ID {title_id}: "
                            f"{', '.join(sorted(reasons))})"
                        )

                    reason = (
                        "Identifier/title conflict: different existing "
                        "titles matched: " + "; ".join(details)
                    )

                elif len(existing_ids) == 1:
                    title_id = next(iter(existing_ids))
                    title = Title.objects.get(pk=title_id)
                    reasons = sorted(existing[title_id])

                    identifier_reasons = [
                        item for item in reasons
                        if item in ("Trakt ID", "TMDB ID", "IMDb ID")
                    ]

                    if identifier_reasons:
                        matched_title = title
                        status = CatalogueCandidate.ImportStatus.DUPLICATE
                        reason = (
                            "Matched existing AVYLEN title using: "
                            + ", ".join(identifier_reasons)
                        )
                    else:
                        matched_title = None
                        status = CatalogueCandidate.ImportStatus.NEEDS_REVIEW
                        reason = (
                            f"Possible existing title match: {title.title}. "
                            + ", ".join(reasons)
                        )

                    if staged:
                        reason += (
                            f". Also shares identifiers/title with "
                            f"{len(staged)} staged candidate(s)."
                        )

                elif staged:
                    matched_title = None
                    status = CatalogueCandidate.ImportStatus.NEEDS_REVIEW

                    details = []
                    for other, fields in staged:
                        details.append(
                            f"Candidate #{other.pk} ({other.title}; "
                            f"shared: {', '.join(fields)})"
                        )

                    reason = "Possible staged duplicate: " + "; ".join(details)

                else:
                    matched_title = None
                    status = CatalogueCandidate.ImportStatus.PENDING
                    reason = ""

                totals[status] += 1

                self.stdout.write(
                    f"\n#{candidate.pk} {candidate.title} "
                    f"[{candidate.content_type}]"
                )
                self.stdout.write(f"  Result: {status}")

                if reason:
                    self.stdout.write(f"  Reason: {reason}")

                if apply_changes:
                    candidate.import_status = status
                    candidate.matched_title = matched_title
                    candidate.duplicate_reason = reason
                    candidate.save(update_fields=[
                        "import_status",
                        "matched_title",
                        "duplicate_reason",
                        "updated_at",
                    ])

        self.stdout.write("\n========== SUMMARY ==========")
        self.stdout.write(f"Duplicates: {totals['duplicate']}")
        self.stdout.write(f"Needs review: {totals['needs_review']}")
        self.stdout.write(f"Clean candidates: {totals['pending']}")

        if not apply_changes:
            self.stdout.write(
                self.style.WARNING(
                    "\nDRY RUN: Nothing was saved. "
                    "Use --apply only after reviewing the results."
                )
            )
        else:
            self.stdout.write(
                self.style.SUCCESS("\nDuplicate statuses saved.")
            )
