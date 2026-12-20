#!/usr/bin/env python3
"""Parent acceptance tied to immutable check requirements and scoped content.

The parent tool surface is the orchestration boundary. Local artifacts are not
cryptographic protection from other processes running as the same user.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

import change_evidence as evidence
import acceptance_contract as contracts
import worktree_merge
import worktrees
from admission import mutation_guard


class VerificationError(ValueError):
    pass


@contextmanager
def _lock(folder):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "verification.lock").open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


def _parent_only():
    if os.environ.get("RIG_JOB_ID") or os.environ.get("RIG_JOB_DIR"):
        raise VerificationError("verification mutations are parent-only; child claims cannot authorize checks")


def _meta(folder):
    result = evidence.read_json(folder / "meta.json")
    if not result:
        raise VerificationError("job execution metadata is missing or malformed")
    return result


def _scope(repo, folder):
    return evidence.normalize_files(evidence.work_root(repo, folder), _meta(folder).get("files", []))


def _snapshot(repo, folder, cache=None):
    """The subject snapshot, read from the checkout the job's files live in (its worktree, if any)."""
    return evidence.job_snapshot(repo, folder, _scope(repo, folder), cache=cache)


def _argv(argv):
    if not isinstance(argv, (list, tuple)) or not argv or any(not isinstance(x, str) or "\0" in x for x in argv) or not argv[0]:
        raise VerificationError("check argv must be a nonempty array of strings")
    return list(argv)


def _name(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}", value):
        raise VerificationError("check IDs must be simple nonempty names")
    return value


def _requirements(repo, requirements):
    if not isinstance(requirements, list):
        raise VerificationError("requirements must be an array")
    result, used = [], set()
    for item in requirements:
        if not isinstance(item, dict):
            raise VerificationError("each requirement must contain id, argv, and optional cwd")
        name = _name(item.get("id", item.get("name")))
        if name in used:
            raise VerificationError("required-check IDs must be unique")
        used.add(name)
        result.append({"id": name, "argv": _argv(item.get("argv")),
                       "cwd": evidence.normalize_cwd(repo, item.get("cwd"))})
    return result


def _check_requirements(repo, items, *, field):
    if items is None:
        return []
    if not isinstance(items, list):
        raise VerificationError(f"{field} must be an array")
    result, used = [], set()
    for item in items:
        if not isinstance(item, dict):
            raise VerificationError(f"each entry in {field} must contain id, argv, and optional cwd")
        name = _name(item.get("id", item.get("name")))
        if name in used:
            raise VerificationError(f"{field} IDs must be unique")
        used.add(name)
        result.append({"id": name, "argv": _argv(item.get("argv")),
                       "cwd": evidence.normalize_cwd(repo, item.get("cwd"))})
    return result


def _post_merge_checks(repo, items):
    return _check_requirements(repo, items, field="post_merge_checks")


def _manifest(repo, folder):
    value = evidence.read_json(folder / "requirements.json")
    if not value or value.get("version") != 1:
        raise VerificationError("requirements manifest is missing or malformed")
    value["requirements"] = _requirements(repo, value.get("requirements"))
    value["post_merge_checks"] = _post_merge_checks(repo, value.get("post_merge_checks"))
    criteria = value.get("manual_criteria")
    if not isinstance(criteria, list) or any(not isinstance(x, str) or not x.strip() for x in criteria):
        raise VerificationError("manual criteria are malformed")
    frozen = contracts.load(repo, folder)
    if not value["requirements"] and not criteria and not _measured(frozen):
        raise VerificationError("declare at least one required check or manual criterion")
    contracts.validate_manifest(frozen, value)
    return value


def _measured(frozen):
    return bool(frozen) and any(row["evidence_type"] == "measurement" for row in frozen["contract"]["criteria"])


def _method(manifest, frozen):
    """How acceptance was established. A computed measurement counts with the checks."""
    computed = bool(manifest["requirements"]) or _measured(frozen)
    return "mixed" if computed and manifest["manual_criteria"] else "checks" if computed else "manual"


def _check_rows(folder):
    rows = []
    for path in (folder / "checks").glob("*.json"):
        row = evidence.read_json(path)
        if not row or row.get("version") != 1 or row.get("check_id") != path.stem:
            raise VerificationError("check evidence is malformed")
        _name(row.get("requirement_id"))
        if not isinstance(row.get("sequence"), int) or isinstance(row["sequence"], bool) or row["sequence"] < 1:
            raise VerificationError("check sequence is malformed")
        rows.append(row)
    return sorted(rows, key=lambda row: (int(row.get("sequence", 0)), row.get("started_at", ""), row["check_id"]))


