# Evidence Ledger Contract

Each machine entry validates against `evidence_ledger_entry` 1.0.0 and stores claim text/status, status profile, domain profile, source references, allowed wording, optional prohibited wording, and usage restrictions.

Vocabulary comes from the Domain Profile. The core accepts domain-neutral strings; history values such as `VERIFIED`, `ATTRIBUTED`, `DISPUTED`, `UNSUPPORTED`, and `FALSE` are profile data.

Machine state is `workflow/evidence_ledger.json`; review form is `workflow/evidence_ledger.md`. Unsupported claims remain unsupported. Missing references fail schema validation rather than being fabricated. Red-team blocks statuses forbidden by active policy and stores findings.
