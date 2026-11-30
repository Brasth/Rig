#!/usr/bin/env python3
"""Probes: a finding marked verified can show that something was executed.

A finding in a task draft may carry a ``probe`` (an exact command and the exit
status that would confirm the statement). ``run`` executes those commands for
the parent and stores a receipt; ``rig_task_prepare`` stays inert and only
validates receipts through ``status``. A receipt is bound to the probe and to
the bytes of the finding's evidence files, so it goes stale when they change.

Receipts are drift detection, not signatures: they do not prove who ran the
command or defend against another process under the same account.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

import change_evidence as evidence

DIRECTORY = "probes"
TIMEOUT_SECONDS = 120
RECEIPT = re.compile(r"[a-f0-9]{64}")
FRESH, MISSING, STALE = "fresh", "missing", "stale"


class ProbeError(ValueError):
    pass


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _digest(body):
    return _sha(json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode())


def _file(root, relative):
    """SHA-256 of one literal repository file, never following a symlink; None when absent."""
    path = root / relative
    try:
        if path.is_symlink() or not path.is_file():
            return None
        return _sha(path.read_bytes())
    except OSError:
        return None


def _evidence(root, finding):
    return [{"path": path, "sha256": _file(root, path)}
            for path in sorted({row["path"] for row in finding.get("evidence", [])})]


def _path(root, receipt_id):
    return root / ".rig" / DIRECTORY / (receipt_id + ".json")


def status(repo, finding):
    """Read-only: is this finding's stored receipt still valid? Returns (state, reason)."""
    receipt_id = finding.get("probe_receipt")
    if not receipt_id:
        return MISSING, "the probe has not been run"
    root = evidence.repository(repo)
    path = _path(root, receipt_id)
    record = None if path.is_symlink() or path.parent.is_symlink() else evidence.read_json(path)
    if not isinstance(record, dict):
        return MISSING, "the probe receipt is not in this repository"
    body = {key: value for key, value in record.items() if key != "receipt_id"}
    if record.get("receipt_id") != receipt_id or _digest(body) != receipt_id or record.get("version") != 1:
        return STALE, "the probe receipt was changed"
    if record.get("probe") != finding.get("probe"):
        return STALE, "the probe differs from the one that was run"
    if record.get("exit_code") != finding["probe"]["expect_exit"]:
        return STALE, "the probe did not exit as expected"
    if record.get("evidence") != _evidence(root, finding):
        return STALE, "an evidence file changed after the probe ran"
    return FRESH, ""


def _run_one(root, finding, timeout):
    probe = finding["probe"]
    try:
        directory = root / evidence.normalize_cwd(root, probe["cwd"])
    except ValueError as error:
        return {"passed": False, "reason": str(error)}
    watched = _evidence(root, finding)
    try:
        completed = subprocess.run(probe["argv"], cwd=directory, shell=False, stdin=subprocess.DEVNULL,
                                   capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"passed": False, "reason": f"timed out after {timeout:g}s"}
    except OSError as error:
        return {"passed": False, "reason": f"could not start: {error.strerror or error}"}
    result = {"exit_code": completed.returncode,
              "output_tail": (completed.stdout + completed.stderr).decode("utf-8", "replace").strip()[-400:]}
    if _evidence(root, finding) != watched:
        return {**result, "passed": False, "reason": "the probe changed an evidence file; probes must be read-only"}
    if completed.returncode != probe["expect_exit"]:
        return {**result, "passed": False,
                "reason": f"exited {completed.returncode}, expected {probe['expect_exit']}"}
    body = {"version": 1, "probe": probe, "exit_code": completed.returncode,
            "stdout_sha256": _sha(completed.stdout), "stderr_sha256": _sha(completed.stderr),
            "evidence": watched, "created_at": evidence.now()}
    receipt_id = _digest(body)
    (root / ".rig" / DIRECTORY).mkdir(parents=True, exist_ok=True)
    evidence.write_json(_path(root, receipt_id), {**body, "receipt_id": receipt_id})
    return {**result, "passed": True, "reason": "", "receipt_id": receipt_id}


def run(repo, selection, *, timeout=None):
    """Parent-only: run every probe in a task draft. Returns the draft with receipts added and a report.

    The returned ``selection`` is the input with ``probe_receipt`` set on each
    finding whose probe exited as expected. Nothing else is changed: a failed
    probe leaves its finding as the parent wrote it, and no status is upgraded.
    """
    if os.environ.get("RIG_JOB_ID") or os.environ.get("RIG_JOB_DIR"):
        raise ProbeError("task probes are parent-only")
    import baseline_checks
    import harness
    import preparation_inputs
    root = evidence.repository(repo)
    if not harness.project_state(root)["enabled"]:
        raise ProbeError("project must be initialized and enabled before probes are run")
    draft = preparation_inputs.normalize(root, selection)  # the same validation rig_task_prepare applies
    baseline_checks.host_only(root)
    updated = copy.deepcopy(selection)
    report = []
    for index, finding in enumerate(draft.get("findings", [])):
        if "probe" not in finding:
            continue
        outcome = _run_one(root, finding, TIMEOUT_SECONDS if timeout is None else timeout)
        row = {"finding": index, "statement": finding["statement"], **outcome}
        if finding.get("id"):
            row["id"] = finding["id"]
        updated["findings"][index].pop("probe_receipt", None)
        if outcome["passed"]:
            updated["findings"][index]["probe_receipt"] = outcome["receipt_id"]
        report.append(row)
    return {"selection": updated, "probes": report,
            "all_passed": all(row["passed"] for row in report), "probes_run": len(report)}
