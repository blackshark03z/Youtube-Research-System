# Installation

Supported and tested: Python 3.11 on Windows.

```text
python -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install .
.venv\Scripts\python -m research_system --version
.venv\Scripts\python -m research_system status
```

POSIX-compatible environments use `.venv/bin/python` instead. The wheel includes frozen schemas, valid/invalid examples used by validation, and runtime prompt assets. It does not require canonical source snapshots, Codex paths, previous phase outputs, API keys for offline use, an LLM, or YouTube Auto.

For development tests install `.[dev]`. Add `.[legacy]` only when YAML-based legacy configuration is required.
