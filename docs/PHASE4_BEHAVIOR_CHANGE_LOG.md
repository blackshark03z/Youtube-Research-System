# Phase 4 Behavior Change Log

Approved business behavior changes: `0`

The compatibility mode is byte-identical for legacy files and identical for captured stdout. The only additional wrapper behavior is the required deprecation notice on stderr; it is absent from JSON, CSV, TXT, and stdout.

Unified commands intentionally add canonical schema artifacts, deterministic IDs/anchors, manifests, atomic deterministic JSON, partial/failed statuses, and API-key pooling. These are new Research System surfaces and do not alter legacy scoring or selection.

Format rules remain intentionally different: Topic Scan uses `SHORT < 180 seconds, otherwise LONG` for baseline matching; Video Probe uses every recent upload except the target. No rule was moved into Shared Core or normalized.
