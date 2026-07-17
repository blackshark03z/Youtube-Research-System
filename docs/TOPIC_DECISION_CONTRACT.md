# Topic Decision Contract

Inputs are a frozen `topic_candidate`, supporting competitor references, optional machine recommendation, explicit operator identity/verdict/reason, and individual hard-gate results.

Outputs:

- `decision_record.json` for every verdict;
- `decision_history.json` for immutable audit;
- `approved_topic_candidate.json` only for `PRODUCE`.

Verdicts are `PRODUCE`, `HOLD`, and `REJECT`. Machine recommendation never replaces the operator verdict. No score creates a project. Failures remain individual names; no compensating aggregate is computed.

A revision creates a new record ID linked to the prior record. HOLD and REJECT create neither an approved topic nor a content project.
