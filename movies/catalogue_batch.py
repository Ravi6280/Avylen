from io import StringIO

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.management import call_command
from django.core.management.base import CommandError
from django.shortcuts import render

from movies.catalogue_discovery import _find_match
from movies.services.trakt import TraktAPIError, TraktClient


@staff_member_required
def catalogue_batch(request):
    query = request.GET.get("q", "").strip()
    results = []
    preview_output = ""
    selected_ids = []
    can_import = False

    if request.method == "POST":
        query = request.POST.get("q", "").strip()
        action = request.POST.get("action", "")
        selected_ids = request.POST.getlist("trakt_ids")

        if action not in ("batch_preview", "batch_import"):
            messages.error(request, "Invalid batch action.")

        elif not selected_ids:
            messages.error(request, "Select at least one movie.")

        elif len(selected_ids) > 10:
            messages.error(request, "A batch can contain at most 10 movies.")

        elif any(not value.isdigit() for value in selected_ids):
            messages.error(request, "Invalid Trakt movie ID.")

        elif len(set(selected_ids)) != len(selected_ids):
            messages.error(request, "Duplicate Trakt IDs selected.")

        else:
            try:
                if action == "batch_preview":
                    output = StringIO()
                    call_command(
                        "trakt_import_movie_batch",
                        *selected_ids,
                        stdout=output,
                        stderr=output,
                        no_color=True,
                    )
                    preview_output = output.getvalue()

                    request.session["catalogue_batch_preview_ids"] = selected_ids
                    can_import = True

                elif action == "batch_import":
                    approved_ids = request.session.get(
                        "catalogue_batch_preview_ids", []
                    )

                    if approved_ids != selected_ids:
                        messages.error(
                            request,
                            "Batch confirmation does not match the latest preview. "
                            "Preview the batch again."
                        )
                    else:
                        output = StringIO()
                        call_command(
                            "trakt_import_movie_batch",
                            *selected_ids,
                            apply=True,
                            stdout=output,
                            stderr=output,
                            no_color=True,
                        )
                        preview_output = output.getvalue()
                        request.session.pop(
                            "catalogue_batch_preview_ids", None
                        )
                        messages.success(
                            request,
                            "Batch import completed. New movies remain unpublished."
                        )

            except (CommandError, TraktAPIError, ValueError) as exc:
                messages.error(request, str(exc))
                request.session.pop("catalogue_batch_preview_ids", None)

            except Exception as exc:
                messages.error(request, f"Batch operation failed: {exc}")
                request.session.pop("catalogue_batch_preview_ids", None)

    if request.method == "GET" and query:
        try:
            client = TraktClient()
            raw_results = client.search(
                query,
                media_type="movie",
                limit=10,
            )

            for result in raw_results:
                item = result.get("movie") or {}
                ids = item.get("ids") or {}
                match, match_reason = _find_match("movie", ids)

                results.append({
                    "title": item.get("title") or "Unknown title",
                    "year": item.get("year"),
                    "trakt_id": str(ids.get("trakt") or ""),
                    "tmdb_id": ids.get("tmdb"),
                    "imdb_id": ids.get("imdb"),
                    "match": match,
                    "match_reason": match_reason,
                })

        except (TraktAPIError, ValueError) as exc:
            messages.error(request, str(exc))

    return render(
        request,
        "movies/catalogue_batch.html",
        {
            "query": query,
            "results": results,
            "preview_output": preview_output,
            "selected_ids": selected_ids,
            "can_import": can_import,
        },
    )
