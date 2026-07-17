# CLI Reference

Readiness:

```text
python -m research_system --version
python -m research_system status
```

Research collection:

```text
python -m research_system discover topic-scan --help
python -m research_system discover market-scan --help
python -m research_system competitor video-probe --help
python -m research_system competitor dataset-build --help
```

Decision and content workflow:

```text
python -m research_system topic decide --help
python -m research_system content project-create --help
python -m research_system content status --help
python -m research_system content prepare --help
python -m research_system content validate --help
python -m research_system handoff export --help
```

Collection commands require runtime YouTube credentials unless exercised through the offline acceptance fixtures. Decision, content, validation, and handoff commands do not call YouTube Auto or an LLM.

Exit code `0` means success, `2` means blocked/invalid user input where supported, and `1` means an execution or configuration error. Diagnostics go to stderr; structured command results and canonical manifests go to stdout/files.
