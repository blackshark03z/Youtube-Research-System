# YT Input Collector Source Map

Canonical root:

`../canonical_audit_20260717_1918/research_system_sources/extracted_components/YT_input_collector_source_snapshot_2026-07-17/YT input collector`

- Archive: `YT_input_collector_source_snapshot_2026-07-17.zip`
- Archive SHA-256: `BF805F38E801AD250B89E0842883FD15B3A72CF47F9B247BE216F993D2D8BE5D`
- Non-cache files: 92
- Tree manifest SHA-256: `A5692ED28C6CDF59405EC24454D8DCCA82353EBA42CDA9E1A92C08A12A469E36`
- Version: R4A3C
- Source commit: `58c67aba1574b1bb74902bfca5aba85bb9a56dd0c`

| Canonical source | Target |
|---|---|
| `channel_workspace.py` | legacy engine plus workspace adapter |
| `channel_projects.py` | legacy engine plus canonical project service |
| `channel_workflow*.py` | revision, lock, transaction, recovery engine |
| `channel_prompt_bundle.py` | prompt compatibility and registry |
| `channel_output_parser.py` | parser compatibility |
| `channel_production_export.py` | legacy export compatibility |
| UI/channel helpers | compatibility UI implementation |
| `workflows/` | immutable prompt/workflow assets |

Legacy Python is source-exact except `from scripts import` becoming package-relative `from . import`. Prompt assets are byte-identical.
