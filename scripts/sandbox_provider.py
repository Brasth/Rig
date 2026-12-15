#!/usr/bin/env python3
"""SandboxProvider: where a worker process runs.

Only the ``host`` provider exists today and it changes nothing. The interface is
the single seam a container backend plugs into later; callers never branch on
the provider name. An unsupported or malformed provider is an explicit error,
never a silent fall back to the host.
"""
from __future__ import annotations

import argparse
import os
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import harness  # noqa: E402


class SandboxError(ValueError):
    """The configured provider cannot be used."""


class SandboxProvider:
    name = ""

    def status(self, repo: Path) -> dict:
        raise NotImplementedError

    def wrap_worker_cmd(self, cmd: list[str], env: dict, *, worker: str = "",
                        job_dir=None) -> tuple[list[str], dict]:
        """Return the argv and environment the worker is actually started with."""
        raise NotImplementedError

    def run_check(self, argv: list[str], cwd: Path, env: dict | None = None) -> subprocess.CompletedProcess:
        raise NotImplementedError

    def evidence(self) -> dict:
        """Non-secret facts recorded with acceptance evidence."""
        raise NotImplementedError

    def check_url(self, url: str) -> None:
        """Refuse a URL the parent's browser lane must not open for this provider. Host allows all."""
        return None


class HostProvider(SandboxProvider):
    name = "host"

    def status(self, repo: Path) -> dict:
        return {"provider": "host", "boundary": "none", "ready": True}

    def wrap_worker_cmd(self, cmd, env, *, worker="", job_dir=None):
        return list(cmd), dict(env)

    def run_check(self, argv, cwd, env=None):
        return subprocess.run(argv, cwd=str(cwd), env=env, capture_output=True, text=True)

    def evidence(self):
        return {"provider": "host"}


def provider_for(repo, job_dir=None, workdir=None) -> SandboxProvider:
    config = harness.parse_harness(harness.harness_path(Path(repo)))["sandbox"]
    if config["error"]:
        raise SandboxError(config["error"])
    if config["provider"] == "host":
        return HostProvider()
    if config["provider"] == "devcontainer":
        import dc_client
        if not dc_client.dc_binary():
            raise SandboxError("[sandbox] provider = \"devcontainer\" needs dc-cli, which is not installed (no `dc` on PATH); "
                               "install it or set provider = \"host\"")
        from sandbox_container import DevcontainerProvider
        workspace = None
        if workdir:  # launch time: the worktree is planned (and may not exist yet); the container follows the setting
            import worktrees
            if worktrees.settings(repo)["container"] == "per-job":
                workspace = workdir
        elif job_dir:
            import worktrees
            try:
                record = worktrees.job_record(job_dir)
            except worktrees.WorktreeError as error:
                raise SandboxError(str(error)) from error
            if record and record.get("container") == "per-job" and not (record.get("merged") or record.get("removed")):
                workspace = record["path"]
        return DevcontainerProvider(repo, config["credentials"], workspace)
    raise SandboxError(f"[sandbox] provider {config['provider']!r} is not available in this Rig runtime")


def check_local_url(repo, url: str) -> None:
    """Raise SandboxError when ``url`` must not be opened (container mode: unforwarded localhost ports)."""
    provider_for(repo).check_url(url)


def split_worker_argv(argv: list[str]) -> tuple[list[str], list[str]]:
    """Everything after the first ``--`` is the worker command; the rest is for argparse."""
    if "--" not in argv:
        return argv, []
    pos = argv.index("--")
    return argv[:pos], argv[pos + 1:]


def main(argv=None) -> int:
    raw = list(argv if argv is not None else sys.argv[1:])
    cli_argv, worker_argv = split_worker_argv(raw)
    parser = argparse.ArgumentParser(description="Rig sandbox provider helper for run-worker.sh and doctor")
    parser.add_argument("command", choices=["check", "status", "name", "prepare", "wrap"])
    parser.add_argument("--repo", default=".")
    parser.add_argument("--worker", default="")
    parser.add_argument("--job-dir", default="")
    parser.add_argument("--job-id", default="")
    parser.add_argument("--role", default="worker")
    args = parser.parse_args(cli_argv)
    try:
        if args.command == "name":
            config = harness.parse_harness(harness.harness_path(Path(args.repo)))["sandbox"]
            if config["error"]:
                raise SandboxError(config["error"])
            print(config["provider"])
            return 0
        workdir = os.environ.get("RIG_WORKDIR") if os.environ.get("RIG_ISOLATION") == "worktree" else None
        job_dir = args.job_dir or None
        provider = provider_for(args.repo, job_dir, workdir)
        if args.command == "check":
            if provider.name == "devcontainer":
                import dc_client
                try:
                    dc_client.assert_dc_cli()
                except dc_client.DcError as error:
                    raise SandboxError(str(error)) from error
            if args.worker and hasattr(provider, "check_worker"):
                provider.check_worker(args.worker)
            return 0
        if args.command == "status":
            print(json.dumps(provider.status(Path(args.repo)), sort_keys=True))
        elif args.command == "prepare":
            if not hasattr(provider, "prepare"):
                return 0  # the host provider has nothing to prepare
            provider.prepare(args.worker, args.job_dir, args.job_id)
        elif args.command == "wrap":
            argv = worker_argv
            if not argv:
                raise SandboxError("wrap needs the worker command (argv after --)")
            env = {"RIG_JOB_ID": args.job_id, "RIG_JOB_DIR": args.job_dir,
                   "RIG_REPO": str(Path(args.repo).resolve()), "RIG_ROLE": args.role}
            if os.environ.get("RIG_WORKDIR"):  # a worktree job edits its own checkout
                env["RIG_WORKDIR"] = os.environ["RIG_WORKDIR"]
            wrapped, _ = provider.wrap_worker_cmd(argv, env, worker=args.worker, job_dir=job_dir)
            sys.stdout.buffer.write(b"".join(item.encode() + b"\0" for item in wrapped))
    except SandboxError as error:
        print(f"sandbox: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
