#!/usr/bin/env python3
"""Inventory agent-facing text surfaces with byte sizes and coarse claim classification."""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Surfaces agents may load (project install copies skills under .agents/skills).
GLOBS = (
    "AGENTS.md",
    "templates/agents-protocol.md",
    "docs/agent-protocol.md",
    "docs/agent-guidance.md",
    "docs/agent-text-audit.md",
    "scripts/worker_brief.py",
    "skills/**/SKILL.md",
    "skills/**/references/*.md",
    "adapters/**/CLAUDE*.md",
)


@dataclass(frozen=True)
class Row:
    path: str
    bytes: int
    generated: bool
    restates_code: int
    enforceable: int
    judgment: int


_GENERATED = re.compile(r"Generated from docs/agent-protocol\.md")
_ENFORCE_MARKERS = (
    "rig_job_inbox",
    "child MCP handshake missing",
    "DEFAULT_TOOL_PROFILE",
    "CORE_EXCLUDED",
    "CHILD_TOOL_ORDER",
    "test_files_changed",
    "worker_brief",
    "generate_protocol",
    "protocol-invariants",
)
_RESTATE_MARKERS = (
    "scripts/mcp_tools/schemas.py",
    "scripts/worker_brief.py",
    "scripts/child_mcp.py",
    "scripts/verification.py",
    "scripts/harness.py",
)


def _iter_paths(root: Path) -> list[Path]:
    out: list[Path] = []
    for pattern in GLOBS:
        out.extend(sorted(root.glob(pattern)))
    seen: set[Path] = set()
    unique = []
    for path in out:
        if path.is_file() and path not in seen and ".git" not in path.parts:
            seen.add(path)
            unique.append(path)
    return unique


def _classify(text: str) -> tuple[int, int, int]:
    """Return counts of line-like claims tagged restates / enforceable / judgment."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("<!--")]
    restates = enforceable = judgment = 0
    for line in lines:
        lower = line.lower()
        if any(m.lower() in lower for m in _RESTATE_MARKERS):
            restates += 1
        elif any(m.lower() in lower for m in _ENFORCE_MARKERS):
            enforceable += 1
        elif line.startswith(("#", "-", "*", "|")) or "must " in lower or "never " in lower:
            judgment += 1
    return restates, enforceable, judgment


def inventory(root: Path = ROOT) -> list[Row]:
    rows: list[Row] = []
    for path in _iter_paths(root):
        data = path.read_bytes()
        text = data.decode("utf-8", errors="replace")
        r, e, j = _classify(text)
        rows.append(
            Row(
                path=str(path.relative_to(root)),
                bytes=len(data),
                generated=bool(_GENERATED.search(text)),
                restates_code=r,
                enforceable=e,
                judgment=j,
            )
        )
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--json", action="store_true", help="emit JSON instead of a table")
    args = parser.parse_args(argv)
    rows = inventory(args.root)
    if args.json:
        print(json.dumps([asdict(r) for r in rows], indent=2))
        return 0
    total = sum(r.bytes for r in rows)
    print(f"{'bytes':>8}  {'gen':>3}  {'path'}")
    for row in rows:
        gen = "yes" if row.generated else "no"
        print(f"{row.bytes:8d}  {gen:>3}  {row.path}")
    print(f"{'—' * 8}  {'—' * 3}")
    print(f"{total:8d}      TOTAL ({len(rows)} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())