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

## Public Research Data

The bounded Public Research Data Manager is implemented offline with a
Research-owned YouTube Data API connection and awaits a successful bounded live
smoke. Open `http://127.0.0.1:8766/public-data` to manage the secure connection,
register a public channel or market query, explicitly collect an immutable
public snapshot, or preview and confirm a bounded mixed channel/video Bulk URL
Import. Bulk imports support a neutral owner-selected public-view inclusion
threshold and export only timestamped public observations in the Market
Research Data Pack.

See [Public Research Data Manager](docs/PUBLIC_RESEARCH_DATA_MANAGER.md) and the
[Research and Learning Data Roadmap](../studio-control/docs/RESEARCH_LEARNING_DATA_ROADMAP.md).
The existing Research Brief, Content Workflow, Production Package 1.0.0, and
YouTube Auto handoff remain unchanged.
