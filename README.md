# Research System

Research System v1.1.0 converts market and competitor evidence into a validated operator Production Package. Mist of Ages now defaults to the versioned `LONG_FORM_HIGH_DEPTH_V1` profile for evidence-backed 15-20 minute scripts.

`Research -> Evidence -> Creative Package -> Narration -> Red-Team -> Operator Review -> Production Package -> END`

## Quick Start

```text
python -m research_system status
python -m research_system package format-select --project-dir <project> --profile LONG_FORM_HIGH_DEPTH_V1
python -m research_system package validate --project-dir <project> --handoff-dir <handoff-vN>
python -m research_system package export --project-dir <project> --handoff-dir <handoff-vN> --output-dir <operator-output>
```

The canonical three-file handoff remains `content.md`, `publishing_package.md`, and `production_handoff.json` schema 1.0.0. Depth, evidence coverage, source diversity, retention, anti-padding, format, and duration results remain Research-side sidecars, preserving YouTube Auto importer compatibility.

Duration or word count alone cannot pass high-depth validation. YouTube Auto is external manual production. Learning begins only after publication. No Research command generates audio, images, subtitles, video, upload, or analytics.

## Approved Future Data Roadmap

Research 1.1.0 remains the current implemented and frozen baseline. The
documentation-only
[Research and Learning Data Roadmap](../studio-control/docs/RESEARCH_LEARNING_DATA_ROADMAP.md)
assigns future competitor/public-market data management, Channel Continuation
Research, and Market and Trend Discovery to Research.

That roadmap does not implement collectors, datasets, imports, dual-mode UI,
schemas, migrations, or automatic Learning write-back. The existing Research
Brief, Content Workflow, Production Package 1.0.0, and YouTube Auto handoff
remain unchanged.
