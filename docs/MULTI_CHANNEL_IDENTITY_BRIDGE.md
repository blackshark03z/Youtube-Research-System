# Multi-Channel Identity Bridge

The bridge separates three identities:

- `channel_id`: operator workspace identity for the Research System run.
- `youtube_channel_id`: public YouTube channel being observed.
- `competitor_id`: deterministic internal competitor identity derived only from `youtube_channel_id`.

A dataset run may collect one or many competitors. The default operator workspace is the explicit neutral value `multi_channel`; callers should set `--operator-channel-id` when writing into a named workspace.

The same competitor receives the same `competitor_id` across runs and operator workspaces. Run records remain distinct through `research_run_id`. Artifact locations are relative to the selected output root, so data is not routed to another workspace implicitly.

Coverage includes one operator/many competitors, shared competitors across operator identities and runs, stable IDs, collision resistance, and portable provenance.
