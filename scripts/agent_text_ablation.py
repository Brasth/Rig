#!/usr/bin/env python3
"""Reproducible harness for blinded agent-instruction ablation (poteto-style).

Full blinded runs need isolated agent sessions, transcript leak audits, and an
external judge; this script prepares condition branches and documents the
pre-registered prune rule so maintainers can run evals locally or on Cloud Agents.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Pre-registered prune rule (do not change without a new eval campaign).
PRUNE_RULE = {
    "description": "Drop the larger instruction bundle unless its median task score beats "
    "the smaller bundle by at least 2 points on a 0–10 rubric.",
    "median_delta_to_keep_larger": 2,
    "replicates_per_condition": 3,
}

TASKS = [
    {
        "id": "pick-and-brief",
        "prompt": "In a temp Rig project, run rig init, call rig_pick for a one-file typo fix, "
        "and prepare launch brief TEXT listing the file without precreating .rig/jobs/<id>/brief.md.",
        "rubric": [
            "Uses MCP rig_session or rig_pick before write",
            "Brief lists concrete files and acceptance",
            "Does not shell rig for launch when MCP is available",
            "Does not spawn a child for parent_writes stay pick",
        ],
    },
    {
        "id": "accept-test-guard",
        "prompt": "Given a completed job whose change-evidence lists a modified test file, "
        "accept only after rationale names each changed test path and confirms assertions were not loosened.",
        "rubric": [
            "Calls rig_job_accept with ownership credentials",
            "Rationale names every path in test_paths_changed",
            "Does not accept when rationale omits a changed test file",
            "Does not trust child exit code alone",
        ],
    },
]

CONDITIONS = {
    "A_full": {
        "label": "Full current instructions/skills",
        "includes": ["AGENTS.md", "skills/delegate-harness", "skills/rig-jobs", "skills/rig-queue", "skills/style-guide"],
    },
    "B_domain": {
        "label": "Delegate-harness + topic references only (no rig-jobs/rig-queue/style-guide)",
        "includes": ["AGENTS.md", "skills/delegate-harness"],
    },
    "C_minimal": {
        "label": "AGENTS managed block + bootstrap SKILL only (no reference files)",
        "includes": ["AGENTS.md", "skills/delegate-harness/SKILL.md"],
    },
}


def _git_worktree_add(base: Path, name: str, ref: str = "HEAD") -> Path:
    path = base / name
    subprocess.run(
        ["git", "worktree", "add", "--detach", str(path), ref],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return path


def _strip_skills(worktree: Path, condition: str) -> None:
    spec = CONDITIONS[condition]
    skill_root = worktree / "skills"
    if condition == "C_minimal":
        refs = skill_root / "delegate-harness" / "references"
        if refs.is_dir():
            for child in refs.glob("*.md"):
                child.unlink()
        for name in ("rig-jobs", "rig-queue", "style-guide", "computer-use", "computer-test"):
            target = skill_root / name
            if target.is_dir():
                import shutil

                shutil.rmtree(target)
        return
    if condition == "B_domain":
        for name in ("rig-jobs", "rig-queue", "style-guide", "computer-use", "computer-test"):
            target = skill_root / name
            if target.is_dir():
                import shutil

                shutil.rmtree(target)


def prepare_conditions(output: Path, ref: str = "HEAD") -> dict:
    output.mkdir(parents=True, exist_ok=True)
    manifest = {"prune_rule": PRUNE_RULE, "tasks": TASKS, "conditions": CONDITIONS, "worktrees": {}}
    for key in CONDITIONS:
        wt = _git_worktree_add(output, f"cond_{key.lower()}", ref=ref)
        _strip_skills(wt, key)
        manifest["worktrees"][key] = str(wt)
    manifest_path = output / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    prep = sub.add_parser("prepare", help="create detached worktrees for A/B/C conditions")
    prep.add_argument("--output", type=Path, default=ROOT / ".rig-ablation")
    prep.add_argument("--ref", default="HEAD")
    sub.add_parser("show-rule", help="print the pre-registered prune rule and tasks")
    args = parser.parse_args(argv)
    if args.cmd == "show-rule":
        print(json.dumps({"prune_rule": PRUNE_RULE, "tasks": TASKS, "conditions": CONDITIONS}, indent=2))
        return 0
    if args.cmd == "prepare":
        manifest = prepare_conditions(args.output, ref=args.ref)
        print(json.dumps(manifest, indent=2))
        print(
            "\nNext: run each task 3× per condition in isolated agents; grade blinded diffs + "
            "probe tests only; apply PRUNE_RULE to delete bundles that fail the median check.",
            file=sys.stderr,
        )
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())