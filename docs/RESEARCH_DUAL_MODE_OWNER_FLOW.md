# Research Dual-Mode Owner Flow

Open `http://127.0.0.1:8766/research-modes`.

## Modes

**Channel Continuation Research** prepares authorized owned-channel observations
and selected public references for manual external analysis. Owned and public
metrics remain separate.

**Market and Trend Discovery** prepares selected public Research observations for
manual exploration of niche clusters, topic patterns, and content-gap hypotheses.
YouTube search-result ordering is not represented as search volume, total demand,
market size, trend certainty, or a guaranteed opportunity.

## Owner Flow

1. Choose a mode and review the accepted Studio combined export.
2. Select datasets and, for continuation mode, the owned channel.
3. Type `CONFIRM_RESEARCH_MODE_WORKSPACE`.
4. Download `research_workspace_pack.zip` and upload it manually to external
   ChatGPT.
5. Import the returned UTF-8 Markdown, text, or strict JSON file.
6. Review each imported item and assign a disposition.
7. Optionally mark items `READY_FOR_MANUAL_RESEARCH_INTAKE` and type
   `CONFIRM_DRAFT_RESEARCH_INTAKE` to prepare a draft for the existing manual
   Research entry boundary.

The tool never contacts ChatGPT. Imported material always remains
`EXTERNAL_ANALYSIS`, `UNVERIFIED`, and `PENDING`. A review disposition does not
create evidence or approval. Draft intake does not create a Research Foundation,
Research Brief, Evidence Ledger entry, script, job, Production Package, or
YouTube Auto handoff.

## Import Format

Markdown and plain-text headings may use:

- observations
- hypotheses
- recommendations
- possible topics
- source-research requirements
- factual claims requiring verification
- provisional outlines
- unresolved questions

Strict JSON uses `external_analysis_import / 1.0.0` and a `sections` object with
the same keys. Imports are size-bounded, UTF-8 only, immutable, checksummed, and
reject executable, binary, archive, HTML, script, unsafe-path, and malformed
payloads.
