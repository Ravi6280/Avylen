from io import StringIO

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.management import call_command
from django.core.management.base import CommandError
from django.shortcuts import render

from movies.models import CatalogueCandidate, ExternalTitleID, Title
from movies.services.trakt import TraktClient, TraktAPIError


def _find_match(media_type, ids):
    db_type = "movie" if media_type == "movie" else "series"

    trakt_id = ids.get("trakt")
    tmdb_id = ids.get("tmdb")
    imdb_id = ids.get("imdb")

    if trakt_id:
        match = ExternalTitleID.objects.filter(
            provider="trakt",
            media_type=db_type,
            external_id=str(trakt_id),
        ).select_related("title").first()

        if match:
            return match.title, "Trakt ID"

    if tmdb_id:
        match = Title.objects.filter(
            content_type=db_type,
            tmdb_id=tmdb_id,
        ).first()

        if match:
            return match, "TMDB ID"

    if imdb_id:
        match = ExternalTitleID.objects.filter(
            provider="imdb",
            media_type=db_type,
            external_id=str(imdb_id),
        ).select_related("title").first()

        if match:
            return match.title, "IMDb ID"

    return None, None


@staff_member_required
def catalogue_discovery(request):
    query = request.GET.get("q", "").strip()
    media_type = request.GET.get("type", "movie")
    results = []
    operation_output = ""
    staged_candidate = None

    if media_type not in ("movie", "show"):
        media_type = "movie"

    if request.method == "POST":
        query = request.POST.get("q", "").strip()
        media_type = request.POST.get("type", "movie")
        action = request.POST.get("action", "")
        trakt_id = request.POST.get("trakt_id", "").strip()

        if media_type not in ("movie", "show"):
            messages.error(request, "Invalid content type.")
        elif not trakt_id.isdigit():
            messages.error(request, "Invalid Trakt ID.")
        elif action != "stage":
            messages.error(request, "Invalid action.")
        else:
            try:
                db_type = "movie" if media_type == "movie" else "series"

                existing_candidate = CatalogueCandidate.objects.filter(
                    content_type=db_type,
                    trakt_id=str(trakt_id),
                ).first()

                if existing_candidate:
                    staged_candidate = existing_candidate
                    messages.info(
                        request,
                        f"This title is already staged as candidate "
                        f"#{existing_candidate.pk}."
                    )
                else:
                    client = TraktClient()

                    if media_type == "movie":
                        detail = client.get_movie(trakt_id)
                    else:
                        detail = client.get_show(trakt_id)

                    ids = detail.get("ids") or {}
                    actual_id = str(ids.get("trakt") or trakt_id)

                    if actual_id != trakt_id:
                        raise ValueError("Trakt ID verification failed.")

                    selected_title = detail.get("title") or "Unknown title"
                    match, match_reason = _find_match(media_type, ids)

                    if match:
                        messages.warning(
                            request,
                            f"Existing AVYLEN title found via "
                            f"{match_reason}: {match.title}. "
                            "The candidate will be staged for review; "
                            "the live title will not be modified."
                        )

                    output = StringIO()
                    call_command(
                        "trakt_stage_candidate",
                        media_type,
                        trakt_id,
                        stdout=output,
                        stderr=output,
                        no_color=True,
                    )
                    operation_output = output.getvalue()

                    staged_candidate = CatalogueCandidate.objects.filter(
                        content_type=db_type,
                        trakt_id=str(trakt_id),
                    ).order_by("-created_at").first()

                    if staged_candidate:
                        messages.success(
                            request,
                            f"Candidate #{staged_candidate.pk} staged: "
                            f"{selected_title}. Live catalogue unchanged."
                        )
                    else:
                        messages.warning(
                            request,
                            "Staging command completed, but the candidate "
                            "could not be retrieved. Check command output."
                        )

            except (TraktAPIError, CommandError, ValueError) as exc:
                messages.error(request, str(exc))
            except Exception as exc:
                messages.error(request, f"Staging operation failed: {exc}")

    # Search after both GET and POST so results remain visible after staging.
    if query:
        try:
            client = TraktClient()
            raw_results = client.search(
                query,
                media_type=media_type,
                limit=10,
            )

            db_type = "movie" if media_type == "movie" else "series"

            for result in raw_results:
                item = result.get(media_type) or {}
                ids = item.get("ids") or {}
                match, match_reason = _find_match(media_type, ids)

                result_trakt_id = ids.get("trakt")
                existing_candidate = None

                if result_trakt_id:
                    existing_candidate = CatalogueCandidate.objects.filter(
                        content_type=db_type,
                        trakt_id=str(result_trakt_id),
                    ).first()

                results.append({
                    "title": item.get("title") or "Unknown title",
                    "year": item.get("year"),
                    "trakt_id": result_trakt_id,
                    "tmdb_id": ids.get("tmdb"),
                    "imdb_id": ids.get("imdb"),
                    "match": match,
                    "match_reason": match_reason,
                    "already_staged": existing_candidate,
                })

        except (TraktAPIError, ValueError) as exc:
            messages.error(request, str(exc))

    return render(request, "movies/catalogue_discovery.html", {
        "query": query,
        "media_type": media_type,
        "results": results,
        "operation_output": operation_output,
        "staged_candidate": staged_candidate,
    })
