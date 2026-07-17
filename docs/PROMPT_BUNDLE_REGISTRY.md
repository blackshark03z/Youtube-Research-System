# Prompt Bundle Registry

Prompt bundles are immutable assets copied byte-for-byte from the Collector snapshot. The registry records bundle ID, version, source, definition and manifest SHA-256, channel applicability, and workflow version.

Versions 1, 2, and 3 remain available. New canonical projects select the latest active version authorized for their channel; existing projects retain their pinned binding.

`PromptRegistry` validates definition checksums. Compatibility helpers call the R4A3C prompt builder and parser. No prompt content was rewritten or optimized, no provider is required, and tests call no model.

Legacy v3 `source_provenance.json` contains historical build paths. It remains byte-identical as compatibility evidence and is excluded from portable manifests and handoff files.
