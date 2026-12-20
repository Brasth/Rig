#!/usr/bin/env python3
"""Canonical child worker preamble shared by generated briefs and the wrapper fallback.

The wrapper adds this preamble only when a brief lacks MARKER, so generated
briefs that already start with it are never duplicated and arbitrary legacy
brief text is never rewritten.
"""
from __future__ import annotations

import sys

MARKER = "You are a worker, not the orchestrator"
PREAMBLE = (
    MARKER + ". Do not spawn codex, grok, claude, cursor, opencode, omp, pi, agy, or devin. "
    "Do not use computer-use, chrome-profile, Figma MCP, BrowserSkill, or bsk. "
    "Follow skill file paths listed in the brief. Write code, fix, review, SSH/debug, or gather facts. "
    "Do only the files and changes in the brief. Do not hunt extra updates. "
    "Never delete, skip, or loosen tests, assertions, or checks to make them pass; if a check looks wrong, "
    "ask the parent with rig_job_ask instead. Use only this brief and the repository; do not treat answers "
    "fetched elsewhere as requirements. "
    "First Rig operation must be rig_job_inbox (strict child MCP handshake). "
    "Each turn, call rig_job_inbox once if listed (empty is fine); pull inbox/messages periodically. "
    "Inbox is not ASK. Doing/note/ask require the handshake. Print a short summary. Stop."
)


HARD_CONSTRAINTS_HEADER = "Hard constraints:"


def has_preamble(text: str) -> bool:
    return MARKER in str(text or "")


def has_hard_constraints_block(text: str) -> bool:
    return HARD_CONSTRAINTS_HEADER in str(text or "")


def _normalize_constraints(constraints) -> list[str]:
    if not constraints:
        return []
    if not isinstance(constraints, (list, tuple)):
        return []
    return list(dict.fromkeys(item.strip() for item in constraints
                              if isinstance(item, str) and item.strip()))


def _hard_constraints_block(constraints) -> str:
    lines = _normalize_constraints(constraints)
    if not lines:
        return ""
    return HARD_CONSTRAINTS_HEADER + "\n" + "\n".join(f"- {line}" for line in lines)


def with_preamble(text: str, constraints=None) -> str:
    """Prefix the canonical preamble once; never edits the supplied body.

    When ``constraints`` is a nonempty list, stamp a deterministic ``Hard constraints:``
    block immediately after ``PREAMBLE``. An existing block is never duplicated.
    """
    body = str(text or "")
    if has_preamble(body):
        result = body
    else:
        result = PREAMBLE + "\n\n" + body
    block = _hard_constraints_block(constraints)
    if not block or has_hard_constraints_block(result):
        return result
    if result.startswith(PREAMBLE):
        suffix = result[len(PREAMBLE) :].lstrip("\n")
        return PREAMBLE + "\n\n" + block + ("\n\n" + suffix if suffix else "")
    return block + "\n\n" + result


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args != ["preamble"]:
        print("usage: worker_brief.py preamble", file=sys.stderr)
        return 2
    sys.stdout.write(PREAMBLE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
