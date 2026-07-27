# Public Research Data Manager

Status: `IMPLEMENTED_OFFLINE_AWAITING_LIVE_SMOKE`

The Public Data workspace at `http://127.0.0.1:8766/public-data` manages
owner-triggered public YouTube observations for Research System.

## Owner Flow

1. Save a YouTube Data API key in the Research-owned Windows secure store.
2. Register a public channel URL, handle, channel ID, or bounded market query.
3. Review the source, request budget, page limit, and result limit.
4. Start one public snapshot explicitly.
5. Review its job, shared-contract dataset manifest, coverage, and missing data.
6. Select one or more public datasets and download a Market Research Data Pack.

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
automatic score, recommendation, or external ChatGPT result.

Milestone 3 remains pending until one owner-approved public source completes a
bounded live collection and export smoke.