def _idle(folder):
    if (folder / "check-running.json").exists():
        raise VerificationError("an active or interrupted check must finish before this mutation")


def _required_check_summary(folder, requirements):
    latest = {row["requirement_id"]: row for row in _check_rows(folder)}
    failed = [item["id"] for item in requirements
              if item["id"] in latest and latest[item["id"]].get("status") in {"failed", "error"}]
    return {"state": "failed" if failed else "pending", "acceptance": "pending",
            "reason": "required_check_failed: " + ", ".join(failed) if failed else "parent_acceptance_required"}


def _save_assessment(folder, value):
    meta = evidence.read_json(folder / "meta.json") or {}
    # Preserve exact attempt provenance for pending and failed history as well.
    value = {**{key: meta[key] for key in ("reservation_id", "attempt_id") if meta.get(key)}, **value}
    previous = evidence.read_json(folder / "verification.json") or {}
    history = list(previous.get("history", []))
    if previous:
        history.append({key: item for key, item in previous.items() if key != "history"})
    result = {"version": 1, "job_id": folder.name, "assessed_at": evidence.now(), **value, "history": history}
    evidence.write_json(folder / "verification.json", result)
    return result


def record_requirements(repo, job_dir, requirements, manual_criteria, *,
                        post_merge_checks=None,
                        reservation_id="", attempt_id="", owner_token="", owner_session=""):
    _parent_only()
    root, folder = evidence.repository(repo), evidence.job_directory(repo, job_dir)
    required = _requirements(root, requirements)
    criteria = [] if manual_criteria is None else manual_criteria
    if not isinstance(criteria, list) or any(not isinstance(x, str) or not x.strip() for x in criteria):
        raise VerificationError("manual_criteria must be an array of nonempty strings")
    criteria = list(dict.fromkeys(x.strip() for x in criteria))
    if not required and not criteria:
        raise VerificationError("declare at least one required check or manual criterion")
    with mutation_guard(root, folder, "requirements", reservation_id=reservation_id,
                        attempt_id=attempt_id, owner_token=owner_token, owner_session=owner_session), _lock(folder):
        _meta(folder)
        _scope(root, folder)
        _idle(folder)
        frozen = contracts.load(root, folder)
        previous = evidence.read_json(folder / "requirements.json")
        merge_checks = (_post_merge_checks(root, post_merge_checks) if post_merge_checks is not None
                        else _post_merge_checks(root, (previous or {}).get("post_merge_checks")))
        if frozen is not None:
            previous = _manifest(root, folder)
            if previous["requirements"] != required or previous["manual_criteria"] != criteria:
                raise VerificationError("requirements are frozen by acceptance contract; revisions require a fresh attempt")
            if merge_checks != previous.get("post_merge_checks", []):
                raise VerificationError("post_merge_checks are frozen by acceptance contract; revisions require a fresh attempt")
            return previous
        if (folder / "requirements.json").exists() and previous is None:
            raise VerificationError("requirements manifest is malformed")
        if (previous and previous.get("requirements") == required and previous.get("manual_criteria") == criteria
                and _post_merge_checks(root, previous.get("post_merge_checks")) == merge_checks):
            return previous
        if _check_rows(folder):
            old = _manifest(root, folder)
            current = {row["id"]: row for row in required}
            if any(current.get(row["id"]) != row for row in old["requirements"]) or not set(old["manual_criteria"]) <= set(criteria):
                raise VerificationError("requirements cannot be removed or redefined after checks begin; only append")
            if merge_checks != old.get("post_merge_checks", []):
                raise VerificationError("post_merge_checks cannot change after checks begin")
        value = {"version": 1, "job_id": folder.name, "requirements": required, "manual_criteria": criteria,
                 "post_merge_checks": merge_checks,
                 "created_at": (previous or {}).get("created_at", evidence.now()), "updated_at": evidence.now()}
        evidence.write_json(folder / "requirements.json", value)
        previous_assessment = evidence.read_json(folder / "verification.json") or {}
        _save_assessment(folder, {**_required_check_summary(folder, required),
                                  "method": "mixed" if required and criteria else "checks" if required else "manual",
                                  "snapshot_id": previous_assessment.get("snapshot_id", "")})
        return value


def _artifact(path, folder):
    path, folder = Path(path).resolve(), Path(folder).resolve()
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return {"path": path.relative_to(folder).as_posix(), "sha256": digest.hexdigest(), "bytes": path.stat().st_size}


