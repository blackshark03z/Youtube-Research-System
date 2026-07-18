# Live Output Validation Report

Topic Scan produced a truthful `research_run_manifest.json` with `run_status: FAILED`, `error_type: ApiError`, no output artifacts, no candidates, and no warnings. The manifest retained the query lineage, deterministic anchor, run ID, module, workflow version, and frozen schema versions.

Validation results:

- required success artifacts: not produced because no API response was received;
- failure manifest: present and schema-valid;
- UTF-8 parse: PASS;
- portable paths: PASS;
- partial records: none received to retain or discard;
- public-data behavior: no data received;
- existing workspace writes: none.
