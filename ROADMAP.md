# AVYLEN roadmap

See [current evidence](PROJECT_STATUS.md) and [operating rules](AGENTS.md). Milestones below describe proposed work. They grant no permission to change data, publish content or deploy.

## Completed foundation

- **2B — Trakt endpoint.** Corrected season episode retrieval and verified it with service tests and a live read-only lookup.
- **2C — Selection.** Audited catalogue counts and selected Chernobyl (2019).
- **2D — Series importer hardening.** Added genre linking, provenance, completeness checks and isolated regression coverage. PostgreSQL concurrency remains open.

## Current phase — 2F series batch testing

All 350 movies and 150 series published by owner request. Local personal-use TMDB posters integrated for 497 matched titles. Three test titles have text covers. Verify rights and review approved artwork separately before commercial launch.

## 2E controlled series testing

Candidate #20 completed all steps through Batch 1. Do not stage again.

1. Refresh Chernobyl (Trakt 145186) via read-only requests. Recheck all identifiers, normalized title/year, all candidate states and the catalogue baseline. Stop on conflicts.
2. With explicit authorization, stage only this series. Record the returned candidate ID and review the raw metadata, genre and episode expectations. Preview duplicate detection. Stop for manual review.
3. After an authorized approval, preview import_approved_candidate for that ID. Confirm one proposed unpublished title, Drama, one regular season and five episodes if the source is unchanged. Investigate warnings and discrepancies. Confirm the preview preserved records and status.
4. Only after separate live import authorization, apply to the reviewed candidate and audit before/after counts, identifiers, provenance, season links, episode dates and runtimes, candidate status and unpublished state. Leave publication and artwork for manual review.

## Planned milestones

| Milestone | Evidence needed before moving on |
|---|---|
| Catalogue safeguards and audit | Exercise conflicts, rollback and concurrent candidate processing on disposable PostgreSQL. Audit duplicate IDs, missing metadata, orphan relationships and incomplete seasons. Decide whether to extend provenance. |
| Catalogue growth (first priority) | Target 350 movies and 150 series. Track stored and published counts separately. Confirm the publication target with the owner. Review increments and obtain approval before bulk operations. |
| Artwork management | Track missing, pending and verified assets. Review licence evidence manually and check frontend fallbacks. |
| Recommendation quality | Measure catalogue coverage, cold starts, relevance and exclusions separately for movies and series. Establish baselines before tuning. Model changes require approval. |
| Frontend completion | Verify responsive layouts, accessibility, discovery, details, account, watchlist and watch flows, including empty and error states. |
| Performance and security testing | Agree on performance budgets, measure query counts and latency, and review permissions, publishing controls, secrets handling and Django deployment settings. |
| Production deployment | Select hosting and storage, rehearse database backup and restore, validate staging, monitoring and rollback, then obtain deployment approval. |
| Private beta | Invite an authorized cohort, collect feedback, triage defects and verify fixes. |
| Public launch | Review beta outcomes, catalogue rights, reliability and operations. Obtain launch approval and monitor after release. |

No release dates, hosting provider or launch thresholds are confirmed here.
