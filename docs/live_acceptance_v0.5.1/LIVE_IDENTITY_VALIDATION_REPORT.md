# Live Identity Validation Report

STATUS: PASS

- Video Probe target is the locked target video ID.
- Dataset Build uses the exact YouTube channel ID resolved by Video Probe.
- Dataset operator `channel_id` is `live_acceptance_operator` and is not the observed competitor channel ID.
- `competitor_id` is distinct from `youtube_channel_id`.
- All six manifest run IDs are unique.
- Topic and Market records retain null operator verdicts.
- Dataset channel and video records reference the Dataset Build run.
- Main manifests record `research-system/0.5.1`; schema versions remain 1.0.0.
