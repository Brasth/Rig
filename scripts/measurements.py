#!/usr/bin/env python3
"""Measured before/after criteria for acceptance contracts.

A ``measurement`` criterion names a command that yields one number per run. It
is sampled on the content about to be admitted (through ``baseline_checks``) and
again by the parent after execution stops. Acceptance compares the two medians
against the declared threshold. Every value is observed; nothing is estimated or
carried over from another attempt.

Records are drift detection in the same sense as contract fingerprints, not a
signature or a boundary against another process under the same account.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import statistics
import subprocess
import time
from pathlib import Path

import acceptance_contract as contracts
import change_evidence as evidence

DIRECTORY = "measurements"
TIMEOUT_SECONDS = 600
MAX_OUTPUT_BYTES = 1024 * 1024
_clock = time.perf_counter  # replaced in tests so timing is deterministic


class MeasurementError(ValueError):
    pass


def _significant(value):
    """Twelve significant digits: removes float noise without depending on the unit of the value."""
    return float(f"{value:.12g}")


def wanted(contract):
    """Measure ID to measure for every measurement criterion of a contract."""
    return {row["measure"]["id"]: row["measure"] for row in (contract or {}).get("criteria", [])
            if row.get("evidence_type") == "measurement"}


def _digest(record):
    body = {key: value for key, value in record.items() if key != "record_sha256"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True).encode()).hexdigest()


def _path(folder, measure_id, phase):
    return Path(folder) / DIRECTORY / f"{contracts.name(measure_id, 'measure ID')}.{phase}.json"


def _tail(raw):
    text = raw.decode("utf-8", "replace").strip()
    return text[-400:]


def _value(measure, completed, elapsed_ms):
    metric = measure["metric"]
    if metric["source"] == "wall_time_ms":
        return elapsed_ms
    if len(completed.stdout) > MAX_OUTPUT_BYTES:
        raise MeasurementError("output exceeds 1 MiB")
    try:
        parsed = json.loads(completed.stdout.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        raise MeasurementError("output is not one JSON object") from error
    if not isinstance(parsed, dict) or metric["key"] not in parsed:
        raise MeasurementError(f"output has no '{metric['key']}' value")
    value = parsed[metric["key"]]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise MeasurementError(f"'{metric['key']}' is not a finite number")
    return float(value)


def sample(work, files, measure, *, timeout=None):
    """Run a measure ``runs`` times in ``work``. Returns an unbound record; raises if any run is unusable."""
    work, limit = Path(work), TIMEOUT_SECONDS if timeout is None else timeout
    record = {"version": 1, "measure_id": measure["id"], "argv": measure["argv"], "cwd": measure["cwd"],
              "runs": measure["runs"], "metric": measure["metric"], "started_at": evidence.now()}
    before = evidence.snapshot(work, files)["snapshot_id"]
    samples = []
    for index in range(1, measure["runs"] + 1):
        label = f"measurement {measure['id']} run {index} of {measure['runs']}"
        started = _clock()
        try:
            completed = subprocess.run(measure["argv"], cwd=work / measure["cwd"], shell=False,
                                       stdin=subprocess.DEVNULL, capture_output=True, timeout=limit)
        except subprocess.TimeoutExpired as error:
            raise MeasurementError(f"{label} timed out after {limit:g}s") from error
        except OSError as error:
            raise MeasurementError(f"{label} could not start: {error.strerror or error}") from error
        elapsed_ms = (_clock() - started) * 1000.0
        if completed.returncode != 0:
            detail = _tail(completed.stderr) or _tail(completed.stdout)
            raise MeasurementError(f"{label} exited {completed.returncode}" + (f": {detail}" if detail else ""))
        try:
            samples.append(_significant(_value(measure, completed, elapsed_ms)))
        except MeasurementError as error:
            raise MeasurementError(f"{label}: {error}") from error
    if evidence.snapshot(work, files)["snapshot_id"] != before:
        raise MeasurementError(f"measurement {measure['id']} changed the scoped files")
    record.update(samples=samples, median=_significant(statistics.median(samples)), min=min(samples),
                  max=max(samples), snapshot_id=before, ended_at=evidence.now())
    return record


def evaluate(measure, before, after):
    """Compare two sample records against the measure's threshold. Pure."""
    lower = measure["direction"] == "lower"
    old, new = before["median"], after["median"]
    threshold = measure["threshold"]
    if threshold["kind"] == "absolute":
        achieved = new
    else:
        better, worse = (old, new) if lower else (new, old)  # ratio is "how many times better"
        if better == worse:
            achieved = 1.0  # unchanged, including at zero, where no quotient exists
        elif worse > 0:
            achieved = better / worse if better >= 0 else None
        else:
            achieved = math.inf if better > 0 else None
    if achieved is not None and math.isfinite(achieved):
        achieved = _significant(achieved)  # the verdict is decided on the value that is reported

    def meets(bound):
        if achieved is None:
            return False
        if bound["kind"] == "absolute" and lower:
            return achieved <= bound["value"]
        return achieved >= bound["value"]

    passed, stretch = meets(threshold), measure.get("stretch")
    stretch_met = meets(stretch) if stretch else None
    # Overlapping ranges mean a single run could not tell the two states apart.
    noisy = after["max"] >= before["min"] if lower else after["min"] <= before["max"]
    if achieved is not None and math.isinf(achieved):
        achieved = "unbounded"  # JSON has no infinity; the worse side measured zero
    result = {"passed": bool(passed), "achieved": achieved, "required": threshold["value"],
              "kind": threshold["kind"], "direction": measure["direction"], "noisy": bool(noisy),
              "before_median": old, "after_median": new}
    if stretch:
        # Reported, never required: acceptance depends on the threshold alone.
        result.update(stretch_met=bool(stretch_met), stretch_target=stretch["value"])
    return result