def _container_check(root, folder, command, directory):
    """(argv, (stop, heartbeat), evidence) for a container run, or (None, None, None) for the host.

    Checks must run where the job ran: the same exact argv, in the container, or not at all.
    Anything that stops that from being true refuses the check instead of running it on the host.
    """
    import sandbox_provider
    try:
        provider = sandbox_provider.provider_for(root, folder)
        if provider.name == "host":
            return None, None, None
        token = uuid.uuid4().hex
        stop, beat = folder / "checks" / f".{token}.stop", folder / "checks" / f".{token}.hb"
        argv = provider.check_command(command, evidence.work_root(root, folder) / directory, stop, beat)
        return argv, (stop, beat), {"provider": provider.name, "container": provider.container_info()}
    except sandbox_provider.SandboxError as error:
        raise VerificationError(f"cannot run this check in the sandbox: {error}") from error


def run_check(repo, job_dir, name, argv, cwd=None, on_tick=None, *,
              reservation_id="", attempt_id="", owner_token="", owner_session=""):
    _parent_only()
    root, folder = evidence.repository(repo), evidence.job_directory(repo, job_dir)
    work = evidence.work_root(root, folder)
    command, directory, name = _argv(argv), evidence.normalize_cwd(work, cwd), _name(name)
    container_argv, lease_files, sandbox_record = _container_check(root, folder, command, directory)
    with mutation_guard(root, folder, "check", reservation_id=reservation_id,
                        attempt_id=attempt_id, owner_token=owner_token, owner_session=owner_session):
        with _lock(folder):
            _idle(folder)
            manifest = _manifest(root, folder)
            frozen = contracts.load(root, folder)
            wanted = next((row for row in manifest["requirements"] if row["id"] == name), None)
            if wanted != {"id": name, "argv": command, "cwd": directory}:
                raise VerificationError("check name, argv, and cwd must match its declared requirement exactly")
            subject = _snapshot(root, folder)
            check_id = name + "-" + uuid.uuid4().hex
            checks = folder / "checks"
            checks.mkdir(exist_ok=True)
            rows = _check_rows(folder)
            record = {"version": 1, "job_id": folder.name, "check_id": check_id, "requirement_id": name,
                      "argv": command, "cwd": directory, "started_at": evidence.now(), "status": "running",
                      "sequence": max((row.get("sequence", 0) for row in rows), default=0) + 1,
                      "before_snapshot_id": subject["snapshot_id"], "after_snapshot_id": "", "exit_code": None}
            record.update(reservation_id=reservation_id, attempt_id=attempt_id)
            if sandbox_record:
                record["sandbox"] = sandbox_record  # where the check ran; absent for host runs
            if frozen is not None:
                record.update({key: frozen[key] for key in contracts.BINDING_KEYS})
            evidence.write_json(checks / (check_id + ".json"), record)
            active = {"version": 1, "job_id": folder.name, "check_id": check_id, "name": name,
                      "pid": os.getpid(), "started_at": record["started_at"]}
            evidence.write_json(folder / "check-running.json", active)
            try:
                _save_assessment(folder, {"state": "verifying", "acceptance": "pending", "reason": "check_running",
                                          "snapshot_id": subject["snapshot_id"], "active_check": check_id})
            except BaseException:
                (folder / "check-running.json").unlink(missing_ok=True)
                raise
        process, failure, lease = None, None, None
        stdout_path, stderr_path = checks / (check_id + ".stdout.log"), checks / (check_id + ".stderr.log")
        try:
            with stdout_path.open("wb") as stdout, stderr_path.open("wb") as stderr:
                if container_argv:
                    from sandbox_container import Lease
                    lease = Lease(lease_files[1], lease_files[0]).__enter__()
                process = subprocess.Popen(container_argv or command, cwd=work / directory, shell=False,
                                           stdout=stdout, stderr=stderr)
                active["process_pid"] = process.pid
                evidence.write_json(folder / "check-running.json", active)
                if on_tick:
                    on_tick({**_meta(folder), "job_id": folder.name, "effective": "verifying", "doing": name,
                             "check_id": check_id, "dir": str(folder)})
                record["exit_code"] = process.wait()
        except BaseException as error:
            failure = error
            if process is not None and process.poll() is None and lease is not None:
                # Killing the host-side dc exec client would leave the check running
                # in the container; the supervisor ends its whole tree on this request.
                lease.request_stop()
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    pass
            if process is not None and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            if process is not None:
                record["exit_code"] = process.returncode
            record["error"] = f"{type(error).__name__}: {error}"
        finally:
            try:
                record["ended_at"] = evidence.now()
                try:
                    record["after_snapshot_id"] = _snapshot(root, folder)["snapshot_id"]
                except (OSError, ValueError) as error:
                    record["snapshot_error"] = str(error)
                record["status"] = "error" if failure else "passed" if record["exit_code"] == 0 else "failed"
                for path in (stdout_path, stderr_path):
                    if not path.exists():
                        path.touch()
                log = checks / (check_id + ".log")
                with log.open("wb") as output:
                    for label, path in ((b"stdout\n", stdout_path), (b"\nstderr\n", stderr_path)):
                        output.write(label)
                        with path.open("rb") as source:
                            shutil.copyfileobj(source, output)
                record.update(stdout=_artifact(stdout_path, folder), stderr=_artifact(stderr_path, folder), log=_artifact(log, folder))
                with _lock(folder):
                    evidence.write_json(checks / (check_id + ".json"), record)
                    _save_assessment(folder, {**_required_check_summary(folder, _manifest(root, folder)["requirements"]),
                                              "snapshot_id": record["after_snapshot_id"], "last_check_id": check_id})
            finally:
                (folder / "check-running.json").unlink(missing_ok=True)
                if lease is not None:
                    lease.__exit__(None, None, None)
        if failure is not None:
            raise failure
        return record


