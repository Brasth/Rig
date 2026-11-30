#!/usr/bin/env python3
"""Baselines taken before admission: red-then-green checks and before-measurements.

A check criterion may declare ``expect_fail_before``. Its check is then run once
on the content about to be admitted, before the job is activated. Admission
continues only when that run fails for a reason the check itself reports, so a
later pass proves the work changed the outcome.

The run happens in ``prepare``, before the admission lock is taken, so a slow
test suite never blocks other admissions. ``bind`` then attaches the result to
the new attempt under the lock, after confirming the scoped content is unchanged.

The record is drift detection in the same sense as contract fingerprints: it is
not a signature or a boundary against another process under the same account.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import acceptance_contract as contracts
import change_evidence as evidence

DIRECTORY = "baselines"
TIMEOUT_SECONDS = 600
# The shell convention for "found but not executable" and "not found": the
# command never ran, so its exit status says nothing about the work.
INCONCLUSIVE_EXIT_CODES = (126, 127)
REQUIRED = "red"


REFUSAL_LOG = "baseline-refusals.jsonl"
MAX_REFUSAL_LOG_BYTES = 512 * 1024


class BaselineError(ValueError):
    """A refusal. ``kind`` and ``subject`` (a check or measure ID) feed the refusal log."""

    def __init__(self, message, *, kind="refused", subject="", exit_code=None):
        super().__init__(message)
        self.kind, self.subject, self.exit_code = kind, subject, exit_code


def wanted(contract):
    """Check ID to check, for every check that some criterion expects to fail before the work."""
    return {row["check"]["id"]: row["check"] for row in (contract or {}).get("criteria", [])
            if row.get("evidence_type") == "check" and row.get("expect_fail_before")}


def _digest(record):
    body = {key: value for key, value in record.items() if key != "record_sha256"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True).encode()).hexdigest()


def _artifact(path, folder):
    data = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            data.update(chunk)
    return {"path": path.relative_to(folder).as_posix(), "sha256": data.hexdigest(), "bytes": path.stat().st_size}


def _path(folder, check_id):
    return Path(folder) / DIRECTORY / (contracts.name(check_id, "check ID") + ".json")


def _matches(record, binding, check):
    return (isinstance(record, dict) and record.get("version") == 1 and record.get("phase") == "baseline"
            and record.get("requirement_id") == check["id"] and record.get("argv") == check["argv"]
            and record.get("cwd") == check["cwd"]
            and all(record.get(key) == binding[key] for key in contracts.BINDING_KEYS)
            and record.get("record_sha256") == _digest(record))


def _refusal(check_id, record):
    status = record["status"]
    if status == "passed":
        return (f"baseline check already passes: {check_id}. It cannot prove this work; "
                "declare a check that fails before the change, or remove expect_fail_before")
    return f"baseline check is inconclusive ({record.get('reason') or status}): {check_id}"


def _execute(directory, work, files, check, timeout):
    """Run one check in ``work`` and classify it. The record has no job binding yet."""
    directory.mkdir(parents=True, exist_ok=True)
    stdout_path = directory / (check["id"] + ".stdout.log")
    stderr_path = directory / (check["id"] + ".stderr.log")
    record = {"version": 1, "phase": "baseline", "requirement_id": check["id"],
              "argv": check["argv"], "cwd": check["cwd"], "started_at": evidence.now(),
              "exit_code": None, "reason": ""}
    started = time.monotonic()
    record["before_snapshot_id"] = evidence.snapshot(work, files)["snapshot_id"]
    try:
        with stdout_path.open("wb") as stdout, stderr_path.open("wb") as stderr:
            process = subprocess.Popen(check["argv"], cwd=work / check["cwd"], shell=False,
                                       stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr)
            try:
                record["exit_code"] = process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                record["reason"] = f"timed out after {timeout:g}s"
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
    except OSError as error:
        record["reason"] = f"could not start: {error.strerror or error}"
    for path in (stdout_path, stderr_path):
        if not path.exists():
            path.touch()
    record["ended_at"] = evidence.now()
    record["after_snapshot_id"] = evidence.snapshot(work, files)["snapshot_id"]
    code = record["exit_code"]
    if not record["reason"]:
        if code in INCONCLUSIVE_EXIT_CODES:
            record["reason"] = f"exit {code} means the command could not run"
        elif record["before_snapshot_id"] != record["after_snapshot_id"]:
            record["reason"] = "the check changed the scoped files"
    record["status"] = "inconclusive" if record["reason"] else "passed" if code == 0 else REQUIRED
    record["elapsed_s"] = round(time.monotonic() - started, 3)
    if record["status"] != REQUIRED:
        raise BaselineError(_refusal(check["id"], record), subject=check["id"], exit_code=record["exit_code"],
                            kind="already_passes" if record["status"] == "passed" else "inconclusive")
    return record


def _sample(work, files, measure, timeout):
    import measurements
    try:
        return measurements.sample(work, files, measure, timeout=timeout)
    except measurements.MeasurementError as error:
        raise BaselineError(str(error), kind="measurement_unusable", subject=measure["id"]) from error


def _log_refusal(root, contract, stage, error):
    """Append one line per refused admission. A refusal leaves no job behind, so this is its only trace.

    Best effort: a logging problem must never change the outcome of an admission.
    """
    if error.kind == "parent_only":
        return
    try:
        row = {"version": 1, "at": evidence.now(), "stage": stage, "kind": error.kind, "subject": error.subject,
               "message": str(error)[:400], "contract_id": (contract or {}).get("contract_id", ""),
               "contract_fingerprint": contracts.fingerprint(contract) if contract else ""}
        if error.exit_code is not None:
            row["exit_code"] = error.exit_code
        path = root / ".rig" / REFUSAL_LOG
        if path.is_symlink() or not path.parent.is_dir():
            return
        if path.exists() and path.stat().st_size > MAX_REFUSAL_LOG_BYTES:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            path.write_text("\n".join(lines[len(lines) // 2:]) + "\n", encoding="utf-8")  # keep the newer half
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(row, sort_keys=True, ensure_ascii=True) + "\n")
    except (OSError, ValueError):
        pass


def refusals(repo, *, limit=200):
    """Read-only: the most recent refused admissions and how many of each kind the log holds."""
    path = evidence.repository(repo) / ".rig" / REFUSAL_LOG
    rows = []
    if path.is_file() and not path.is_symlink():
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and row.get("version") == 1:
                rows.append(row)
    counts = {}
    for row in rows:
        counts[row.get("kind", "refused")] = counts.get(row.get("kind", "refused"), 0) + 1
    return {"total": len(rows), "by_kind": dict(sorted(counts.items())), "recent": rows[-limit:] if limit else []}


def host_only(root, folder=None):
    if os.environ.get("RIG_JOB_ID") or os.environ.get("RIG_JOB_DIR"):
        raise BaselineError("baseline checks are parent-only", kind="parent_only")
    import sandbox_provider
    try:
        provider = sandbox_provider.provider_for(root, folder).name
    except sandbox_provider.SandboxError as error:
        raise BaselineError(f"cannot choose where to run baseline checks: {error}", kind="sandbox_error") from error
    if provider != "host":
        # A check must run where the job runs, and that container does not exist before activation.
        raise BaselineError("expect_fail_before is not supported with the container sandbox yet; "
                            "remove it from the contract or run this job on the host", kind="sandbox_unsupported")


def prepare(repo, acceptance_contract, files, *, timeout=None):
    """Run the expected-red checks of a contract before admission, outside the admission lock.

    Returns None when there is nothing to run, otherwise an opaque value for
    ``bind``. Raises BaselineError unless every such check is red, so a contract
    that cannot be proven is refused before any reservation exists. An invalid
    contract returns None: admission reports that error itself.
    """
    if acceptance_contract is None:
        return None
    try:
        root = evidence.repository(repo)
        contract = contracts.normalize(root, acceptance_contract, files)
        scope = evidence.normalize_files(root, files)
    except ValueError:
        return None
    import measurements
    checks, measures = wanted(contract), measurements.wanted(contract)
    if not checks and not measures:
        return None
    try:
        host_only(root)
    except BaselineError as error:
        _log_refusal(root, contract, "before-admission", error)
        raise
    # Removed by discard(); if a failed admission never reaches it, when this value is dropped.
    holder = tempfile.TemporaryDirectory(prefix="rig-baseline-", ignore_cleanup_errors=True)
    directory = Path(holder.name)
    limit = TIMEOUT_SECONDS if timeout is None else timeout
    try:
        records = {check_id: _execute(directory, root, scope, checks[check_id], limit) for check_id in sorted(checks)}
        measured = {measure_id: _sample(root, scope, measures[measure_id], limit) for measure_id in sorted(measures)}
    except BaseException as error:
        holder.cleanup()
        if isinstance(error, BaselineError):
            _log_refusal(root, contract, "before-admission", error)
        raise
    return {"contract_fingerprint": contracts.fingerprint(contract), "directory": directory,
            "records": records, "measures": measured, "holder": holder}


def discard(prepared):
    """Remove the temporary output of ``prepare``. Safe to call with None and more than once."""
    if prepared:
        prepared["holder"].cleanup()


def bind(repo, job_dir, reservation, prepared=None, *, timeout=None):
    """``_bind``, with any refusal recorded in the refusal log before it propagates."""
    try:
        return _bind(repo, job_dir, reservation, prepared, timeout=timeout)
    except BaselineError as error:
        _log_refusal(evidence.repository(repo), reservation.get("acceptance_contract"), "admission", error)
        raise


def _bind(repo, job_dir, reservation, prepared=None, *, timeout=None):
    """Attach red baselines to a freshly admitted attempt, inside the caller's rollback.

    The prepared results are accepted only for the same contract and only if the
    scoped content is still what the baseline observed. Without usable prepared
    results (for example a contract carried by an existing reservation) each
    check is run here instead. A red record for this exact attempt is reused.
    """
    import measurements
    contract = reservation.get("acceptance_contract")
    checks, measures = wanted(contract), measurements.wanted(contract)
    if not checks and not measures:
        return []
    root, folder = evidence.repository(repo), Path(job_dir).resolve()
    host_only(root, folder)
    work = evidence.work_root(root, folder)
    binding = {key: reservation[key] for key in contracts.BINDING_KEYS}
    files = list(reservation.get("declared_files") or reservation.get("files") or [])
    usable = bool(prepared) and prepared["contract_fingerprint"] == binding["contract_fingerprint"]
    directory = folder / DIRECTORY
    records = []
    for check_id in sorted(checks):
        check = checks[check_id]
        record = evidence.read_json(_path(folder, check_id))
        if _matches(record, binding, check) and record.get("status") == REQUIRED:
            records.append(record)
            continue
        if usable:
            record = dict(prepared["records"][check_id])
            if evidence.snapshot(work, files)["snapshot_id"] != record["before_snapshot_id"]:
                raise BaselineError("scoped files changed between the baseline check and admission; "
                                    f"start again: {check_id}", kind="content_changed", subject=check_id)
            directory.mkdir(exist_ok=True)
            for kind in ("stdout", "stderr"):
                name = f"{check_id}.{kind}.log"
                shutil.copyfile(prepared["directory"] / name, directory / name)
        else:
            record = _execute(directory, work, files, check, TIMEOUT_SECONDS if timeout is None else timeout)
        record.update(binding)
        for kind in ("stdout", "stderr"):
            record[kind] = _artifact(directory / f"{check_id}.{kind}.log", folder)
        record["record_sha256"] = _digest(record)
        evidence.write_json(_path(folder, check_id), record)
        records.append(record)
    for measure_id in sorted(measures):
        measure = measures[measure_id]
        if measurements.load(folder, binding, measure, "before") is not None:
            continue
        if usable:
            record = prepared["measures"][measure_id]
            if evidence.snapshot(work, files)["snapshot_id"] != record["snapshot_id"]:
                raise BaselineError("scoped files changed between the baseline measurement and admission; "
                                    f"start again: {measure_id}", kind="content_changed", subject=measure_id)
        else:
            record = _sample(work, files, measure, timeout)
        records.append(measurements.store(folder, binding, "before", record))
    return records


def require_red(folder, frozen, check):
    """The stored red baseline for one check of a frozen contract, or ContractError."""
    folder = Path(folder)
    path = _path(folder, check["id"])
    record = None if path.is_symlink() or path.parent.is_symlink() else evidence.read_json(path)
    if not record:
        raise contracts.ContractError("missing red baseline for check: " + check["id"])
    if not _matches(record, frozen, check):
        raise contracts.ContractError("baseline changed or belongs to another contract or attempt: " + check["id"])
    code = record.get("exit_code")
    if (record.get("status") != REQUIRED or type(code) is not int or code == 0 or code in INCONCLUSIVE_EXIT_CODES
            or not record.get("before_snapshot_id")
            or record.get("before_snapshot_id") != record.get("after_snapshot_id")):
        raise contracts.ContractError("baseline was not red before the work: " + check["id"])
    base = (folder / DIRECTORY).resolve()
    for key in ("stdout", "stderr"):
        value = record.get(key)
        if not isinstance(value, dict) or not isinstance(value.get("path"), str):
            raise contracts.ContractError("baseline output is missing: " + check["id"])
        output = (folder / value["path"]).resolve()
        if not output.is_relative_to(base) or not output.is_file() or _artifact(output, folder.resolve())["sha256"] != value.get("sha256"):
            raise contracts.ContractError("baseline output changed: " + check["id"])
    return record


def summary(folder, contract):
    """Read-only view for job inspection: check ID to status, exit code and snapshot."""
    result = {}
    for check_id in sorted(wanted(contract)):
        record = evidence.read_json(_path(folder, check_id)) or {}
        result[check_id] = {"status": record.get("status") or "missing", "exit_code": record.get("exit_code"),
                            "snapshot_id": record.get("before_snapshot_id") or "", "reason": record.get("reason") or ""}
    return result


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description="List admissions refused by a baseline check or measurement. Read-only.")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = refusals(args.repo, limit=max(0, args.limit))
    except ValueError as error:
        parser.exit(2, f"rig job refusals: {error}\n")
    if args.json:
        print(json.dumps(result, indent=2))
        return 0
    print(f"{result['total']} refused admission(s)"
          + ("" if not result["by_kind"] else ": " + ", ".join(f"{count} {kind}" for kind, count in result["by_kind"].items())))
    for row in result["recent"]:
        print(f"{row.get('at', '')}  {row.get('kind', ''):<20} {row.get('subject', '')}  {row.get('message', '')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
