# Public Research Data Manager

Status: `COMPLETE`

The Public Data workspace at `http://127.0.0.1:8766/public-data` manages
owner-triggered public YouTube observations for Research System.

## Owner Flow

1. Save a YouTube Data API key in the Research-owned Windows secure store.
2. Define the research purpose.
3. Write the research questions.
4. Choose where the results will be used.
5. Add existing sources, owner-supplied sources, or find API candidates.
6. Explain why each source is included and which question it supports.
7. Review the public data categories, exclusions, threshold, budget, and scope.
8. Confirm the Research Plan.
9. Start one bounded collection from the confirmed plan.
10. Review the dataset purpose, lineage, coverage, and missing data.
11. Open the dataset in Research Modes or export it.

A dataset is not the conclusion. It is a bounded body of public observations
created for a recorded purpose. Research does not automatically choose a niche,
score sources, generate recommendations, create a Research Brief, write a
script, create jobs beyond the confirmed collection, or hand off to YouTube
Auto.

For an owner-supplied corpus, use **Bulk URL Import**:

1. Paste one public channel/video reference per line, or load a bounded UTF-8
   TXT/CSV file and select the CSV identity column when required.
2. Review the provider-free local parse preview, invalid rows, and local
   duplicates.
3. Explicitly resolve channel handles/IDs and video IDs through a bounded
   official identity-resolution action. Resolution does not collect catalogs.
4. Review canonical duplicates, channel/direct-video counts, candidate catalog
   limit, optional playlists, request estimate, and hard request budget.
5. Keep, change, or disable the default `minimum_public_views = 1000` inclusion
   filter. When enabled, only videos with exposed `viewCount > threshold` enter
   the full corpus; equality does not pass.
6. Type `CONFIRM_BULK_PUBLIC_COLLECTION` to start one durable mixed-seed job.

## Owner Interface Map

The post-acceptance Public Data interface is organized by task:

- Start research -> New Research
- Review plans -> Research Plans
- Add source -> Sources
- Thu dữ liệu -> starts from a confirmed Research Plan; raw controls stay under Công cụ kỹ thuật
- Check progress -> Jobs
- Download ZIP -> Datasets & Export
- Use with external ChatGPT -> Research Modes
- Manage API key -> Settings

The default `/public-data` route is an overview. It shows readiness, recent
Research Plans, source counts, collection activity, the latest published
dataset purpose, and a deterministic next action. API-key input fields, raw
collection forms, raw job tables, technical IDs, and hashes are kept in their
task sections or collapsed audit details.

New owner-triggered collection starts at
`/public-data/research-plans/new`. The plan record uses
`public_research_plan/1.0.0` and stores objective, questions, source strategy,
source rationale, requested public data, excluded data, scope, request budget,
threshold rule, intended downstream use, confirmation, lifecycle state, job
lineage, dataset lineage, and a no-analysis declaration. Lifecycle states are
`DRAFT`, `READY_FOR_REVIEW`, `CONFIRMED`, `COLLECTING`, `PARTIAL`,
`COMPLETED`, `CANCELLED`, and `BLOCKED`.

After confirmation, the revision is frozen. A collection job references the
confirmed plan identity and revision, and new datasets include
`research_plan_lineage.json`. Changing source, scope, threshold, or budget
requires saving and confirming a new revision. Historical jobs remain readable
without fabricated plans.

The threshold is a neutral technical inclusion filter. It does not classify a
video as viral, successful, high-performing, or an outlier. Missing public view
counts remain unavailable, not zero. Direct-video seeds never expand into the
owning channel catalog; channel seeds support latest 25, 50, 100, or all public
uploads within the confirmed page and request limits. Public playlists and
bounded membership are disabled by default.

Registration never starts collection. Job phase, bounded request/retry/page
counters, resource counts, and safe cursor boundaries are persisted while a
collection runs. Partial or cancelled jobs retain an atomic technical
checkpoint when resume is safe. Resume is a separate owner action linked to the
original job and dataset lineage; it preserves consumed counters and cannot
exceed the original request, page, or result limits.

## Data Boundary

The manager uses only the official YouTube Data API and classifies datasets as
`PUBLIC`. It can preserve public channel, video, playlist, playlist-membership,
search-order, thumbnail-URL, and timestamped public-statistics observations.
Hidden or unavailable values remain missing and are never converted to zero.

The manager does not use Learning credentials, OAuth, cookies, scraping,
YouTube Studio, media, captions, transcripts, comments, private competitor
analytics, embedded AI, automatic analysis, Research Brief creation, Content
Workflow, Production Packages, or YouTube Auto.

Comments are intentionally deferred. Collection is owner-triggered only; there
is no scheduler or background polling.

## Persistence

Runtime data is stored under the canonical Research runtime in
`public_research_data/`, outside tracked source files. Each dataset is published
by atomic directory replacement and contains the Milestone 1
`dataset_manifest`, `coverage_report`, and `collection_job_record` contracts,
portable CSV tables, technical request/page metadata, missing declarations,
data dictionary, and checksums.

