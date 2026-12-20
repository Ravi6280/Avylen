# AVYLEN architecture

This describes implemented source paths. See [PROJECT_STATUS.md](PROJECT_STATUS.md) for test coverage and limitations. Consult [AGENTS.md](AGENTS.md) before making changes.

## Django applications and frontend

| Area | Responsibility and entry points |
|---|---|
| config | settings.py selects configuration. urls.py mounts admin, movies at the root, accounts/ and watchlist/. Debug mode serves local media. |
| movies | Owns catalogue models, admin review, Trakt services, management commands, home, search, title detail, watch, rating and catalogue discovery/batch routes. See movies/urls.py and movies/views.py. |
| accounts | Registration, login, logout and profile routes under accounts/. |
| watchlist | User watchlist views and routes. The persistence model lives in movies. |
| recommendations | Separate movie and series inference modules called by movies/views.py. |
| ads | ads/templatetags/ad_tags.py provides ad_slot with an app-level slot template. |

Django renders templates/home.html and page templates under templates/movies, templates/accounts and templates/watchlist. Shared CSS lives in static/css/style.css. Inspect the view and template together when changing a page. The watch route alone does not establish production playback readiness.

## Data model

Defined in movies/models.py.

- Title represents either a movie or a series. It has a unique slug, an optional globally unique TMDB ID, publication state and many-to-many genres and content tags. Credit connects Title and Person by role.
- Title → Season → Episode uses foreign keys. Season numbers are unique per series and episode numbers per season. Season 0 can contain specials.
- ExternalTitleID belongs to a title and enforces uniqueness across provider, media type and external ID. MetadataSource records field-level source information. ArtworkAsset holds artwork and rights information for a title.
- UserRating and WatchlistItem each enforce one row per user/title pair.
- CatalogueCandidate stores identifiers, metadata, genres, raw source data, review state, duplicate reason and an optional matched title. It is separate from published content.

## Trakt and catalogue workflow

movies/services/trakt.py wraps Trakt API v2 in a requests session. It reads TRAKT_CLIENT_ID from the environment. Keep configuration private. The client handles HTTP errors, timeouts and response shape checks. Show details and season summaries use /shows/{id} and /shows/{id}/seasons. All episodes for a season use /shows/{id}/seasons/{number} with extended=full. A single episode has an additional /episodes/{episode} path.

The following are Django command names in movies/management/commands. Check --help and the implementation before execution.

1. **Discovery.** trakt_search, trakt_movie_preview and trakt_show_preview support inspection. Recheck provider IDs, title variants and year before staging.
2. **Staging writes data.** trakt_stage_candidate takes movie or show and a numeric ID. It checks for an existing staged Trakt ID, verifies the returned ID and creates a pending candidate. Trakt show maps to AVYLEN series.
3. **Duplicate review.** catalogue_check_duplicates defaults to preview. Applying it can change candidate states. It compares provider IDs and normalized display/original titles by media type. Known candidate years require equal years. Unknown candidate years permit name-only review signals. Staged comparisons include pending, duplicate, needs-review and approved records. Check other states separately when selecting a new test title.
4. **Manual decision.** movies/admin.py provides candidate approval and rejection actions. Review the exact selection. Candidate approval does not publish a title.
5. **Approved import.** import_approved_candidate requires approved status, rechecks provider IDs and duplicates, then calls trakt_import_movie or trakt_import_show with creation enabled. Default mode previews. Apply locks and rechecks candidate status inside an atomic transaction. It marks the candidate imported only after the child command succeeds.
6. **Publication.** Inspect unpublished records, relationships, metadata and rights manually before a separate publication decision.

Direct importers support --create for new unpublished records and --apply for writes. The series importer validates before saving, fills empty metadata fields, links genres by slug, records title provenance and creates or enriches seasons and episodes transactionally. It compares aired counts, excluding known future releases and excluding specials from the regular series count. See status for limitations. The separate import_catalogue, trakt_bulk_import and trakt_import_movie_batch commands are outside the single-candidate path. Do not assume they provide the same checks.

## Recommendations

**Movies.** recommendations/ml_engine.py caches MovieLens collaborative and content artifacts from ml_models. It checks dimensions and aligns model IDs with TMDB movie IDs. Personalization projects user ratings through the existing SVD, combines percentile-normalized collaborative and content scores using configurable alpha and excludes rated IDs. Similar-title lookup uses a lowercase title index, then maps results to published catalogue movies by TMDB ID. Check ambiguous names and model coverage during evaluation.

**Series.** recommendations/series_engine.py builds TF-IDF features from metadata including genres and tags and uses cosine similarity. Personalized scoring weighs positive and negative preferences from ratings and watchlist activity, blending affinity with popularity. Rated and watchlisted series are excluded from personalized results. Similar-series lookup compares the target with other published series. This engine operates independently of the movie artifacts.

## Artwork review

The ArtworkAsset admin form requires a file or image URL, explicit commercial permission, licence name and URL, source URL and verification date for approval. A human must verify the rights. These are form checks, so do not assume arbitrary ORM writes enforce them. movies/artwork.py filters for approved, commercially permitted, verified posters and backdrops. It prioritizes primary assets, then newer verification and creation dates, and prefers a local file URL. Artwork approval and title publication are separate decisions.
