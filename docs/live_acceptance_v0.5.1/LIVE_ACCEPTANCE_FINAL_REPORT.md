# Live Acceptance Final Report

CURRENT TASK: Research System Live Acceptance and Patch Gate

BASELINE: 0.5.0 INTERNAL at `research-system-v0.5.0-internal`

PATCH VERSION: 0.5.1 INTERNAL

API KEY SOURCE: `YOUTUBE_API_KEYS` (2 keys; values not recorded)

LIVE TOPIC SCAN: `PARTIAL`; 1 canonical video, 1 topic, 1 explicit frozen-schema warning

LIVE VIDEO PROBE: `COMPLETED`; target resolved to one public channel; complete 5-video baseline

LIVE MARKET SCAN: `PARTIAL`; 13 videos, 11 channels, 6 topics, 1 explicit frozen-schema warning

LIVE DATASET BUILD: `COMPLETED`; 1 channel, 5 videos, 5 thumbnail references, no transcripts requested

SCHEMA/PATH/CHECKSUM VALIDATION: PASS; 68 records, 0 path findings, 0 checksum errors

IDENTITY VALIDATION: PASS

SECRET SCAN: PASS; 0 exact or generic findings

BUGS FOUND: 2 P1 command failures with one shared root cause

BUGS FIXED: 2 affected workflows; 2 patch/rerun cycles used

TESTS: 209 fast + 39 subtests; 4 slow; 25 parity; 26 schema/end-to-end + 10 subtests; compile PASS

YOUTUBE AUTO: external, unchanged, not invoked

LEARNING SYSTEM: not started

RESULT: `PATCHED_TO_v0.5.1`
