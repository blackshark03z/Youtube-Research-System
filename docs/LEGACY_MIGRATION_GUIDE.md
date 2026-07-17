# Legacy Migration Guide

Legacy wrappers remain available for Topic Scan, Video Probe, Market Scan, Competitor Dataset, and YT Input Collector. They delegate to RESEARCH while preserving established arguments, workspace naming, output filenames, parser behavior, transaction semantics, and recovery behavior.

Existing workspaces are reopened in place and are not bulk-migrated. Unified CLI mode adds canonical manifests and validation; compatibility mode prioritizes exact legacy behavior.

Migration is opt-in per workflow. Back up the workspace, run read-only status/validation first, and retain the original project binding. Do not rewrite prompt assets, package IDs, or project state to make an old workspace look newer.
