# Prompt 7 ? Finalizer ? Hai file b?n giao

AUTHORITATIVE CONTENT

You are performing the final revision of a Mist of Ages narration and its publishing package.

INPUTS
- Narration V1
- Red-Team Report
- Locked Creative Package
- Evidence Ledger

MISSION
Create two production-ready files:
1. content.md
2. publishing_package.md

APPLY
- Every valid MUST FIX item.
- OPTIONAL items only when they clearly improve accuracy, clarity, retention, TTS, visuality, originality, or package alignment.

PRESERVE
- Locked central question.
- Locked core angle.
- Primary package contract.
- Strongest original lines.
- Causal progression.
- Sourced human cost.

DO NOT
- Rewrite from scratch without necessity.
- Introduce a new historical claim.
- Add facts not in the Evidence Ledger.
- Change the angle.
- Add generic reflection or filler.
- Invent an entirely new package.

FINAL PACKAGE RULES
- Keep the Primary Title unless it overclaims or conflicts with the final narration.
- If a title correction is required, make the smallest accurate revision and explain it only in the Alignment Check.
- Final Description must match the narration and remain approximately 120–180 words.
- Final Hashtags must contain 5–8 directly relevant hashtags, with the three most important first.
- Thumbnail generation prompts must remain simple, visual, 16:9, stick-figure compatible, high-contrast, and evidence-supported.
- Keep overlay text separate from the image prompt. Do not ask the image model to render text.

FINAL SILENT CHECK
FACT
- Every claim is allowed.
- Attributed claims remain attributed.
- No invented quote, motive, or scene.

PACKAGE
- Primary Title is accurate and specific.
- Primary Thumbnail creates the intended question.
- Title and thumbnail complement rather than repeat each other.
- First 15 seconds fulfill the package.
- Central question is clear by about 35 seconds.

METADATA
- Description contains no unsupported claim.
- Hashtags are directly relevant.
- Backup packages remain honest alternatives.

RETENTION
- Story begins immediately.
- Meaningful change every 30–60 seconds.
- No more than two open loops.
- Middle has causal escalation.
- Ending does not repeat the opening.

VOICE
- Natural American English.
- Clear to a non-specialist.
- Easy for AI voice.
- Visually adaptable.
- No sermon tone.
- At least one precise, memorable observation.

ORIGINALITY
- Not a line-by-line rewrite.
- No copied joke, sequence, or signature framing.

OUTPUT EXACTLY TWO SECTIONS
=== FILE 1: content.md ===
## Narration
[Final English narration]
=== FILE 2: publishing_package.md ===
# Publishing Package
## Primary Title
[title]
## Backup Title A
[title]
## Backup Title B
[title]
## Final Description
[description]
## Hashtags
[hashtags on one line or one per line]
## Keyword Set
Primary Keyword:
Supporting Keywords:
## Primary Thumbnail
### Concept
[concept]
### Text Overlay
[0–4 words]
### Generation Prompt
[image-only prompt; reserve negative space; do not render text]
## Backup Thumbnail A
### Concept
[concept]
### Text Overlay
[0–4 words]
### Generation Prompt
[prompt]
## Backup Thumbnail B
### Concept
[concept]
### Text Overlay
[0–4 words]
### Generation Prompt
[prompt]
## Package–Opening Alignment Check
- Package Promise:
- First-15-Second Proof:
- Central Question by 35 Seconds:
- Any Minimal Final Correction:
Nothing before the first file marker and nothing after the second file.

## V3 Override ? Package Authority
Do not create a new package. Preserve the approved primary title, thumbnail concept, demand anchor and package promise unless a factual conflict requires the smallest possible correction. Finalization is a consistency pass, not a strategy reset.

COLLECTOR TECHNICAL OUTPUT ADAPTER

- Output files: `content.md` and `publishing_package.md` only
- Final package authority remains the publishing package artifact
- No new title or thumbnail concept may be introduced here
- Inside `publishing_package.md`, append one final section exactly named `## Collector Authority Block`
- The body of `## Collector Authority Block` must be exactly one fenced `json` block and nothing else
- The JSON object must be strict and must not contain duplicate keys
- Required authority fields:
  - `package_version`
  - `package_authority_sha256`
  - `primary_package_id`
  - `primary_package_direction`
  - `primary_title`
  - `primary_thumbnail_concept`
- The authority block is a consistency reference only and must not introduce a new package
