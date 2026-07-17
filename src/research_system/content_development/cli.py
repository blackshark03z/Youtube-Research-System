from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..shared.schemas.registry import SchemaRegistry
from ..shared.storage.atomic import atomic_write_json, read_json
from ..shared.validation.policies import validate_instance
from .legacy import channel_projects
from .projects.manifest import load_manifest
from .projects.service import create_project
from .prompts.compatibility import build_legacy_prompt_bundle
from .workspace.paths import project_directory


def add_project_create_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--workspace-root", type=Path, required=True)
    parser.add_argument("--channel-slug", required=True)
    parser.add_argument("--approved-topic", type=Path, required=True)
    parser.add_argument("--decision-record", type=Path, required=True)
    parser.add_argument("--channel-profile", type=Path, required=True)
    parser.add_argument("--domain-profile-reference", type=Path, required=True)
    parser.add_argument("--source-video-id", required=True)
    parser.add_argument("--source-video-url", required=True)
    parser.add_argument("--source-metadata", type=Path, required=True)
    parser.add_argument("--project-name")


def execute_project_create(args: argparse.Namespace) -> int:
    manifest = create_project(
        args.workspace_root,
        channel_slug=args.channel_slug,
        approved_topic=read_json(args.approved_topic),
        decision_record=read_json(args.decision_record),
        channel_profile=read_json(args.channel_profile),
        domain_profile_reference=read_json(args.domain_profile_reference),
        source_video_id=args.source_video_id,
        source_video_url=args.source_video_url,
        source_metadata=read_json(args.source_metadata),
        project_name=args.project_name,
    )
    print(json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True))
    return 0


def add_status_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--project-dir", type=Path, required=True)


def execute_status(args: argparse.Namespace) -> int:
    print(json.dumps(load_manifest(args.project_dir), indent=2, ensure_ascii=False, sort_keys=True))
    return 0


def add_prepare_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--workspace-root", type=Path, required=True)
    parser.add_argument("--channel-slug", required=True)
    parser.add_argument("--project-slug", required=True)
    parser.add_argument("--step-id", required=True)
    parser.add_argument("--output", type=Path, required=True)


def execute_prepare(args: argparse.Namespace) -> int:
    project = channel_projects.load_channel_project(args.workspace_root, args.channel_slug, args.project_slug)
    project_dir = project_directory(args.workspace_root, args.channel_slug, args.project_slug)
    bundle = build_legacy_prompt_bundle(
        args.workspace_root, args.channel_slug, args.project_slug, args.step_id, project, project_dir
    )
    atomic_write_json(args.output, bundle, fsync=True)
    print(json.dumps({"status": "PROMPT_READY", "output": str(args.output), "bundle_sha256": bundle["bundle_sha256"]}, indent=2))
    return 0


def add_validate_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--project-dir", type=Path, required=True)


def execute_validate(args: argparse.Namespace) -> int:
    project_dir = args.project_dir.resolve()
    manifest = load_manifest(project_dir)
    registry = SchemaRegistry.from_repository()
    validate_instance(registry, "content_project_manifest", manifest)
    required = [
        "input/channel_profile.json",
        "input/domain_profile_reference.json",
        "input/approved_topic_candidate.json",
        "input/decision_record.json",
        "content_project_manifest.json",
    ]
    missing = [name for name in required if not (project_dir / name).is_file()]
    payload = {"status": "VALIDATED" if not missing else "BLOCKED", "missing_required_artifacts": missing}
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if not missing else 2
