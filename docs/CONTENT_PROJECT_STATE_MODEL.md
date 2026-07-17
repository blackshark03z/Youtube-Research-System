# Content Project State Model

```text
CREATED -> INPUTS_READY -> RESEARCHING -> PACKAGE_REVIEW
-> WRITING -> RED_TEAM -> READY_FOR_HANDOFF
```

`BLOCKED` may be entered from any active state and requires a reason. Recovery names an explicit target. `ARCHIVED` is terminal.

State is stored in `content_project_manifest.json` and never advances because files merely exist. Every transition is validated and appended to `legacy_extra_fields.state_history`.

Legacy `workflow/workflow_state.json` remains authoritative for prompt/revision execution detail. The canonical manifest summarizes the Research System lifecycle without rewriting legacy state.
