# AVYLEN project status

**D1 — Render preparation complete locally.** requirements.txt is UTF-8 with requests pinned. render.yaml defines a free Python service with manual deploys, WhiteNoise collection, Gunicorn, a generated secret and an externally supplied DATABASE_URL. Render hostname handling and /health/ passed local production-mode smoke checks with dummy settings. Linux Python 3.13 pip resolution passed in dry-run mode. Django reported W005 and W021; review domain scope before enabling subdomain HSTS or preload. No live deployment, push or database migrations performed.

**D2 — local pre-push validation passed.** Render JSON schema validation passed. Clean 123-file snapshot tested on Windows with existing Python 3.10 dependencies, dummy production settings and isolated SQLite for tests. Static collection, CSS, process health, migration consistency and all 68 movies tests passed. W005 and W021 remain. Pattern checks found no apparent live credentials. Keep .vscode and unrelated untracked files out of Git.

**D3 — GitHub handoff.** Target Ravi6280/Avylen on main. Check the Render build check workflow for the pushed commit before deployment. It tests Ubuntu with .python-version, Gunicorn, CSS and process health. D4 requires hosted PostgreSQL. Apply migrations and transfer reviewed catalogue data separately before public use. No local posters, uploads or ML artifacts in Git. Production playback and ad placeholders remain disabled.

**Personal posters integrated.** Refresh with manage.py prepare_posters --personal. The local personal_posters.json index stores paths only. Loopback requests with DEBUG on and ADS_ENABLED off use TMDB images when approved posters are absent. Local search rendered 348 movie and 149 series URLs. Six sample images and the credits logo returned HTTP 200. Test entries #1–3 use title covers. All 66 movies tests passed on SQLite. No artwork approvals changed. Keep commercial licensing and manual review separate.