def _execution_problem(meta):
    mode = meta.get("execution_mode")
    if mode == "dry_run" or meta.get("dry_run") is True:
        return "dry_run"
    if mode == "retrospective":
        return "retrospective_execution"
    if not isinstance(mode, str) or mode not in {"live", "native", "parent"}:
        return "legacy_execution"
    if meta.get("status") != "ok":
        return "execution_not_ok"
    if (meta.get("ownership_established") is not True
            or any(not isinstance(meta.get(key), str) or not meta[key]
                   for key in ("reservation_id", "attempt_id"))):
        return "unreserved_execution"
    return ""


def _validate_artifacts(folder, row):
    for key in ("stdout", "stderr", "log"):
        value = row.get(key)
        if not isinstance(value, dict) or not isinstance(value.get("path"), str):
            raise VerificationError("check output artifacts are missing")
        path = (folder / value["path"]).resolve()
        if not path.is_relative_to((folder / "checks").resolve()) or not path.is_file():
            raise VerificationError("check output artifact is unavailable")
        if _artifact(path, folder)["sha256"] != value.get("sha256"):
            raise VerificationError("check output artifact changed")


def _required_passes(repo, folder, manifest, snapshot_id):
    rows, latest = _check_rows(folder), {}
    for row in rows:
        latest[row.get("requirement_id")] = row
    selected = []
    for requirement in manifest["requirements"]:
        row = latest.get(requirement["id"])
        if not row:
            raise VerificationError("missing required check: " + requirement["id"])
        if row.get("argv") != requirement["argv"] or row.get("cwd") != requirement["cwd"]:
            raise VerificationError("required check identity changed: " + requirement["id"])
        if row.get("status") != "passed" or row.get("exit_code") != 0:
            raise VerificationError("required check did not pass: " + requirement["id"])
        if row.get("before_snapshot_id") != snapshot_id or row.get("after_snapshot_id") != snapshot_id:
            raise VerificationError("required check did not observe unchanged current content: " + requirement["id"])
        _validate_artifacts(folder, row)
        if manifest.get("contract_fingerprint") and any(
            row.get(key) != manifest.get(key) for key in contracts.BINDING_KEYS
        ):
            raise VerificationError("required check belongs to another contract or attempt: " + requirement["id"])
        selected.append(row["check_id"])
    return selected


def _changed_test_paths(folder, snapshot_id):
    """Test paths that must be named in accept rationale; refuses missing or stale evidence."""
    path = folder / "change-evidence.json"
    report = evidence.read_json(path)
    if report is None:
        if path.exists():
            raise VerificationError("change evidence is malformed")
        if (folder / "change-before.json").exists():
            raise VerificationError("change evidence is missing; capture after-change evidence before accept")
        return []
    stored_snap = report.get("snapshot_id", "")
    if stored_snap and stored_snap != snapshot_id:
        raise VerificationError(
            "change evidence is stale: re-capture after-change evidence for the current subject snapshot")
    observed = report.get("observed_changed_paths")
    if not isinstance(observed, list):
        observed = report.get("files_changed") if isinstance(report.get("files_changed"), list) else []
    if not observed and isinstance(report.get("scoped_changed_paths"), list):
        observed = report["scoped_changed_paths"]
    changed_tests = evidence.test_paths_changed(observed)
    recorded = report.get("test_paths_changed")
    if isinstance(recorded, list) and recorded:
        if not all(isinstance(path, str) for path in recorded):
            raise VerificationError("change evidence test_paths_changed must be an array of paths")
        changed_tests = sorted(set(changed_tests) | set(recorded))
    return changed_tests


