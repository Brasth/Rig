#!/usr/bin/env python3
import json
import os
import queue
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from protocol_test_support import read_guidance
from pathlib import Path

from repo_test_support import initialize_project

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ask  # noqa: E402
import jobs  # noqa: E402
import job_metadata
import rig_mcp  # noqa: E402


def _run_rig(repo: Path, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    merged = os.environ.copy()
    merged["RIG_HOME"] = str(ROOT)
    merged["PATH"] = f"{ROOT / 'bin'}:{merged.get('PATH', '')}"
    merged["RIG_SKIP_UPDATE_CHECK"] = "1"
    if env:
        merged.update(env)
    return subprocess.run(
        [str(ROOT / "bin" / "rig"), *args],
        cwd=repo,
        env=merged,
        text=True,
        capture_output=True,
        check=False,
    )


def _alarm_run(seconds: float, fn):
    def _raise(_signum, _frame):
        raise TimeoutError(f"hung after {seconds}s")

    prev = signal.signal(signal.SIGALRM, _raise)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        return fn()
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, prev)


def _mcp_ndjson(messages: list, finish, *, progress: bool, timeout: float = 5) -> subprocess.CompletedProcess:
    """Keep the transport open and finish only after an observable server event.

    A sleep started before Python imports could complete the job before the
    server ever observed it, hiding the progress notification being tested.
    """
    command = [sys.executable, "-u", str(ROOT / "scripts" / "rig_mcp.py")]
    proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)
    received = queue.Queue()
    def read():
        for line in proc.stdout:
            received.put(line)
        received.put(None)
    reader = threading.Thread(target=read)
    reader.start()
    lines = []
    deadline = time.monotonic() + timeout
    try:
        outgoing = list(messages)
        if not progress:
            outgoing.append({"jsonrpc": "2.0", "id": 3, "method": "ping"})
        for message in outgoing:
            proc.stdin.write(json.dumps(message) + "\n")
        proc.stdin.flush()
        finished = False
        while True:
            line = received.get(timeout=max(0.001, deadline - time.monotonic()))
            if line is None:
                raise AssertionError("MCP exited before completing wait: " + "".join(lines))
            lines.append(line)
            message = json.loads(line)
            trigger = message.get("method") == "notifications/progress" if progress else message.get("id") == 3
            if trigger and not finished:
                finish()
                finished = True
            if message.get("id") == 2:
                break
        proc.stdin.close()
        proc.wait(timeout=max(0.001, deadline - time.monotonic()))
        return subprocess.CompletedProcess(command, proc.returncode, "".join(lines), proc.stderr.read())
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=3)
        reader.join(timeout=3)
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            stream.close()


def _init_and_wait(repo: Path, job_id: str, meta: dict | None = None) -> list:
    params = {
        "name": "rig_job_wait",
        "arguments": {"repo": str(repo), "id": job_id},
    }
    if meta is not None:
        params["_meta"] = meta
    return [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "t", "version": "1"},
            },
        },
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": params,
        },
    ]