**All 500 titles published.** Parallel Worlds (#3) and Preacher (#151) were published by owner request. Both passed local anonymous search and detail checks. External deployment unverified.

**500-title storage target reached.** Combined movie operation published 201 new movies (candidates #182–382, titles #315–515) from the first 244 Trakt all-time most-watched ranks. Skipped 42 already linked or staged and one slug/date exclusion. All 21 preview groups passed. Verified IDs, metadata, genres, genre provenance, local anonymous search and detail pages. No approved verified commercial posters for this batch. External deployment unverified.

**Series goal reached — Batches 8–10 published together.** Candidates #140–181, titles #273–314. Selected 42 eligible series from Trakt all-time watcher ranks 71–117. Added 244 seasons, 3,231 regular episode records and 524 specials. Missing air dates for 175 specials and one ONE PIECE season 3 record. All runtimes present. All 42 passed local anonymous search and detail checks. No approved verified commercial posters for these titles. External deployment unverified.

**Batch 7 published.** Candidates #125–139, titles #258–272. Added 124 season records, 1,877 regular episodes and 421 specials. Missing dates for 33 Arrow specials and one MobLand season 3 episode. All 15 passed local anonymous search and detail checks. No approved verified commercial posters for this batch. External deployment unverified.

**Batch 6 published.** Candidates #110–124, titles #243–257. Added 113 season records, 1,485 regular episode records and 472 specials. Missing air dates for 256 specials and 10 South Park season 30 records. All 15 passed local anonymous search and detail checks. No approved verified commercial posters for this batch. External deployment unverified.

**Batch 5 published.** Candidates #95–109, titles #228–242. Selected by Trakt all-time watcher count after excluding duplicates. Added 97 season records, 1,151 regular episode records and 438 specials (60 undated). All 15 passed local anonymous search and detail checks. No approved verified commercial posters for this batch. External deployment unverified.

**Batch 4 published.** Candidates #80–94, titles #213–227. Added 49 seasons, 325 regular episode records and 104 specials. Eight Wednesday season 3 records lack air dates. All 15 passed local anonymous search and detail checks. No approved verified commercial posters for this batch. External deployment unverified.

**Batch 3 published.** Candidates #65–79, titles #198–212. Added 66 seasons, 644 regular episodes and 444 specials (306 for Game of Thrones). One undated Mr. Robot special. All 15 passed local anonymous search and detail checks. No approved verified commercial posters. External deployment unverified.

**Phase 2F — Batch 2 imported and published by owner request.** Candidates #50–64 map to titles #183–197. Added 15 series, 63 seasons and 788 episodes. Anonymous local search and detail checks passed for all 15. The Office has 13 undated specials. No approved verified commercial posters for Batch 2. External deployment unverified. First attempt rolled back on stale verification data, so IDs have gaps.

Batch 1 was also published and passed local search and detail checks.

Candidates #20–34 are imported, corresponding to titles #153–167 in order. The authorized run wrapped the batch in one outer PostgreSQL transaction. Verified all identifiers, genre links and provenance, season numbers and episode counts against the preview. All 126 episodes had titles, runtimes and dates. Historical preview command (do not rerun):

~~~powershell
& .\.venv\Scripts\python.exe -B manage.py trakt_import_show_batch 145186 165792 144923 196851 4589 16926 153275 130010 134526 157085 150532 123112 212240 167958 158857
~~~

Do not restage. Future batches require separate authorization. The standalone command commits per series. All 60 movies tests passed on isolated SQLite including five batch tests. PostgreSQL concurrent writes remain untested.

Start with [AGENTS.md](AGENTS.md). See [architecture](ARCHITECTURE.md) for implementation details and the [roadmap](ROADMAP.md) for proposed work.

## Verified environment

Windows 11 and PowerShell are the owner's development setup. The verified root is D:\Avylen. Use D:\Avylen\.venv\Scripts\python.exe (Python 3.10.4). Django 5.2.19 runs against PostgreSQL avylen_db here. The project registers Django REST Framework and local apps accounts, movies, recommendations, watchlist and ads. A SQLite fallback exists in config/settings.py. Check the actual connection before assuming a backend.

The sandbox previously denied access to the user-local Python installation. Both the base and virtual environment interpreters worked with normal Windows user access. No environment repair was necessary.

## Catalogue snapshot

The owner authorized publication of the remaining 137 movies. All 137 appeared in anonymous local search and returned HTTP 200 on detail pages. PostgreSQL totals verified after commit. External deployment unverified.

| Type | Total | Published | Unpublished |
|---|---:|---:|---:|
| Movies | 350 | 350 | 0 |
| Series | 150 | 150 | 0 |
| Total | 500 | 500 | 0 |

There are 786 seasons and 12,165 episodes. The table below shows the pre-batch baseline.

| Title ID | Series | Published | Seasons | Episodes |
|---:|---|---|---:|---:|
| 3 | Parallel Worlds | No | 1 | 2 |
| 14 | Breaking Bad | Yes | 6 | 72 |
| 151 | Preacher | No | 5 | 61 |
| | Total | | 12 | 135 |

Series candidate #19, Breaking Bad, is marked duplicate and linked to title #14. Phase 2C confirmed matching Trakt, TMDB and IMDb IDs. Do not reimport it.

Phase 2E staged Chernobyl (2019) once as pending series candidate #20. Identifier and title/year checks found no conflicts before or after staging. Trakt returned Drama, ended, one season and five episodes. Candidate rows increased from four to five across all types. Titles, seasons and episodes stayed at 152, 12 and 135. The priority target is 350 movies and 150 series.

## Completed work and evidence

- **2B — implemented and tested.** The Trakt season list of episodes uses GET /shows/{id}/seasons/{season}?extended=full. Six mocked service tests passed. Live read-only checks for Breaking Bad (1388) returned seasons 0–5 and seven season 1 episodes.
- **2C — verified read-only.** Selected Chernobyl (2019), Trakt 145186, TMDB 87108, IMDb tt7366338. Trakt returned ended status, drama, one regular season, five episodes and no specials. No identifier or normalized title/year matches were found in titles, external IDs or candidates at that time. Repeat checks before staging.
- **2D — implemented and tested.** Series imports preview and add normalized genres with field provenance. Both modes validate season and episode numbers, duplicates, season membership and reported aired counts. Tests cover unpublished creation, preview reads, rollback and candidate failure.
- **Last recorded run, Phase 2D.** All 55 movies-app tests passed (22 importer, 6 service, 20 view/form, 7 artwork). Django check passed and makemigrations --check --dry-run reported no changes. Tests used isolated in-memory SQLite. This was not a full-project or PostgreSQL test run. The documentation session refreshed statistics and inspected source without rerunning tests.

## Open issues and next action

- Missing aired counts produce warnings. Episodes without reliable dates count as available with a warning. Completeness cannot always be proven. Review warnings before applying.
- MetadataSource tracks title fields and genre additions. Individual season and episode changes lack equivalent field-level provenance.
- PostgreSQL row locking and concurrent imports remain unverified. Some duplicate and identifier checks occur before locks or writes. The direct importer has narrower matching than the approved-candidate workflow.
- Confirm image rights and attribution requirements before authorized poster staging. prepare_posters defaults to preview, accepts repeated --title-id and uses --stage to create pending URLs only. Never auto-approve.
