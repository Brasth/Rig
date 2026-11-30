#!/usr/bin/env python3
"""Parent-only wrapper launch: admit, write the brief, detach installed run-worker.sh."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import admission  # noqa: E402
import context_packages  # noqa: E402
import child_mcp  # noqa: E402
import harness as rig_harness  # noqa: E402
import jobs as rig_jobs  # noqa: E402
import opencode_policy  # noqa: E402
import route as rig_route  # noqa: E402

JOB_ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")
LAUNCH_WORKERS = frozenset({"grok", "codex", "claude", "cursor", "opencode", "omp", "pi", "agy", "devin", "mimo"})
LAUNCH_KEYS = frozenset({
    "id", "case", "role", "worker", "model", "effort", "access", "files", "brief",
    "queue_id", "reservation_id", "attempt_id", "owner_token", "owner_session",
    "writer_job_id", "continues_job_id", "writer_snapshot_id", "writer_cli", "writer_model",
    "writer_provider", "writer_job_ids", "writer_snapshot_ids", "writer_providers",
    "review_mode", "live", "routing", "assessment", "resources", "task_domain", "research_sources",
    "workflow_id", "workflow_node_id", "workflow_spec_hash", "workflow_attempt",
    "allow_read_overlap_reservations", "acceptance_contract", "context_package", "preparation",
    # Internal scheduler suffix, appended only after the raw brief is validated.
    "workflow_shared_context",
})
OBJECT_LAUNCH_KEYS = frozenset({
    "files", "routing", "assessment", "resources", "writer_job_ids", "research_sources",
    "writer_snapshot_ids", "writer_providers", "allow_read_overlap_reservations", "acceptance_contract", "context_package",
    "preparation",
})
WRAPPER_ENV = (
    "PATH", "HOME", "USER", "LANG", "LC_ALL", "LC_CTYPE", "TZ", "TMPDIR",
    "RIG_HOME", "RIG_PARENT", "RIG_SKIP_MODEL_CATALOG", "RIG_SKIP_UPDATE_CHECK",
    "RIG_THREAD", "RIG_OWNER_SESSION", "GROK_SESSION_ID", "CODEX_THREAD_ID", "CODEX_SESSION_ID",
    "OPENCODE_CONFIG", "OMP_MCP", "PI_CODING_AGENT_DIR", "PI_AGENT_DIR", "AGY_MCP",
)
TERMINAL_STATUSES = frozenset({"ok", "fail", "timeout", "cancelled"})
STRING_LAUNCH_KEYS = LAUNCH_KEYS - OBJECT_LAUNCH_KEYS


def run_resume_command(command, fresh_command, job_dir, fresh_session=""):
    """Run under the admitted supervisor; retry only a pre-work session error.

    The supervisor retains its PID/group across both invocations. Cancellation
    and wrapper process observation therefore cover the entire attempt.
    """
    folder = Path(job_dir)
    log = folder / "resume-attempt.log"
    with log.open("wb") as evidence:
        child = subprocess.Popen(command, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        while chunk := child.stdout.read1(65536):
            evidence.write(chunk)
            evidence.flush()
            sys.stdout.buffer.write(chunk)
            sys.stdout.buffer.flush()
        child.stdout.close()
        code = child.wait()
    # A complete, narrow plain-text diagnostic is deliberate: arbitrary worker
    # errors and structured activity must never replay a partially executed task.
    raw = log.read_bytes() if log.stat().st_size <= 8192 else b""
    text = raw.decode("utf-8", errors="replace").strip()
    session_error = re.fullmatch(
        r"(?:error:\s*)?(?:session (?:not found|does not exist)(?::[^\n]+)?|"
        r"no (?:saved )?session found(?: (?:with|for)(?: id)? [^\n]+)?|"
        r"(?:unknown|unrecognized|unexpected) (?:option|argument) ['\"]?"
        r"(?:--resume|--session|-r)['\"]?)\.?", text, re.IGNORECASE)
    rows = admission._process_table()
    def still_exists(pid):
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
    # ps itself appears in its snapshot but has exited by the time it returns.
    group_clear = rows is not None and not any(
        pid != os.getpid() and pgid == os.getpgrp() and not stat.startswith("Z") and still_exists(pid)
        for pid, _ppid, pgid, stat in rows)
    cancelled = (folder / "cancel.json").exists() or any((folder / "cancellation").glob("*.json"))
    if (code != 0 and session_error and group_clear and not cancelled
            and not child_mcp.handshake_connected(folder)
            and not (folder / "activity.json").exists()):
        admission._write(folder / "resume-fallback.json", {
            "continuation_mode": "fresh-fallback", "session_id": fresh_session,
            "first_exit_code": code, "evidence": str(log),
        })
        print("run-worker: native resume rejected before work; starting one fresh invocation", flush=True)
        os.execvp(fresh_command[0], fresh_command)
    return code


class LaunchError(ValueError):
    pass


def installed_wrapper() -> Path:
    home = Path(os.environ.get("RIG_HOME") or (Path.home() / ".rig")).expanduser().resolve()
    path = (home / "scripts" / "run-worker.sh").resolve()
    if not path.is_file():
        raise LaunchError(f"installed run-worker.sh missing: {path}")
    try:
        path.relative_to(home)
    except ValueError as error:
        raise LaunchError("wrapper path escaped install root") from error
    return path


def _require_string(value, name: str) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise LaunchError(f"{name} must be a string")
    if "\0" in value:
        raise LaunchError(f"{name} contains NUL")
    return value


def _job_id(raw: str) -> str:
    job_id = (raw or "").strip() or rig_jobs.new_job_id()
    if job_id in {".", ".."} or not JOB_ID_RE.fullmatch(job_id):
        raise LaunchError(f"invalid job id '{job_id}'")
    return job_id


def _files(files) -> list[str]:
    if files is None:
        return []
    if not isinstance(files, list) or any(not isinstance(item, str) or not item or "\0" in item for item in files):
        raise LaunchError("files must be a JSON array of nonempty paths")
    return files


def _string_list(value, name: str):
    if value in (None, ""):
        return None
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise LaunchError(f"{name} must be an array of strings")
    return value


def _require_continues_job(repo, continues_job_id: str) -> str:
    job_id = (continues_job_id or "").strip()
    if not job_id:
        return ""
    if job_id in {".", ".."} or not JOB_ID_RE.fullmatch(job_id):
        raise LaunchError(f"invalid continues_job_id '{job_id}'")
    path = rig_jobs.jobs_dir(repo) / job_id
    job = rig_jobs.load_job(path, include_activity=False) if path.is_dir() else None
    if job is None:
        raise LaunchError(f"continues_job_id '{job_id}' does not exist")
    job = rig_jobs.project_job(job)
    effective = str(job.get("effective") or job.get("status") or "")
    if effective == "cancelled":
        raise LaunchError("cancelled predecessor cannot be continued")
    if effective not in TERMINAL_STATUSES:
        raise LaunchError(f"continues_job_id '{job_id}' is not terminal (status {effective})")
    return job_id


def _access(role: str, access: str) -> str:
    value = (access or "").strip() or ("read" if role.lower() in {"review", "reviewer", "explore", "explorer", "verify"} else "write")
    if value not in {"read", "write"}:
        raise LaunchError("access must be read|write")
    return value


def _wrapper_env(extra: dict[str, str]) -> dict[str, str]:
    env = {}
    for key in WRAPPER_ENV:
        if key in os.environ and os.environ[key] != "":
            env[key] = os.environ[key]
    env.update(extra)
    env.pop("LD_PRELOAD", None)
    env.pop("DYLD_INSERT_LIBRARIES", None)
    return env


def _append_log(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab") as stream:
        data = text if text.endswith("\n") else text + "\n"
        stream.write(data.encode("utf-8", errors="replace"))
        stream.flush()
        os.fsync(stream.fileno())


def _drop(repo, record, owner, rationale: str):
    try:
        admission.release(
            repo,
            reservation_id=record["reservation_id"],
            attempt_id=record["attempt_id"],
            owner_token=record["owner_token"],
            owner=owner,
            rationale=rationale,
            mode="launch_failed",
        )
    except (admission.AdmissionError, OSError, TypeError, ValueError):
        pass


def _fail_job(job_dir: Path, job_id: str, worker: str, role: str, summary: str, record=None, **fields) -> None:
    now = rig_jobs.iso_now()
    rig_jobs.write_job_files(
        job_dir, job_id, worker, role, "fail", 1, now, now, summary,
        kind="wrapper", executor_kind="wrapper", execution_mode="not_started",
        reservation=record, capture_evidence=False, **{k: v for k, v in fields.items() if k in {"model", "effort", "files", "writer_job_id", "writer_snapshot_id"}},
    )


def _result_status(job_dir: Path) -> str:
    path = Path(job_dir) / "result.json"
    if not path.is_file():
        return ""
    try:
        obj = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return ""
    if not isinstance(obj, dict):
        return ""
    status = str(obj.get("status") or "")
    return status if status in TERMINAL_STATUSES else ""


def _attach_wrapper_pid(job_dir: Path, pid: int) -> str:
    """Write wrapper.pid sidecar and return observed status only (no post-spawn meta patch)."""
    Path(job_dir).mkdir(parents=True, exist_ok=True)
    (Path(job_dir) / "wrapper.pid").write_text(str(int(pid)) + "\n")
    meta = rig_jobs._read_meta_dict(job_dir)
    status = str(meta.get("status") or "")
    if status in TERMINAL_STATUSES:
        return status
    done = _result_status(job_dir)
    if done:
        return done
    return status or "running"


def _spawn_wrapper(argv: list[str], *, cwd: str, env: dict[str, str], log) -> subprocess.Popen:
    return subprocess.Popen(
        argv,
        cwd=cwd,
        env=env,
        stdout=log,
        stderr=log,
        stdin=subprocess.DEVNULL,
        start_new_session=True,
        close_fds=True,
    )


def launch(repo, **kwargs) -> dict:
    import harness
    harness.assert_project_enabled(repo)
    unknown = sorted(set(kwargs) - LAUNCH_KEYS)
    if unknown:
        raise LaunchError(f"unknown launch argument: {unknown[0]}")
    if "workflow_attempt" in kwargs and kwargs["workflow_attempt"] not in (None, "") and not isinstance(kwargs["workflow_attempt"], str):
        kwargs["workflow_attempt"] = str(kwargs["workflow_attempt"])
    for key in STRING_LAUNCH_KEYS:
        if key in kwargs:
            _require_string(kwargs.get(key), key)
    if "files" in kwargs:
        _files(kwargs.get("files"))
    routing_arg = kwargs.get("routing")
    if routing_arg not in (None, "") and not isinstance(routing_arg, dict):
        raise LaunchError("routing must be an object")
    assessment_arg = kwargs.get("assessment")
    if assessment_arg not in (None, "") and not isinstance(assessment_arg, dict):
        raise LaunchError("assessment must be an object")
    repo = rig_jobs.repo_root(repo)
    harness_file = rig_harness.harness_path(repo)
    if not harness_file.is_file():
        raise LaunchError(f"missing {harness_file} — run: rig init")
    brief = _require_string(kwargs.get("brief"), "brief")
    if not brief.strip():
        raise LaunchError("brief is required")
    case = _require_string(kwargs.get("case"), "case")
    role = _require_string(kwargs.get("role"), "role").strip() or rig_route.classify("", case)
    preparation = kwargs.get("preparation")
    prepared = None
    if preparation not in (None, ""):
        import preparation_binding
        try:
            # Bind the raw brief before any trusted suffix; no admission state is touched yet.
            prepared = preparation_binding.validate_launch(
                repo, preparation, brief=brief, files=_files(kwargs.get("files")),
                acceptance_contract=kwargs.get("acceptance_contract"),
                access=_access(role, _require_string(kwargs.get("access"), "access")),
            )
        except ValueError as error:
            raise LaunchError(str(error)) from error
    else:
        preparation = None
    shared = _require_string(kwargs.get("workflow_shared_context"), "workflow_shared_context")
    if shared:
        if not _require_string(kwargs.get("workflow_id"), "workflow_id"):
            raise LaunchError("workflow_shared_context requires a workflow launch")
        brief += "\n\nShared context:\n" + shared
    try:
        context = context_packages.prepare_launch(repo, kwargs.get("context_package"))
    except context_packages.ContextPackageError as error:
        raise LaunchError(str(error)) from error
    if context is not None:
        brief += "\n\n" + context_packages.render(context)
    worker = _require_string(kwargs.get("worker"), "worker").strip()
    model = _require_string(kwargs.get("model"), "model").strip()
    effort = _require_string(kwargs.get("effort"), "effort").strip()
    live_parent = kwargs.get("live") if kwargs.get("live") is not None else rig_harness.live_parent()
    if live_parent is not None and not isinstance(live_parent, str):
        raise LaunchError("live must be a string")
    live_parent = (live_parent or "").strip()
    effective = rig_harness.effective_workers(repo, live_parent)
    import routing_policy
    picked_routing = routing_arg if isinstance(routing_arg, dict) else None
    assessment_obj = assessment_arg if isinstance(assessment_arg, dict) else None
    import routing_domains
    try:
        task_domain, research_sources = routing_domains.resolve_inputs(
            task_domain=kwargs.get("task_domain", ""),
            research_sources=kwargs.get("research_sources"), routing=picked_routing,
        )
    except ValueError as error:
        raise LaunchError(str(error)) from error
    if not worker:
        choice = rig_route.pick(
            live_parent, effective, role, case,
            writer_job_id=_require_string(kwargs.get("writer_job_id"), "writer_job_id"),
            writer_cli=_require_string(kwargs.get("writer_cli"), "writer_cli"),
            writer_model=_require_string(kwargs.get("writer_model"), "writer_model"),
            writer_provider=_require_string(kwargs.get("writer_provider"), "writer_provider"),
            writer_job_ids=kwargs.get("writer_job_ids"),
            writer_snapshot_ids=kwargs.get("writer_snapshot_ids"),
            writer_providers=kwargs.get("writer_providers"),
            review_mode=_require_string(kwargs.get("review_mode"), "review_mode").strip() or "standalone",
            repo=repo, assessment=assessment_obj,
            task_domain=task_domain, research_sources=research_sources, preparation=preparation,
        )
        if choice.get("spawn") != "run-worker" or not choice.get("worker"):
            raise LaunchError(choice.get("reason") or "no eligible wrapper worker")
        worker = choice["worker"]
        if not model:
            model, effort = choice.get("model") or "", choice.get("effort") or ""
        if picked_routing is None and isinstance(choice.get("routing"), dict):
            picked_routing = choice["routing"]
    import adapters
    if worker not in LAUNCH_WORKERS and worker not in adapters.names():
        raise LaunchError("worker must be grok|codex|claude|cursor|opencode|omp|pi|agy|devin|mimo or an installed adapter")
    if worker == "mimo" and rig_route.classify(role, "") in {"hard", "review"}:
        raise LaunchError("MiMo does not support hard or review jobs")
    job_id = _job_id(_require_string(kwargs.get("id"), "id"))
    ready, reason = child_mcp.worker_mcp_ready(worker, repo=repo)
    if not ready:
        raise LaunchError(reason)
    try:
        rig_harness.assert_spawn_allowed(repo, worker, live_parent)
    except SystemExit as error:
        raise LaunchError(str(error) or "worker is off") from error
    if worker == live_parent:
        raise LaunchError(f"worker '{worker}' equals live parent")
    if not rig_harness.find_worker_bin(worker):
        raise LaunchError(f"binary '{worker}' not on PATH")
    if worker not in effective:
        raise LaunchError(f"worker '{worker}' is not effective for this parent")
    if not model:
        if routing_policy.resolve_mode(repo, None) == "smart":
            try:
                choice = routing_policy.resolve_explicit_worker_choice(
                    live_parent, worker, role, case, repo=repo, assessment=assessment_obj,
                    task_domain=task_domain, research_sources=research_sources,
                    writer_job_id=_require_string(kwargs.get("writer_job_id"), "writer_job_id"),
                    writer_cli=_require_string(kwargs.get("writer_cli"), "writer_cli"),
                    writer_model=_require_string(kwargs.get("writer_model"), "writer_model"),
                    writer_provider=_require_string(kwargs.get("writer_provider"), "writer_provider"),
                    writer_job_ids=kwargs.get("writer_job_ids"),
                    writer_snapshot_ids=kwargs.get("writer_snapshot_ids"),
                    writer_providers=kwargs.get("writer_providers"),
                    review_mode=_require_string(kwargs.get("review_mode"), "review_mode").strip() or "standalone",
                    preparation=prepared,
                )
            except (ValueError, routing_policy.ConfigError) as error:
                raise LaunchError(str(error)) from error
            if choice.get("spawn") != "run-worker":
                raise LaunchError(choice.get("reason") or f"no eligible smart profile for worker '{worker}'")
            model, effort = choice.get("model") or "", choice.get("effort") or ""
            if picked_routing is None and isinstance(choice.get("routing"), dict):
                picked_routing = choice["routing"]
        else:
            model, effort = rig_route.resolved_model_for(worker, rig_route.classify(role, case))
    blocked = rig_route.assert_child_model(model)
    if blocked:
        raise LaunchError(blocked)
    blocked = rig_route.assert_devin_model(worker, model, role)
    if blocked:
        raise LaunchError(blocked)
    blocked = rig_route.assert_opencode_model(worker, model, role, effort)
    if not blocked and worker == opencode_policy.WORKER:
        blocked = opencode_policy.catalog_problem(model)
    if blocked:
        raise LaunchError(blocked)
    if worker == "devin":
        busy = child_mcp.devin_busy_reason(repo, skip_id=job_id)
        if busy:
            raise LaunchError(busy)
    try:
        routing_obj = routing_policy.validate_launch_tuple(
            repo, worker=worker, model=model, effort=effort, role=role, case=case,
            routing=picked_routing, assessment=assessment_obj,
            task_domain=task_domain, research_sources=research_sources,
            executor_kind="wrapper", access=_access(role, _require_string(kwargs.get("access"), "access")),
            preparation=prepared,
        )
    except (ValueError, routing_policy.ConfigError) as error:
        raise LaunchError(str(error)) from error
    instructions = rig_jobs.research_source_instructions(routing_obj)
    if instructions:
        brief += "\n\n" + instructions
    listed = _files(kwargs.get("files"))
    access = _access(role, _require_string(kwargs.get("access"), "access"))
    if access == "read":
        domain = routing_obj.get("task_domain") or {}
        listed = list(dict.fromkeys([*listed, *domain.get("research_sources", [])]))
    review_mode = _require_string(kwargs.get("review_mode"), "review_mode").strip() or "standalone"
    if review_mode not in {"standalone", "independent"}:
        raise LaunchError("review_mode must be standalone|independent")
    writer_job_id = _require_string(kwargs.get("writer_job_id"), "writer_job_id")
    continues_job_id = _require_continues_job(repo, _require_string(kwargs.get("continues_job_id"), "continues_job_id"))
    writer_snapshot_id = _require_string(kwargs.get("writer_snapshot_id"), "writer_snapshot_id")
    writer_cli = _require_string(kwargs.get("writer_cli"), "writer_cli")
    writer_model = _require_string(kwargs.get("writer_model"), "writer_model")
    writer_provider = _require_string(kwargs.get("writer_provider"), "writer_provider")
    writer_job_ids = _string_list(kwargs.get("writer_job_ids"), "writer_job_ids")
    writer_snapshot_ids = _string_list(kwargs.get("writer_snapshot_ids"), "writer_snapshot_ids")
    writer_providers = _string_list(kwargs.get("writer_providers"), "writer_providers")
    resources = kwargs.get("resources")
    try:
        resources = admission.canonical_resources(resources)
    except admission.AdmissionError as error:
        raise LaunchError(str(error)) from error
    workflow_id = _require_string(kwargs.get("workflow_id"), "workflow_id")
    workflow_node_id = _require_string(kwargs.get("workflow_node_id"), "workflow_node_id")
    workflow_spec_hash = _require_string(kwargs.get("workflow_spec_hash"), "workflow_spec_hash")
    workflow_attempt = kwargs.get("workflow_attempt") or 0
    allow_read = kwargs.get("allow_read_overlap_reservations")
    role_kind = rig_route.classify(role, "")
    if writer_job_id and (writer_job_ids is None or writer_job_id not in writer_job_ids):
        writer_job_ids = [writer_job_id, *(writer_job_ids or [])]
    if role_kind == "review":
        try:
            writer_ctx, problem = rig_route._writer_context(
                writer_job_id=writer_job_id, writer_cli=writer_cli, writer_model=writer_model,
                writer_provider=writer_provider, review_mode=review_mode, repo=repo,
                writer_job_ids=writer_job_ids, writer_snapshot_ids=writer_snapshot_ids,
                writer_providers=writer_providers,
            )
        except ValueError as error:
            raise LaunchError(str(error)) from error
        if review_mode == "independent" and problem:
            raise LaunchError(problem)
        independence, rejection = rig_route._review_model(model, writer_ctx)
        if rejection and review_mode == "independent":
            raise LaunchError(rejection)
        writer_snapshot_id = writer_snapshot_id or writer_ctx.get("writer_snapshot_id") or ""
        writer_cli = writer_cli or writer_ctx.get("writer_cli") or ""
        writer_model = writer_model or writer_ctx.get("writer_model") or ""
        writer_provider = writer_provider or writer_ctx.get("writer_provider") or ""
        if writer_ctx.get("writer_job_ids"):
            writer_job_ids = writer_ctx["writer_job_ids"]
        if writer_ctx.get("writer_snapshot_ids"):
            writer_snapshot_ids = writer_ctx["writer_snapshot_ids"]
        if writer_ctx.get("writer_providers"):
            writer_providers = writer_ctx["writer_providers"]
    wrapper = installed_wrapper()
    owner_session = _require_string(kwargs.get("owner_session"), "owner_session").strip()
    initiating_owner = None
    if not owner_session:
        owner_session = next((os.environ.get(key, "") for key in (
            "RIG_OWNER_SESSION", "RIG_THREAD", "CODEX_THREAD_ID", "CODEX_SESSION_ID", "GROK_SESSION_ID",
        ) if os.environ.get(key)), "")
        if not owner_session and workflow_id:
            # Keep the actually observed bare-shell initiator across the
            # job-local launcher session; never adopt identity from the DAG.
            initiating_owner = admission.caller_owner("parent")
        owner_session = owner_session or f"launch-{job_id}"
    owner = admission.caller_owner("parent", owner_session=owner_session)
    if initiating_owner:
        owner["initiating_identity"] = admission.initiating_identity(initiating_owner)
    queue_id = _require_string(kwargs.get("queue_id"), "queue_id")
    reservation_id = _require_string(kwargs.get("reservation_id"), "reservation_id")
    attempt_id = _require_string(kwargs.get("attempt_id"), "attempt_id")
    owner_token = _require_string(kwargs.get("owner_token"), "owner_token")
    job_dir = repo / ".rig" / "jobs" / job_id
    launcher_log = job_dir / "launcher.log"
    brief_path = job_dir / "brief.md"
    record = None
    credentials = None
    context_evidence = None

    def abort_setup(message: str, error: BaseException) -> None:
        try:
            _append_log(launcher_log, message)
            if record is not None:
                try:
                    routing_policy.write_sidecar(job_dir, record["attempt_id"], routing_obj)
                except (OSError, TypeError, ValueError):
                    pass
            _fail_job(job_dir, job_id, worker, role, message, record=record, model=model, effort=effort, files=listed)
        except OSError:
            pass
        if record is not None:
            _drop(repo, record, owner, message)
        raise LaunchError(message) from error

    import baseline_checks
    try:
        # Run outside the admission lock: a slow check must not block other admissions.
        baseline = baseline_checks.prepare(repo, kwargs.get("acceptance_contract"), listed)
    except ValueError as error:
        raise LaunchError(str(error)) from error
    with admission.transaction(repo):
        if preparation is not None:
            import preparation_binding
            try:
                # Ownership boundary: recheck source bytes under the admission lock, before reserve.
                preparation_binding.recheck(repo, preparation)
            except ValueError as error:
                raise LaunchError(str(error)) from error
        try:
            record = admission.reserve(
                repo, job_id=job_id, worker=worker, role=role, model=model, files=listed,
                access=access, owner=owner, owner_session=owner_session,
                queue_id=queue_id, reservation_id=reservation_id, attempt_id=attempt_id,
                owner_token=owner_token, writer_job_id=writer_job_id if role_kind == "review" else "",
                writer_snapshot_id=writer_snapshot_id if role_kind == "review" else "",
                writer_job_ids=writer_job_ids,
                writer_snapshot_ids=writer_snapshot_ids, writer_providers=writer_providers,
                resources=resources, workflow_id=workflow_id, workflow_node_id=workflow_node_id,
                workflow_spec_hash=workflow_spec_hash, workflow_attempt=workflow_attempt,
                allow_read_overlap_reservations=allow_read,
                continues_job_id=continues_job_id, acceptance_contract=kwargs.get("acceptance_contract"),
            )
        except admission.AdmissionError as error:
            raise LaunchError(str(error)) from error
        listed = record.get("declared_files", listed)
        try:
            job_dir.mkdir(parents=True, exist_ok=False)
            credentials = admission.write_credentials(repo, record)
            context_evidence = context_packages.attach_to_job(repo, job_dir, context, record)
            tmp = job_dir / "brief.md.tmp"
            tmp.write_text(brief if brief.endswith("\n") else brief + "\n")
            tmp.replace(brief_path)
            now = rig_jobs.iso_now()
            rig_jobs.write_job_files(
                job_dir, job_id, worker, role, "running", 0, now, "", "",
                kind="wrapper", thread=rig_jobs.current_thread(repo), files=listed,
                model=model, effort=effort, executor_kind="wrapper", execution_mode="live",
                writer_job_id=writer_job_id, continues_job_id=continues_job_id,
                continuation_root_id=str(record.get("continuation_root_id") or ""),
                continuation_depth=int(record.get("continuation_depth") or 0),
                writer_snapshot_id=writer_snapshot_id,
                writer_job_ids=writer_job_ids, writer_snapshot_ids=writer_snapshot_ids,
                writer_providers=writer_providers, reservation=record, capture_evidence=False,
                resources=record.get("resources"), workflow_id=workflow_id,
                workflow_node_id=workflow_node_id, workflow_spec_hash=workflow_spec_hash,
                workflow_attempt=workflow_attempt,
            )
            try:
                # Expected-red contract checks are attached before any worker exists.
                baseline_checks.bind(repo, job_dir, record, baseline)
            except ValueError as error:
                raise LaunchError(str(error)) from error
            finally:
                baseline_checks.discard(baseline)
            routing_policy.write_sidecar(job_dir, record["attempt_id"], routing_obj)
            child_mcp.mark_unknown(job_dir)
            spec = child_mcp.write_job_mcp(job_dir, job_id, repo, worker)
            if not spec["ready"]:
                raise LaunchError(spec["reason"] or "worker MCP is not ready")
            stdout_log = job_dir / "stdout.log"
            if not stdout_log.exists():
                stdout_log.write_text("")
        except FileExistsError as error:
            _drop(repo, record, owner, "job directory already exists")
            raise LaunchError("job directory already exists") from error
        except (OSError, LaunchError, SystemExit, context_packages.ContextPackageError) as error:
            abort_setup(str(error) or "launch setup failed", error)
        except Exception as error:  # a bug in setup: still no half-made job (a brief and no meta) and no reservation left held
            import crash_log
            crash_log.record(repo, "rig_job_launch", error)
            abort_setup(f"launch setup failed: {crash_log.describe(error)}", error)
        extra = {
            "RIG_LIVE": "1",
            "RIG_ROLE": role,
            "RIG_MODEL": model,
            "RIG_EFFORT": effort,
            "RIG_ACCESS": access,
            "RIG_JOB_TASK": rig_jobs.task_title(case),
            "RIG_JOB_FILES_JSON": json.dumps(listed),
            "RIG_WORKFLOW_ID": workflow_id,
            "RIG_WORKFLOW_NODE_ID": workflow_node_id,
            "RIG_WORKFLOW_SPEC_HASH": workflow_spec_hash,
            "RIG_WORKFLOW_ATTEMPT": str(workflow_attempt or ""),
            "RIG_QUEUE_ID": record.get("queue_id") or "",
            "RIG_RESERVATION_ID": record["reservation_id"],
            "RIG_ATTEMPT_ID": record["attempt_id"],
            "RIG_OWNER_TOKEN": record["owner_token"],
            "RIG_OWNER_SESSION": owner_session,
            "RIG_WRITER_JOB_ID": writer_job_id,
            "RIG_CONTINUES_JOB_ID": continues_job_id,
            "RIG_CONTINUATION_ROOT_ID": str(record.get("continuation_root_id") or ""),
            "RIG_CONTINUATION_DEPTH": str(record.get("continuation_depth") or "") if continues_job_id else "",
            "RIG_WRITER_SNAPSHOT_ID": writer_snapshot_id,
            "RIG_WRITER_CLI": writer_cli,
            "RIG_WRITER_MODEL": writer_model,
            "RIG_WRITER_PROVIDER": writer_provider,
            "RIG_REVIEW_MODE": review_mode,
            "RIG_HOME": str(Path(os.environ.get("RIG_HOME") or (Path.home() / ".rig"))),
            "RIG_JOB_ID": job_id,
            "RIG_JOB_DIR": str(job_dir),
            "RIG_REPO": str(repo),
        }
        extra = {key: value for key, value in extra.items() if value != ""}
        extra["RIG_JOB_RESOURCES_JSON"] = json.dumps(
            record.get("resources") if isinstance(record.get("resources"), list) else []
        )
        env = _wrapper_env(extra)
        log = open(launcher_log, "ab")
        try:
            proc = _spawn_wrapper(
                [str(wrapper), worker, job_id, str(brief_path)],
                cwd=str(repo),
                env=env,
                log=log,
            )
        except OSError as error:
            log.close()
            message = f"could not start wrapper: {error}"
            abort_setup(message, error)
        log.close()
        status = _attach_wrapper_pid(job_dir, proc.pid)
        result = {
            "job_id": job_id,
            "worker": worker,
            "role": role,
            "wrapper_pid": proc.pid,
            "status": status,
            "reservation_id": record["reservation_id"],
            "attempt_id": record["attempt_id"],
            "credentials_path": str(credentials),
        }
        if record.get("contract_fingerprint"):
            result["contract_fingerprint"] = record["contract_fingerprint"]
    if context_evidence is not None:
        result["context_package"] = context_packages.reference(context)
        result["context_evidence"] = context_evidence
    return result


def main(argv: list[str]) -> int:
    print("worker_launch.py is the MCP rig_job_launch helper; do not invoke it as a CLI", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
