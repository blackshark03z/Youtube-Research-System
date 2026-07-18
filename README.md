# Research System

Research System v1.0.0 MVP converts market and competitor evidence into a validated operator Production Package. Its boundary is:

`Research -> Evidence -> Creative Package -> Narration -> Red-Team -> Operator Review -> Production Package -> END`

## Quick Start

```text
python -m research_system status
python -m research_system package format-select --project-dir <project> --profile LONG_FORM
python -m research_system package validate --project-dir <project> --handoff-dir <handoff-vN>
python -m research_system package export --project-dir <project> --handoff-dir <handoff-vN> --output-dir <operator-output>
```

The canonical three-file handoff remains `content.md`, `publishing_package.md`, and `production_handoff.json` schema 1.0.0. Duration details are Research-side review/validation sidecars, preserving YouTube Auto importer compatibility.

YouTube Auto is external manual production. Learning begins only after publication. No MVP command generates audio, images, subtitles, video, upload or analytics.