def _run_post_merge_checks(repo, folder, checks):
    if not checks:
        return []
    results = []
    for requirement in checks:
        argv, directory = requirement["argv"], requirement["cwd"]
        stdout_path = folder / "checks" / f".post-merge-{requirement['id']}.stdout.log"
        stderr_path = folder / "checks" / f".post-merge-{requirement['id']}.stderr.log"
        stdout_path.parent.mkdir(exist_ok=True)
        started = evidence.now()
        with stdout_path.open("wb") as stdout, stderr_path.open("wb") as stderr:
            process = subprocess.run(argv, cwd=repo / directory if directory else repo, shell=False,
                                     stdout=stdout, stderr=stderr)
        exit_code = process.returncode
        row = {"check_id": requirement["id"], "argv": argv, "cwd": directory, "exit_code": exit_code,
               "status": "passed" if exit_code == 0 else "failed", "started_at": started, "ended_at": evidence.now()}
        results.append(row)
        if exit_code != 0:
            raise VerificationError(
                f"post_merge_check_failed: {requirement['id']} exited {exit_code} "
                f"(argv={json.dumps(argv)}, cwd={json.dumps(directory)})")
    return results


def record_criterion(repo, job_dir, criterion_id, contract_fingerprint, snapshot_id,
                     result, rationale, evidence_refs, *, reservation_id="", attempt_id="",
                     owner_token="", owner_session=""):
    """Explicit parent review assertion, never an objective check execution."""
    _parent_only()
    root, folder = evidence.repository(repo), evidence.job_directory(repo, job_dir)
    criterion_id = contracts.name(criterion_id, "criterion ID")
    rationale = contracts.text(rationale, "review rationale")
    if result not in {"pass", "fail"}:
        raise VerificationError("review result must be pass or fail")
    with mutation_guard(root, folder, "criterion", reservation_id=reservation_id,
                        attempt_id=attempt_id, owner_token=owner_token, owner_session=owner_session) as reservation, _lock(folder):
        _idle(folder)
        frozen = contracts.load(root, folder)
        if not frozen or frozen["contract_fingerprint"] != contract_fingerprint:
            raise VerificationError("review assertion requires this attempt's frozen contract fingerprint")
        _manifest(root, folder)
        criterion = next((row for row in frozen["contract"]["criteria"] if row["id"] == criterion_id), None)
        if not criterion or criterion["evidence_type"] != "review_assertion":
            raise VerificationError("criterion is not a declared review assertion; checks require actual execution")
        current = _snapshot(root, folder)
        if not snapshot_id or current["snapshot_id"] != snapshot_id:
            raise VerificationError("content_changed: review assertion requires the current subject snapshot")
        refs = contracts.artifact_refs(folder, evidence_refs, criterion["artifact_kind"], criterion_id=criterion_id)
        value = {"schema_version": 1, **{key: frozen[key] for key in contracts.BINDING_KEYS},
                 "criterion_id": criterion_id, "assertion_id": uuid.uuid4().hex,
                 "snapshot_id": snapshot_id, "result": result, "rationale": rationale,
                 "evidence_refs": refs, "recorded_at": evidence.now(),
                 "provenance": {"kind": "parent_assertion", "verifier_role": criterion["verifier_role"],
                                "owner_session": owner_session or reservation.get("owner", {}).get("session_id", ""),
                                "cli": os.environ.get("RIG_PARENT", ""), "pid": os.getpid()}}
        # Keep immutable receipts for timeline/history, plus one current pointer.
        target = folder / "criteria"
        if target.is_symlink() or (target / "history").is_symlink():
            raise VerificationError("criterion artifact directories cannot be symlinks")
        evidence.write_json(target / "history" / (value["assertion_id"] + ".json"), value)
        evidence.write_json(target / (criterion_id + ".json"), value)
        _save_assessment(folder, {"state": "failed" if result == "fail" else "pending", "acceptance": "pending",
                                  "reason": "review_assertion_failed" if result == "fail" else "parent_acceptance_required",
                                  "snapshot_id": snapshot_id, "contract_fingerprint": contract_fingerprint})
        return value


