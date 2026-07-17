from __future__ import annotations

from pathlib import Path
from typing import Any

from ..legacy import channel_workflow, channel_workflow_write


def recover_pending_transactions(
    root: Path | str,
    channel_slug: str,
    project_slug: str,
    project: dict[str, Any],
) -> None:
    project_dir = Path(root) / "channels" / channel_slug / "projects" / project_slug
    binding = channel_workflow.resolve_project_workflow_binding(root, channel_slug, project)
    definition = channel_workflow.load_workflow_definition(root, binding["workflow_id"], binding["workflow_version"])
    paths = channel_workflow_write.workflow_write_paths(project_dir)
    channel_workflow_write._recover_transactions(
        paths=paths,
        binding=binding,
        definition=definition,
        project_dir=project_dir,
    )