class WaitContract(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.repo = Path(self.td.name)
        initialize_project(self.repo)
        self.d = self.repo / ".rig" / "jobs" / "wait-job"
        self.d.mkdir(parents=True)
        (self.d / "brief.md").write_text("do the work\n")
        self._write_meta("running")

    def _write_meta(self, status: str) -> None:
        # The MCP observer reads concurrently: mirror production's atomic
        # replacement so a truncated fixture never looks like a changed attempt.
        job_metadata.write_json_atomic(self.d / "meta.json", {
            "job_id": "wait-job", "worker": "claude", "role": "implement",
            "status": status, "pid": os.getpid(), "model": "claude-sonnet-5",
            "effort": "medium", "summary": "done" if status == "ok" else "",
        })

    def _finish_ok(self) -> None:
        self._write_meta("ok")
        job_metadata.write_json_atomic(self.d / "result.json", {"status": "ok"})

    def test_timeout_0_running_is_124(self):
        code, text = jobs.wait_job(self.repo, "wait-job", timeout=0)
        self.assertEqual(code, 124)
        self.assertIn("RUNNING wait-job", text)

    def test_omit_timeout_already_ask_is_2(self):
        ask.write_ask(self.d, "Bash", {"command": "git status"}, "t-ask")
        code, text = _alarm_run(3, lambda: jobs.wait_job(self.repo, "wait-job"))
        self.assertEqual(code, 2)
        self.assertIn("ASK wait-job", text)
        self.assertIn("rig_job_allow(id='wait-job')", text)
        self.assertIn("Do not call rig_job_wait again until", text)

    def test_omit_timeout_already_ok_is_0(self):
        self._finish_ok()
        code, text = _alarm_run(3, lambda: jobs.wait_job(self.repo, "wait-job"))
        self.assertEqual(code, 0)
        self.assertIn("wait-job", text)

    def test_timeout_cap_running_is_124_quickly(self):
        t0 = time.time()
        code, text = jobs.wait_job(self.repo, "wait-job", timeout=0.4)
        elapsed = time.time() - t0
        self.assertEqual(code, 124)
        self.assertIn("RUNNING wait-job", text)
        self.assertLess(elapsed, 1.0)

    def test_mcp_omit_timeout_already_ask(self):
        ask.write_ask(self.d, "Bash", {"command": "git status"}, "t-mcp-ask")
        out = _alarm_run(
            3,
            lambda: rig_mcp.call_tool(
                "rig_job_wait",
                {"repo": str(self.repo), "id": "wait-job"},
            ),
        )
        self.assertIn("ASK", out["content"][0]["text"])
        self.assertNotIn("isError", out)

    def test_mcp_omit_timeout_already_ok(self):
        self._finish_ok()
        out = _alarm_run(
            3,
            lambda: rig_mcp.call_tool(
                "rig_job_wait",
                {"repo": str(self.repo), "id": "wait-job"},
            ),
        )
        text = out["content"][0]["text"]
        self.assertNotIn("isError", out)
        self.assertIn("wait-job", text)
        self.assertIn("ok", text.lower())

    def test_blocking_wait_until_ok(self):
        def later():
            time.sleep(0.3)
            self._finish_ok()

        writer = threading.Thread(target=later)
        self.addCleanup(writer.join, 3)
        writer.start()
        t0 = time.time()
        code, text = _alarm_run(
            3, lambda: jobs.wait_job(self.repo, "wait-job", timeout=None)
        )
        elapsed = time.time() - t0
        self.assertEqual(code, 0)
        self.assertIn("wait-job", text)
        self.assertGreaterEqual(elapsed, 0.2)
        self.assertLess(elapsed, 3.0)

    def test_jobs_py_wait_cli_no_timeout_finished(self):
        self._finish_ok()
        proc = subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "jobs.py"),
                "wait",
                "wait-job",
                "--repo",
                str(self.repo),
            ],
            text=True,
            capture_output=True,
            timeout=3,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("wait-job", proc.stdout)

    def test_on_tick_running_then_ok(self):
        ticks = []

        def later():
            time.sleep(0.3)
            self._finish_ok()

        writer = threading.Thread(target=later)
        self.addCleanup(writer.join, 3)
        writer.start()
        code, _text = _alarm_run(
            3, lambda: jobs.wait_job(self.repo, "wait-job", on_tick=ticks.append)
        )
        self.assertEqual(code, 0)
        self.assertGreaterEqual(len(ticks), 1)
        self.assertEqual(ticks[0]["effective"], "running")

    def test_on_tick_change_only(self):
        ticks = []
        code, _text = _alarm_run(
            3,
            lambda: jobs.wait_job(
                self.repo, "wait-job", timeout=0.45, on_tick=ticks.append
            ),
        )
        self.assertEqual(code, 124)
        self.assertLess(len(ticks), 10)
        self.assertGreaterEqual(len(ticks), 1)
        self.assertEqual(ticks[0]["effective"], "running")
        running = [t for t in ticks if t.get("effective") == "running"]
        self.assertEqual(len(running), 1)

    def test_mcp_stdio_progress_with_token(self):
        (self.d / "stdout.log").write_text(
            '{"type":"tool_call","toolName":"read_file","rawInput":{"path":"README.md"}}\n'
        )

        proc = _mcp_ndjson(
            _init_and_wait(self.repo, "wait-job", {"progressToken": "tok-1"}),
            self._finish_ok, progress=True,
        )
        self.assertIn("notifications/progress", proc.stdout, proc.stderr)
        lines = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
        progress = [m for m in lines if m.get("method") == "notifications/progress"]
        self.assertTrue(progress, proc.stdout)
        first = progress[0]
        self.assertNotIn("id", first)
        self.assertEqual(first.get("jsonrpc"), "2.0")
        self.assertEqual(first["params"]["progressToken"], "tok-1")
        self.assertEqual(first["params"]["progress"], 1)
        self.assertIn("running", first["params"]["message"])
        self.assertIn("wait-job", first["params"]["message"])
        progress_idx = next(
            i for i, m in enumerate(lines) if m.get("method") == "notifications/progress"
        )
        result_idx = next(i for i, m in enumerate(lines) if m.get("id") == 2)
        self.assertLess(progress_idx, result_idx)
        result = lines[result_idx]["result"]
        self.assertIn("wait-job", result["content"][0]["text"])
        self.assertNotIn("isError", result)

    def test_mcp_stdio_no_progress_without_meta(self):
        (self.d / "stdout.log").write_text(
            '{"type":"tool_call","toolName":"read_file","rawInput":{"path":"README.md"}}\n'
        )

        proc = _mcp_ndjson(_init_and_wait(self.repo, "wait-job"), self._finish_ok, progress=False)
        self.assertNotIn("notifications/progress", proc.stdout, proc.stderr)
        self.assertIn('"id": 2', proc.stdout)
        lines = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
        result = next(m for m in lines if m.get("id") == 2)
        text = result["result"]["content"][0]["text"]
        self.assertIn("wait-job", text)
        self.assertIn("doing", text.lower())

    def test_blocking_wait_stale_finalize_window_until_ok(self):
        # Child pid is dead while run-worker still finalizes meta/result:
        # wait must not report stale-fail during the grace window.
        grace = self.repo / ".rig" / "jobs" / "grace-job"
        grace.mkdir(parents=True)
        (grace / "brief.md").write_text("finalize\n")
        meta = {
            "job_id": "grace-job",
            "worker": "cursor",
            "role": "explore",
            "status": "running",
            "pid": 2 ** 22 - 1,
            "model": "composer-2.5",
        }
        job_metadata.write_json_atomic(grace / "meta.json", meta)

        def later():
            time.sleep(0.4)
            meta.update(status="ok", summary="done")
            job_metadata.write_json_atomic(grace / "meta.json", meta)
            job_metadata.write_json_atomic(grace / "result.json", {"status": "ok"})

        writer = threading.Thread(target=later)
        self.addCleanup(writer.join, 3)
        writer.start()
        code, text = _alarm_run(
            5, lambda: jobs.wait_job(self.repo, "grace-job", timeout=None)
        )
        self.assertEqual(code, 0)
        self.assertIn("grace-job", text)

    def test_stale_orphan_still_fails_after_grace(self):
        orphan = self.repo / ".rig" / "jobs" / "orphan-job"
        orphan.mkdir(parents=True)
        (orphan / "brief.md").write_text("gone\n")
        (orphan / "meta.json").write_text(
            json.dumps(
                {
                    "job_id": "orphan-job",
                    "worker": "cursor",
                    "role": "explore",
                    "status": "running",
                    "pid": 2 ** 22 - 1,
                    "model": "composer-2.5",
                }
            )
        )
        old = jobs.STALE_GRACE_S
        jobs.STALE_GRACE_S = 0.5
        try:
            t0 = time.time()
            code, text = _alarm_run(
                5, lambda: jobs.wait_job(self.repo, "orphan-job", timeout=None)
            )
            elapsed = time.time() - t0
        finally:
            jobs.STALE_GRACE_S = old
        self.assertEqual(code, 1)
        self.assertIn("stale", text)
        self.assertGreaterEqual(elapsed, 0.4)

    def test_timeout_0_stale_snapshot_is_terminal(self):
        (self.d / "meta.json").write_text(
            json.dumps(
                {
                    "job_id": "wait-job",
                    "worker": "claude",
                    "role": "implement",
                    "status": "running",
                    "pid": 2 ** 22 - 1,
                    "model": "claude-sonnet-5",
                }
            )
        )
        code, text = jobs.wait_job(self.repo, "wait-job", timeout=0)
        self.assertEqual(code, 1)
        self.assertIn("stale", text)

    def _reserved_wrapper(self, wrapper_pid):
        job = self.repo / ".rig" / "jobs" / "starting"
        job.mkdir()
        meta = {"job_id": "starting", "worker": "claude", "role": "implement", "kind": "wrapper",
                "executor_kind": "wrapper", "status": "reserved"}
        job_metadata.write_json_atomic(job / "meta.json", meta)
        if wrapper_pid is not None:
            (job / "wrapper.pid").write_text(f"{wrapper_pid}\n")
        return job, meta

    def test_wait_right_after_launch_waits_for_the_wrapper_to_start(self):
        job, meta = self._reserved_wrapper(os.getpid())

        def start_then_finish():
            time.sleep(0.6)
            job_metadata.write_json_atomic(job / "meta.json", {**meta, "status": "ok", "summary": "done"})

        worker = threading.Thread(target=start_then_finish)
        worker.start()
        started = time.monotonic()
        code, text = _alarm_run(10, lambda: jobs.wait_job(self.repo, "starting"))
        worker.join()
        self.assertEqual(code, 0, text)
        self.assertGreaterEqual(time.monotonic() - started, 0.5)

    def test_wait_snapshot_of_a_starting_wrapper_is_still_running(self):
        self._reserved_wrapper(os.getpid())
        code, text = jobs.wait_job(self.repo, "starting", timeout=0)
        self.assertEqual(code, 124, text)

    def test_reserved_job_without_a_live_wrapper_still_returns_at_once(self):
        gone = subprocess.Popen([sys.executable, "-c", "pass"])
        gone.wait()
        for pid in (None, gone.pid):
            with self.subTest(wrapper_pid=pid):
                job, _ = self._reserved_wrapper(pid)
                code, text = _alarm_run(5, lambda: jobs.wait_job(self.repo, "starting"))
                self.assertEqual(code, 1, text)
                self.assertIn("reserved", text)
                for item in job.iterdir():
                    item.unlink()
                job.rmdir()

    def test_wait_brief_only_never_started(self):
        orphan = self.repo / ".rig" / "jobs" / "orphan-brief"
        orphan.mkdir()
        (orphan / "brief.md").write_text("deploy preview\n")
        with self.assertRaises(SystemExit) as ctx:
            jobs.resolve_job(self.repo, "orphan-brief")
        self.assertIn("never started", str(ctx.exception))
        self.assertIn("run-worker.sh", str(ctx.exception))
        with self.assertRaises(SystemExit) as missing:
            jobs.resolve_job(self.repo, "no-such-id")
        self.assertIn("no such job", str(missing.exception))


