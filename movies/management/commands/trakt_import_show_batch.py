from datetime import date

from django.core.management import BaseCommand, CommandError, call_command
from django.db import transaction

from movies.management.commands.catalogue_check_duplicates import (
    find_existing_matches, title_year_match,
)
from movies.models import CatalogueCandidate, Title
from movies.services.trakt import TraktAPIError, TraktClient


def overlaps(a, b):
    return (title_year_match(a, b) or title_year_match(b, a)
            or any(getattr(a, k) and getattr(a, k) == getattr(b, k)
                   for k in ("trakt_id", "tmdb_id", "imdb_id")))


class Command(BaseCommand):
    help = "Preview up to 15 Trakt shows. Apply requires approved candidates."

    def add_arguments(self, parser):
        parser.add_argument("ids", nargs="+", type=int)
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--stage", action="store_true", help="Stage missing candidates as pending.")
        mode.add_argument("--apply", action="store_true")

    def handle(self, *args, **options):
        ids = options["ids"]
        if len(ids) > 15 or min(ids) < 1 or len(set(ids)) != len(ids):
            raise CommandError("Provide 1–15 distinct positive Trakt IDs.")
        try:
            client = TraktClient()
            planned = []
            errors = []
            for key in ids:
                try:
                    item = self.check_show(client, str(key), planned, options["apply"])
                    planned.append(item)
                except (CommandError, ValueError, TraktAPIError) as exc:
                    errors.append(f"{key}: {exc}")
            if errors:
                raise CommandError("Batch blocked before writes:\n" + "\n".join(errors))
        except TraktAPIError as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(f"Preview passed for {len(planned)} series.")
        if options["stage"]:
            with transaction.atomic():
                for item in planned:
                    if item.pk:
                        continue
                    call_command("trakt_stage_candidate", "show", item.trakt_id, stdout=self.stdout)
                    saved = CatalogueCandidate.objects.get(
                        content_type="series", trakt_id=item.trakt_id, import_status="pending"
                    )
                    if (saved.tmdb_id != item.tmdb_id or saved.imdb_id != item.imdb_id
                            or saved.title != item.title or saved.release_date != item.release_date
                            or find_existing_matches(saved)):
                        raise CommandError(f"{item.title} changed. Staging rolled back.")
            self.stdout.write("Staging complete. Review pending candidates before approval.")
            return
        if not options["apply"]:
            return

        for item in planned:
            self.stdout.write(f"Applying candidate #{item.pk}: {item.title}")
            with transaction.atomic():
                locked = CatalogueCandidate.objects.select_for_update().get(pk=item.pk)
                if (locked.content_type != "series" or locked.trakt_id != item.trakt_id
                        or locked.tmdb_id != item.tmdb_id or locked.imdb_id != item.imdb_id):
                    raise CommandError(f"Candidate #{item.pk} changed. Review remaining IDs.")
                call_command("import_approved_candidate", str(item.pk), apply=True)
            self.stdout.write(f"Committed #{item.pk}. Omit committed IDs on retry.")

    def check_show(self, client, key, planned, apply):
        show = client.get_show(key)
        ids = show.get("ids") or {}
        if str(ids.get("trakt")) != key or not show.get("title"):
            raise CommandError("Missing title or mismatched Trakt ID.")
        aired = show.get("first_aired")
        item = CatalogueCandidate(
            title=show["title"], original_title=show.get("original_title") or "",
            content_type="series", trakt_id=key, tmdb_id=ids.get("tmdb"),
            imdb_id=ids.get("imdb"), release_date=date.fromisoformat(aired[:10]) if aired else None,
        )
        if find_existing_matches(item) or (
            item.tmdb_id and Title.objects.filter(tmdb_id=item.tmdb_id).exists()
        ):
            raise CommandError("Existing catalogue match.")
        if any(overlaps(item, other) for other in planned):
            raise CommandError("Duplicate inside batch.")
        matches = [c for c in CatalogueCandidate.objects.filter(content_type="series")
                   if overlaps(item, c)]
        if matches:
            candidate = matches[0]
            if (len(matches) != 1 or candidate.trakt_id != key
                    or candidate.tmdb_id != item.tmdb_id or candidate.imdb_id != item.imdb_id
                    or not title_year_match(item, candidate)
                    or candidate.import_status != "approved"):
                raise CommandError("Candidate conflict or pending review.")
            item.pk = candidate.pk
        elif apply:
            raise CommandError("No approved candidate.")
        state = f"approved #{item.pk}" if item.pk else "unstaged"
        self.stdout.write(f"{key} {item.title} ({show.get('year')}) {state}")
        call_command("trakt_import_show", key, create=True, apply=False,
                     stdout=self.stdout, stderr=self.stderr)
        return item
