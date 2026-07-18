# Research System 0.5.1 Internal Patch

Version 0.5.1 is the quota-limited live acceptance patch for the accepted 0.5.0 baseline.

- Topic Scan and Market Scan no longer abort when YouTube returns a valid video ID outside the frozen schema 1.0.0 stable-ID syntax.
- Such source rows are excluded from canonical candidate arrays, named in manifest warnings, and reported with truthful `PARTIAL` status.
- Video Probe and one-channel Dataset Build completed live without source changes.
- Schema 1.0.0, formulas, thresholds, scoring, prompts, YouTube Auto, and system boundaries are unchanged.

This remains an internal-only release. Public licensing is unresolved.
