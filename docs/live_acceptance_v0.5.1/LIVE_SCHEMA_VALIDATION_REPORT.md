# Live Schema Validation Report

STATUS: PASS

The repository schema registry validated 68 live records across Topic Scan, Video Probe, Market Scan, Dataset Build, and their nested workflows.

Schema version remains frozen at 1.0.0. No schema file, catalog checksum, formula, threshold, or scoring rule changed.

The two live source rows whose video ID began with `-` could not be represented by the frozen stable-ID contract. Version 0.5.1 records this explicitly and emits schema-valid `PARTIAL` manifests rather than aborting.