def accept(repo, job_dir, decision, snapshot_id, check_ids=None, rationale="", next="complete", *,
           reservation_id="", attempt_id="", owner_token="", owner_session=""):
    _parent_only()
    root, folder = evidence.repository(repo), evidence.job_directory(repo, job_dir)
    if decision not in {"accept", "reject"} or next not in {"complete", "review"}:
        raise VerificationError("decision must be accept/reject and next must be complete/review")
    if not isinstance(rationale, str) or not rationale.strip():
        raise VerificationError("parent acceptance requires a nonempty rationale addressing the criteria")
    if check_ids is not None and (not isinstance(check_ids, list) or any(not isinstance(x, str) for x in check_ids)):
        raise VerificationError("check_ids must be an array of evidence IDs")
    with mutation_guard(root, folder, "accept", reservation_id=reservation_id,
                        attempt_id=attempt_id, owner_token=owner_token, owner_session=owner_session) as reservation, _lock(folder):
        _idle(folder)
        isolated = worktrees.job_record(folder)
        if isolated and (isolated.get("merged") or isolated.get("nothing_to_merge")) and decision == "accept":
            stored = evidence.read_json(folder / "verification.json") or {}
            if stored.get("acceptance") == "accepted" and stored.get("snapshot_id") == snapshot_id:
                return stored  # already merged: the files now live in the base checkout
        meta, manifest = _meta(folder), _manifest(root, folder)
        frozen = contracts.load(root, folder, meta)
        current = _snapshot(root, folder)
        if not snapshot_id or current["snapshot_id"] != snapshot_id:
            raise VerificationError(
                "content_changed: acceptance requires the current subject snapshot "
                f"(given {str(snapshot_id or '')[:12] or 'none'}, current {current['snapshot_id'][:12]}); "
                "re-read the job with rig_job_show, review the changed files, then accept with the current snapshot_id")
        selected = set(check_ids or [])
        known = {row["check_id"] for row in _check_rows(folder)}
        if selected - known:
            raise VerificationError("unknown check evidence reference")
        criterion_outcomes = []
        if decision == "accept":
            problem = _execution_problem(meta)
            if problem:
                raise VerificationError(problem + ": execution cannot be verified")
            changed_tests = _changed_test_paths(folder, snapshot_id)
            missing_tests = [path for path in changed_tests if path not in rationale]
            if missing_tests:
                listed = ", ".join(missing_tests)
                raise VerificationError(
                    "test_files_changed: diff each changed test file in scope, confirm no assertion was removed "
                    "or loosened, then name every changed test path in the accept rationale "
                    f"(missing: {listed})")
            selected.update(_required_passes(root, folder, manifest, snapshot_id))
            criterion_outcomes = contracts.outcomes(root, folder, frozen, snapshot_id, _check_rows(folder))
        method = _method(manifest, frozen)
        values = {"state": "verified" if decision == "accept" else "failed",
                  "acceptance": "accepted" if decision == "accept" else "rejected",
                  "reason": "parent_accepted" if decision == "accept" else "parent_rejected",
                  "method": method, "snapshot_id": snapshot_id, "check_ids": sorted(selected),
                  "rationale": rationale.strip(), "manual_criteria": manifest["manual_criteria"], "next": next,
                  "reservation_id": reservation_id, "attempt_id": attempt_id}
        if frozen is not None:
            values.update(contract_fingerprint=frozen["contract_fingerprint"],
                          contract_id=frozen["contract"]["contract_id"], contract_revision=frozen["contract"]["revision"],
                          criterion_outcomes=criterion_outcomes)
        previous = evidence.read_json(folder / "verification.json") or {}
        if all(previous.get(key) == value for key, value in values.items()):
            return previous
        if reservation.get("stage") == "released":
            raise VerificationError("released attempt permits only an identical accepted completion; start a fresh attempt")
        if isolated and decision == "accept" and next == "complete":
            # The overlap check admission skipped for worktree writers happens here, before acceptance is written.
            try:
                merged = worktree_merge.merge(root, folder, snapshot_id)
            except worktree_merge.GateRefused as error:
                raise VerificationError(f"merge_gate:{error.reason}: {error}") from error
            except worktrees.WorktreeError as error:
                raise VerificationError(f"merge_gate: {error}") from error
            values.update(merge_commit=merged.get("merge_commit", ""), merged_paths=merged.get("changed", []))
            post_merge = manifest.get("post_merge_checks") or []
            if post_merge:
                values["post_merge_checks"] = _run_post_merge_checks(root, folder, post_merge)
        values.update(accepted_at=evidence.now() if decision == "accept" else "",
                      parent_identity={"pid": os.getpid(), "cli": os.environ.get("RIG_PARENT", ""),
                                       "thread": owner_session or reservation.get("owner", {}).get("session_id", "")})
        return _save_assessment(folder, values)