class WaitPanel(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.repo = Path(self.td.name)
        initialize_project(self.repo)
        self.review = self.repo / ".rig" / "jobs" / "review-job"
        self.seed = self.repo / ".rig" / "jobs" / "seed-job"
        self.review.mkdir(parents=True)
        self.seed.mkdir(parents=True)
        (self.review / "brief.md").write_text("review the diff\n")
        (self.seed / "brief.md").write_text("seed listed files\n")
        self._write(self.review, "review-job", "running")
        self._write(self.seed, "seed-job", "running")

    def _write(self, d: Path, job_id: str, status: str) -> None:
        job_metadata.write_json_atomic(d / "meta.json",
                {
                    "job_id": job_id,
                    "worker": "cursor" if job_id.startswith("review") else "grok",
                    "role": "reviewer" if job_id.startswith("review") else "bulk",
                    "status": status,
                    "pid": os.getpid(),
                    "model": "x",
                    "effort": "high",
                    "summary": "done" if status == "ok" else "",
                }
        )
        if status in {"ok", "fail", "timeout"}:
            job_metadata.write_json_atomic(d / "result.json", {"status": status})

    def test_both_ok_is_0(self):
        self._write(self.review, "review-job", "ok")
        self._write(self.seed, "seed-job", "ok")
        code, text = _alarm_run(
            3,
            lambda: jobs.wait_job(
                self.repo, None, ids=["review-job", "seed-job"]
            ),
        )
        self.assertEqual(code, 0)
        self.assertIn("review-job", text)
        self.assertIn("seed-job", text)
        self.assertIn("WAIT 2 jobs", text)

    def test_ask_wakes_while_sibling_running(self):
        ask.write_ask(self.review, "Bash", {"command": "git status"}, "t-panel-ask")
        code, text = _alarm_run(
            3,
            lambda: jobs.wait_job(
                self.repo, None, ids=["review-job", "seed-job"]
            ),
        )
        self.assertEqual(code, 2)
        self.assertIn("ASK review-job", text)
        self.assertIn("also    RUNNING seed-job", text)

    def test_one_fail_one_ok_is_1(self):
        self._write(self.review, "review-job", "ok")
        self._write(self.seed, "seed-job", "fail")
        code, text = _alarm_run(
            3,
            lambda: jobs.wait_job(
                self.repo, "review-job,seed-job"
            ),
        )
        self.assertEqual(code, 1)
        self.assertIn("seed-job", text)
        self.assertIn("review-job", text)

    def test_mcp_ids_both_ok(self):
        self._write(self.review, "review-job", "ok")
        self._write(self.seed, "seed-job", "ok")
        out = _alarm_run(
            3,
            lambda: rig_mcp.call_tool(
                "rig_job_wait",
                {
                    "repo": str(self.repo),
                    "ids": ["review-job", "seed-job"],
                },
            ),
        )
        text = out["content"][0]["text"]
        self.assertNotIn("isError", out)
        self.assertIn("review-job", text)
        self.assertIn("seed-job", text)

    def test_bin_wait_two_ids(self):
        (self.repo / ".git").mkdir(exist_ok=True)
        (self.repo / ".rig" / "harness.toml").write_text(
            'parent = "codex"\n\n[workers]\n'
            "codex = true\ngrok = true\nclaude = false\ncursor = true\n"
            "opencode = false\nomp = false\npi = false\nagy = false\n"
        )
        self._write(self.review, "review-job", "ok")
        self._write(self.seed, "seed-job", "ok")
        proc = _run_rig(self.repo, "job", "wait", "review-job", "seed-job")
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("review-job", proc.stdout)
        self.assertIn("seed-job", proc.stdout)

    def test_jobs_py_wait_two_ids(self):
        self._write(self.review, "review-job", "ok")
        self._write(self.seed, "seed-job", "ok")
        proc = subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "jobs.py"),
                "wait",
                "review-job",
                "seed-job",
                "--repo",
                str(self.repo),
            ],
            text=True,
            capture_output=True,
            timeout=3,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("review-job", proc.stdout)
        self.assertIn("seed-job", proc.stdout)

    def test_blocking_until_both_ok(self):
        def later():
            time.sleep(0.3)
            self._write(self.review, "review-job", "ok")
            self._write(self.seed, "seed-job", "ok")

        writer = threading.Thread(target=later)
        self.addCleanup(writer.join, 3)
        writer.start()
        t0 = time.time()
        code, text = _alarm_run(
            3,
            lambda: jobs.wait_job(
                self.repo, None, timeout=None, ids=["review-job", "seed-job"]
            ),
        )
        elapsed = time.time() - t0
        self.assertEqual(code, 0)
        self.assertIn("review-job", text)
        self.assertIn("seed-job", text)
        self.assertGreaterEqual(elapsed, 0.2)
        self.assertLess(elapsed, 3.0)


