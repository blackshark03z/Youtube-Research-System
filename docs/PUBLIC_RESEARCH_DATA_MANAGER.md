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

Milestone 3 remains pending until one owner-approved public source completes a
bounded live collection and export smoke.