Bulk datasets preserve every input row in `input_seeds.csv` and add
`input_errors.csv` when needed. Qualifying full records are stored in
`channels.csv`, `channel_statistics_snapshots.csv`, `videos.csv`, and
`video_statistics_snapshots.csv`; playlist tables exist only when selected and
available. Candidate, qualifying, below-threshold, and unavailable-view counters
are recorded consistently in the job and technical coverage. Filtered direct
seeds retain only minimal audit fields, while catalog filtering is represented
by aggregate coverage rather than decorative full records.

Every internal failure is finalized before the API returns and receives a
sanitized diagnostic identity. Diagnostics contain safe phases, counters, and
failure classifications only; they exclude credentials, keyed URLs, raw
provider bodies, tracebacks, and absolute runtime paths. A startup maintenance
pass transitions inactive `RUNNING` jobs to `INTERRUPTED`, preserves their audit
history, and enables resume only when a valid checkpoint exists. Historical
counters that were never durably captured remain explicitly unavailable rather
than being reported as zero.

The Market Research Data Pack includes selected Research public datasets only.
Its `export_manifest` and file descriptors use Milestone 1 contracts. The pack
contains no credential, absolute runtime path, cache, unrelated project data,
automatic score, recommendation, or external ChatGPT result. For bulk datasets
the analysis guide records owner-seed lineage, direct-versus-catalog semantics,
the confirmed absolute view threshold, and the rule that external ChatGPT
outputs are not canonical source evidence.

The existing accepted dataset `public_dataset:611d48bc7b06125b9a6e` is shown as
created before the Research Plan requirement. Known facts are preserved:
owner-authorized worker operation, exact source identities, latest-100 boundary,
strict public `viewCount > 1000`, request budget 20, originating job, creation
timestamp, and later use by Channel Continuation and Market Discovery
workspaces. Its purpose at creation is truthfully recorded as not formally
stored. Optional retrospective owner purpose annotations are stored separately
and do not rewrite dataset bytes, job history, evidence, or checksums.

Roadmap note: Milestones 0-6 remain complete. Purpose-driven Research
collection is a post-acceptance Research improvement, not a new milestone.

## Milestone 3 Operational Acceptance

Milestone 3 is complete. On 2026-07-27, one owner-authorized four-channel Bulk
URL Import completed with a latest-100 candidate boundary, playlists disabled,
strict public `viewCount > 1000`, and a hard request budget of 20.

- The live acquisition consumed 9 official requests, 9 estimated quota units,
  0 retries, and 5 pages.
- The durable checkpoint contained 4 completed channels and 185 candidate-video
  outcomes. Offline publication replay made 0 additional requests.
- The immutable PUBLIC dataset
  `public_dataset:611d48bc7b06125b9a6e` contains 4 channels, 119 qualifying full
  video records, 119 matching statistics snapshots, and aggregate audit
  coverage for 66 below-threshold candidates.
- No filtered candidate appears in the full video tables. Unavailable view
  counts, deleted/private resources, and duplicate resources were all 0.
- Canonical per-channel results are visible in Collection Jobs: Kokishin
  23/4/19/0, Deep Epoch 31/11/20/0, Venn Stories 31/10/21/0, and
  `UCXwOVioPSL6T3mBvcGFuOYg` 100/94/6/0 for
  candidate/qualifying/filtered/unavailable.
- The Market Research Data Pack
  `public_export:51742e4b1828677b4734` passed manifest, descriptor, checksum,
  duplicate-path, unsafe-path, credential, and absolute-path validation.
- Dataset content SHA-256:
  `EB84F8717E93766E8EAFAE7DA257043E2E56A108EF817B51BC982EF9E3171EE4`.
- Export ZIP SHA-256:
  `c2bc7b7f1a9cf36f0e6ddac5f3c4b772a697da4ce7e4d75932f8670a9539c861`.

This acceptance closes only Milestone 3. It does not implement combined
analysis, dual-mode owner flow, topic approval, or full operational acceptance.
## Phase C — Market & Niche Discovery Funnel: COMPLETE

Market Discovery extends `public_research_plan/1.0.0` with backward-compatible
workflow metadata and immutable revision lineage. Revision 1 contains the owner
question, market scope, phrases, candidate limits and Search Queries budget.
Revision 2 references the exact snapshot and records explicit source selection,
role, rationale, supported questions, collection limits and standard quota.

The Research UI provides:

- `/public-data/market-discovery`
- `/public-data/market-discovery/new`
- `/public-data/market-discovery/<plan_id>/candidates`
- `/public-data/market-discovery/<plan_id>/results`

Search Queries and standard quota are audited separately. The default Market
Discovery view threshold is disabled; when enabled it is a strict inclusion
filter only, exactly equal values are excluded, and missing values are not zero.
Market Discovery Pack creation and Research Modes workspace creation are separate
owner actions. No analysis, recommendation, score, Trends import, script,
Research Brief, Evidence Ledger claim or Production Package is generated.

Phase D — Manual Google Trends CSV Import: NOT_IMPLEMENTED
Phase E — Incremental Competitor Monitoring: NOT_IMPLEMENTED
Phase F — Post-publish Learning Loop: NOT_IMPLEMENTED