class InitAgentsWait(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.repo = Path(self.td.name)
        (self.repo / ".git").mkdir()

    def tearDown(self):
        self.td.cleanup()

    def test_init_agents_one_wait_not_loop(self):
        proc = _run_rig(self.repo, "init")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        text = read_guidance(self.repo / "AGENTS.md")
        start = text.split("<!-- rig:start -->", 1)[1].split("<!-- rig:end -->", 1)[0]
        self.assertIn("rig job wait", text)
        self.assertIn("rig job allow", text)
        self.assertIn("Never kill", text)
        self.assertIn("rig_job_wait", text)
        self.assertIn("rig_session", start)
        self.assertIn("parent_writes", start)
        self.assertIn("rig_pick", start)
        self.assertIn("rig_status", start)
        self.assertIn("rig_job_start", start)
        self.assertIn("MCP", start)
        self.assertNotIn("Loop `rig job wait`", text)
        syntax = subprocess.run(["/bin/bash", "-n", str(ROOT / "bin/rig")],
                                capture_output=True, text=True)
        self.assertEqual(syntax.returncode, 0, syntax.stderr)
        self.assertIn("the parent's reply includes", start)
        self.assertIn("After implement+verify ok", start)
        self.assertIn("disjoint", start)
        self.assertIn("ids", start)
        skill = read_guidance(self.repo / ".agents" / "skills" / "delegate-harness" / "SKILL.md")
        self.assertIn("Stage-gated parallel", skill)
        self.assertIn("MCP first", skill)
        self.assertIn("rig job wait <id1> <id2>", skill)


class WaitDoesNotRelease(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.repo = Path(self.td.name).resolve()
        (self.repo / ".git").mkdir()
        (self.repo / ".rig").mkdir()
        (self.repo / "held.py").write_text("x\n")
        (self.repo / ".rig" / "harness.toml").write_text(
            'parent = "codex"\n[workers]\ngrok = true\ncodex = true\n'
        )
        os.environ.pop("RIG_JOB_ID", None)
        os.environ.pop("RIG_JOB_DIR", None)

    def tearDown(self):
        self.td.cleanup()

    def test_wait_on_stopped_job_does_not_release_held_resources(self):
        import admission

        details = jobs.start_job(
            self.repo, worker="codex", role="implement", live="codex",
            executor_kind="parent", files=["held.py"],
            resources=[{"name": "vm.build", "access": "write"}],
            owner_session="wait-held", return_details=True,
        )
        jobs.finish_job(
            self.repo, details["job_id"], status="ok", summary="done",
            completion={"kind": "parent_task", "completed": True},
            owner_session="wait-held",
            **admission.credentials(details),
        )
        code, text = jobs.wait_job(self.repo, details["job_id"], timeout=0)
        self.assertEqual(code, 0, text)
        reservation = admission.get_reservation(self.repo, details["reservation_id"])
        self.assertTrue(reservation["stopped"])
        self.assertFalse(reservation["slot_held"])
        self.assertNotEqual(reservation["stage"], "released")
        self.assertEqual(reservation["resources"], [{"name": "vm.build", "access": "write"}])
        with self.assertRaisesRegex(admission.AdmissionError, "resource overlap"):
            admission.reserve(
                self.repo, job_id="next-held", worker="parent", files=["other.py"],
                resources=[{"name": "vm.build", "access": "write"}],
                owner_session="wait-held",
            )


if __name__ == "__main__":
    unittest.main()
