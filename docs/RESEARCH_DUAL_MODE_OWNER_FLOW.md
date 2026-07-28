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

The default screen answers three owner questions:

1. **Tôi muốn nghiên cứu điều gì?** Choose one of the existing prepared goal
   cards: Mist of Ages channel continuation or market/trend discovery. Selecting
   a card only changes the page context; it does not create a new workspace.
2. **Gửi dữ liệu đã chuẩn bị sang ChatGPT như thế nào?** Download the selected
   workspace ZIP, open a new ChatGPT chat manually, upload the ZIP, ask ChatGPT
   to read `CHATGPT_TASK.md` and `MODE_GUIDE.md`, then save the answer as
   Markdown or text.
3. **Đưa câu trả lời của ChatGPT quay lại ở đâu?** Import one returned Markdown,
   text, or strict JSON file into the selected workspace for owner review.

The main page hides workspace IDs, dataset IDs, checksums, schema values, and
audit hashes by default. They remain available only inside technical disclosure
sections. The advanced workspace creation form is collapsed at the bottom under
`Tạo bộ dữ liệu khác — Nâng cao`.

The tool never contacts ChatGPT. The `Đánh dấu đã gửi cho ChatGPT` action only
records local state. Imported material always remains `EXTERNAL_ANALYSIS`,
`UNVERIFIED`, and `PENDING`. A review disposition does not create evidence or
approval. Draft intake does not create a Research Foundation, Research Brief,
Evidence Ledger entry, script, job, Production Package, or YouTube Auto handoff.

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
