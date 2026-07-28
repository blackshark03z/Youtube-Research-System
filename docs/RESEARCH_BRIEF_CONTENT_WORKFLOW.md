# Research Brief to Content Workflow

## Owner path

1. Start the existing Studio Control UI from
   `D:\Youtube\Youtube Studio\studio-control` and open
   `http://127.0.0.1:8766`.
2. Create a Research Brief from the observation input. The Brief records the
   selected topic, working title, US/en audience, observed videos and channels,
   demand observations, and the boundaries between observed evidence, derived
   analysis, not-proven claims, and planning questions.
3. Open the completed Brief and choose **Continue to Content Workflow**.
   The selected topic and working title are carried forward, but the owner must
   explicitly approve or reject the topic.
4. After approval, add source-backed Research Pack and Evidence Ledger entries.
   Keep unsupported or historical claims marked as not proven until their
   sources are available.
5. Continue through the existing package review, retention outline, narration,
   red-team review, and final-content stages. A red-team block stops the project;
   only a passing review can produce the final content.
6. Export the canonical Production Package `1.0.0`. It contains the validated
   three-file handoff: `content.md`, `publishing_package.md`, and
   `production_handoff.json`. The supported YouTube Auto handoff consumes those
   files without changing their authority.

The current first-release path is source-bounded and offline where provider
evidence is unavailable. It does not prove historical mechanisms from demand
observations alone, does not bind a YouTube identity, and does not create
scripts, jobs, or a Production Package before the evidence and review gates
pass.

## Approved Future Usage Zones

The
[Research and Learning Data Roadmap](../../studio-control/docs/RESEARCH_LEARNING_DATA_ROADMAP.md)
defines two owner modes:

- **Channel Continuation Research** combines authorized owned-channel data with
  bounded public-market evidence.
- **Market and Trend Discovery** evaluates public market, competitor, niche,
  topic, keyword, and trend evidence.

Both modes now prepare portable workspaces and accept bounded, immutable external
analysis imports. External ChatGPT remains outside the tool, and imported
material remains `EXTERNAL_ANALYSIS`, `UNVERIFIED`, and `PENDING`. A confirmed
draft intake feeds only the existing manual Research entry boundary; it does not
create a Brief, approve a topic, write Evidence Ledger claims, or alter
Production Package 1.0.0.