def store(folder, binding, phase, record):
    """Bind a sample record to an attempt and write it. ``phase`` is "before" or "after"."""
    folder = Path(folder)
    (folder / DIRECTORY).mkdir(exist_ok=True)
    record = {**record, "phase": phase, **{key: binding[key] for key in contracts.BINDING_KEYS}}
    record["record_sha256"] = _digest(record)
    evidence.write_json(_path(folder, record["measure_id"], phase), record)
    return record


def load(folder, binding, measure, phase):
    """A stored record for this attempt, contract and exact measure, or None."""
    path = _path(folder, measure["id"], phase)
    record = None if path.is_symlink() or path.parent.is_symlink() else evidence.read_json(path)
    if (not isinstance(record, dict) or record.get("version") != 1 or record.get("phase") != phase
            or record.get("measure_id") != measure["id"]
            or any(record.get(key) != measure[key] for key in ("argv", "cwd", "runs", "metric"))
            or any(record.get(key) != binding[key] for key in contracts.BINDING_KEYS)
            or record.get("record_sha256") != _digest(record)):
        return None
    return record


def _usable(record):
    samples = (record or {}).get("samples")
    return (isinstance(samples, list) and len(samples) == record.get("runs")
            and all(isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
                    for value in samples)
            and record.get("status", "ok") == "ok" and bool(record.get("snapshot_id")))


def require(folder, frozen, measure, snapshot_id):
    """The passing evaluation of one measure for a frozen contract and the current content, or ContractError."""
    before, after = load(folder, frozen, measure, "before"), load(folder, frozen, measure, "after")
    if not _usable(before):
        raise contracts.ContractError("missing baseline measurement for this contract and attempt: " + measure["id"])
    if after is None:
        raise contracts.ContractError("missing current measurement: " + measure["id"])
    if not _usable(after):
        raise contracts.ContractError(f"measurement failed: {measure['id']} ({after.get('reason') or 'unusable record'})")
    if after["snapshot_id"] != snapshot_id:
        raise contracts.ContractError("measurement did not observe the current content: " + measure["id"])
    result = evaluate(measure, before, after)
    if not result["passed"]:
        raise contracts.ContractError(
            f"measurement did not meet its threshold: {measure['id']} "
            f"(achieved {result['achieved']}, required {result['kind']} {result['required']} {result['direction']})")
    return {**result, "before_record_sha256": before["record_sha256"], "after_record_sha256": after["record_sha256"]}


def run_after(repo, job_dir, name, *, reservation_id="", attempt_id="", owner_token="", owner_session=""):
    """Parent-only: sample a declared measure on the finished work and record it. Does not accept the work."""
    import admission
    import baseline_checks
    import verification
    verification._parent_only()
    root, folder = evidence.repository(repo), evidence.job_directory(repo, job_dir)
    with admission.mutation_guard(root, folder, "check", reservation_id=reservation_id, attempt_id=attempt_id,
                                  owner_token=owner_token, owner_session=owner_session):
        with verification._lock(folder):
            verification._idle(folder)
            frozen = contracts.load(root, folder)
            measure = wanted((frozen or {}).get("contract")).get(name if isinstance(name, str) else "")
            if measure is None:
                raise MeasurementError("measure name must match a measurement criterion of this job's contract")
            before = load(folder, frozen, measure, "before")
            if not _usable(before):
                raise MeasurementError("baseline measurement is missing or changed; start a fresh attempt: " + measure["id"])
            baseline_checks.host_only(root, folder)
            files = verification._scope(root, folder)
        work = evidence.work_root(root, folder)
        try:
            record = sample(work, files, measure)
        except MeasurementError as error:
            # A failed re-measurement replaces any earlier result: the latest run is the evidence.
            record = {"version": 1, "measure_id": measure["id"], "argv": measure["argv"], "cwd": measure["cwd"],
                      "runs": measure["runs"], "metric": measure["metric"], "status": "failed", "reason": str(error),
                      "samples": [], "snapshot_id": "", "ended_at": evidence.now()}
        with verification._lock(folder):
            record = store(folder, frozen, "after", record)
    if record.get("status") == "failed":
        raise MeasurementError(record["reason"])
    return {**record, "evaluation": evaluate(measure, before, record)}


def summary(folder, frozen):
    """Read-only view for job inspection: measure ID to before/after medians and the evaluation, if any."""
    result = {}
    for measure_id, measure in sorted(wanted((frozen or {}).get("contract")).items()):
        before, after = load(folder, frozen, measure, "before"), load(folder, frozen, measure, "after")
        row = {"before_median": before["median"] if _usable(before) else None,
               "after_median": after["median"] if _usable(after) else None}
        if _usable(before) and _usable(after):
            row.update(evaluate(measure, before, after))
        result[measure_id] = row
    return result