def worker_claims(job_dir):
    value = evidence.read_json(Path(job_dir) / "worker-evidence.json")
    if not value or value.get("version") != 1:
        return {"available": False, "trusted": False, "reason": "missing_or_malformed_child_claims"}
    return {"available": True, "trusted": False, "claims": {key: value.get(key) for key in
            ("summary", "claimed_files", "claimed_checks", "limitations") if key in value}}


def _alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def assessment(repo, job, refresh=False, cache=None):
    root = Path(repo).resolve()
    folder = (Path(job.get("dir") or root / ".rig" / "jobs" / str(job.get("job_id", "")))
              if isinstance(job, dict) else Path(job)).resolve()
    stored = evidence.read_json(folder / "verification.json")
    result = {"state": "unknown", "acceptance": "pending", "reason": "missing_verification",
              "freshness": "not_checked", "snapshot_id": "", "method": "", "accepted_at": "", "next": ""}
    meta = job if isinstance(job, dict) and not refresh else evidence.read_json(folder / "meta.json") or {}
    if stored is None:
        if (folder / "verification.json").exists():
            result["reason"] = "malformed_verification"
        return result
    if stored.get("version") != 1 or not isinstance(stored.get("state"), str) or stored["state"] not in {"unknown", "pending", "verifying", "verified", "failed"}:
        result["reason"] = "malformed_verification"
        return result
    if not isinstance(stored.get("acceptance"), str) or stored["acceptance"] not in {"pending", "accepted", "rejected"}:
        result["reason"] = "malformed_verification"
        return result
    if stored.get("state") == "verified" and (
        stored.get("acceptance") != "accepted"
        or not isinstance(stored.get("method"), str) or stored["method"] not in {"checks", "manual", "mixed"}
        or not isinstance(stored.get("snapshot_id"), str)
        or not re.fullmatch(r"[a-f0-9]{64}", stored["snapshot_id"])
        or not isinstance(stored.get("rationale"), str) or not stored["rationale"].strip()
        or not isinstance(stored.get("accepted_at"), str) or not stored["accepted_at"]
        or not isinstance(stored.get("check_ids"), list)
        or any(not isinstance(value, str) for value in stored["check_ids"])
    ):
        result["reason"] = "malformed_verification"
        return result
    result.update({key: stored.get(key, result[key]) for key in result if key != "freshness"})
    if result["state"] == "verified" and result["acceptance"] != "accepted":
        result.update(state="pending", reason="parent_acceptance_required")
    problem = _execution_problem(meta)
    if problem:
        result.update(state="pending", reason=problem)
        return result
    if stored.get("state") == "verified" and any(
        stored.get(key) != meta.get(key) for key in ("reservation_id", "attempt_id")
    ):
        result.update(state="pending", reason="acceptance_attempt_changed")
        return result
    active = evidence.read_json(folder / "check-running.json")
    if active:
        alive = _alive(active.get("pid")) or _alive(active.get("process_pid"))
        result.update(state="verifying" if alive else "pending",
                      reason="check_running" if alive else "interrupted_check", active_check=active)
        return result
    if (folder / "check-running.json").exists():
        result.update(state="pending", reason="malformed_check_activity")
        return result
    try:
        frozen = contracts.load(root, folder, meta)
        if frozen is not None:
            result["contract_fingerprint"] = frozen["contract_fingerprint"]
            result["contract_id"] = frozen["contract"]["contract_id"]
            result["contract_revision"] = frozen["contract"]["revision"]
            if stored.get("state") == "verified" and stored.get("contract_fingerprint") != frozen["contract_fingerprint"]:
                raise VerificationError("acceptance contract changed")
    except (OSError, ValueError) as error:
        result.update(state="pending", reason=str(error), freshness="unavailable")
        return result
    if not refresh:
        return result
    try:
        current = _snapshot(root, folder, cache=cache)
        result["current_snapshot_id"] = current["snapshot_id"]
        result["freshness"] = "current"
        if stored.get("snapshot_id") != current["snapshot_id"]:
            if result["state"] == "failed":
                result["reason"] = "content_changed; " + result["reason"]
            else:
                result.update(state="pending", reason="content_changed")
        elif stored.get("state") == "verified" and stored.get("acceptance") == "accepted":
            manifest = _manifest(root, folder)
            required_ids = _required_passes(root, folder, manifest, current["snapshot_id"])
            criterion_outcomes = contracts.outcomes(root, folder, frozen, current["snapshot_id"], _check_rows(folder))
            if frozen is not None:
                if stored.get("criterion_outcomes") != criterion_outcomes:
                    raise VerificationError("accepted criterion evidence changed")
                result["criterion_outcomes"] = criterion_outcomes
            if not set(required_ids) <= set(stored["check_ids"]):
                raise VerificationError("required_checks_changed")
            method = _method(manifest, frozen)
            if stored.get("method") != method or stored.get("manual_criteria") != manifest["manual_criteria"]:
                raise VerificationError("acceptance requirements changed")
    except (OSError, ValueError) as error:
        result.update(state="pending", reason=str(error), freshness="unavailable")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    required = commands.add_parser("requirements")
    required.add_argument("id")
    required.add_argument("--file", required=True)
    check = commands.add_parser("check")
    check.add_argument("id")
    check.add_argument("--name", required=True)
    check.add_argument("--cwd")
    accepted = commands.add_parser("accept")
    accepted.add_argument("id")
    accepted.add_argument("--decision", choices=("accept", "reject"), required=True)
    accepted.add_argument("--snapshot-id", required=True)
    accepted.add_argument("--checks", default="")
    accepted.add_argument("--rationale", required=True)
    accepted.add_argument("--next", choices=("complete", "review"), default="complete")
    criterion = commands.add_parser("criterion")
    criterion.add_argument("id")
    criterion.add_argument("--file", required=True, help="Review assertion JSON")
    measure = commands.add_parser("measure")
    measure.add_argument("id")
    measure.add_argument("--name", required=True, help="Measure ID from the job's acceptance contract")
    for command in (required, check, accepted, criterion, measure):
        command.add_argument("--reservation-id", default="")
        command.add_argument("--attempt-id", default="")
        command.add_argument("--owner-session", default="")
    import sys
    arguments = sys.argv[1:]
    command_argv = []
    if "--" in arguments:
        delimiter = arguments.index("--")
        arguments, command_argv = arguments[:delimiter], arguments[delimiter + 1:]
    args = parser.parse_args(arguments)
    try:
        _parent_only()
        # Job IDs retain the shared safe-ID and unique-partial lookup contract;
        # required-check names have their own narrower filename convention.
        import jobs as rig_jobs
        folder = Path(rig_jobs.resolve_job(evidence.repository(args.repo), args.id)["dir"])
        ownership = {"reservation_id": args.reservation_id, "attempt_id": args.attempt_id,
                     "owner_token": os.environ.get("RIG_OWNER_TOKEN", ""), "owner_session": args.owner_session}
        if args.command == "requirements":
            manifest = evidence.read_json(args.file)
            if manifest is None:
                raise VerificationError("manifest file is malformed")
            result = record_requirements(args.repo, folder, manifest.get("requirements", []), manifest.get("manual_criteria", []),
                                         post_merge_checks=manifest.get("post_merge_checks"), **ownership)
        elif args.command == "criterion":
            path = Path(args.file)
            if path.stat().st_size > contracts.MAX_CONTRACT_BYTES:
                raise VerificationError("review assertion exceeds 256 KiB")
            assertion = evidence.read_json(path)
            fields = {"criterion_id", "contract_fingerprint", "snapshot_id", "result", "rationale", "evidence_refs"}
            if not assertion or set(assertion) != fields:
                raise VerificationError("review assertion has missing or unsupported fields")
            result = record_criterion(args.repo, folder, **assertion, **ownership)
        elif args.command == "measure":
            import measurements
            result = measurements.run_after(args.repo, folder, args.name, **ownership)
        elif args.command == "check":
            result = run_check(args.repo, folder, args.name, command_argv, cwd=args.cwd, **ownership)
        else:
            result = accept(args.repo, folder, args.decision, args.snapshot_id,
                            [value for value in args.checks.split(",") if value], args.rationale, args.next, **ownership)
    except (OSError, ValueError) as error:
        parser.exit(2, f"rig verification: {error}\n")
    print(json.dumps(result, ensure_ascii=True))


if __name__ == "__main__":
    main()
