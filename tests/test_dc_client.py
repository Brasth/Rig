#!/usr/bin/env python3
"""Unit tests for scripts/dc_client.py (offline; no real Docker)."""
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import dc_client  # noqa: E402
from container_test_support import install_fake_dc  # noqa: E402


class DcClient(unittest.TestCase):
    def setUp(self):
        dc_client._version_cache.clear()
        dc_client._validated_cli.clear()

    def test_assert_dc_cli_refuses_a_non_dc_executable(self):
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "dc"
            bad.write_text("#!/bin/sh\necho 'not a version string'\n")
            bad.chmod(bad.stat().st_mode | stat.S_IXUSR)
            with patch.dict(os.environ, {"RIG_DC_BIN": str(bad), "PATH": ""}):
                with self.assertRaisesRegex(dc_client.DcError, "not dc-cli"):
                    dc_client.assert_dc_cli()

    def test_assert_dc_cli_accepts_fake_dc_cli(self):
        with tempfile.TemporaryDirectory() as td:
            fake = install_fake_dc(Path(td))
            with patch.dict(os.environ, {"RIG_DC_BIN": str(fake), "PATH": ""}):
                self.assertEqual(dc_client.assert_dc_cli(), str(fake))

    def test_command_detail_adds_docker_hint(self):
        done = subprocess.CompletedProcess(
            args=["dc", "up"], returncode=1, stdout="", stderr="Cannot connect to the Docker daemon at unix:///var/run/docker.sock"
        )
        detail = dc_client.command_detail(done, ["up", "."])
        self.assertIn("docker.sock", detail.lower())
        self.assertIn("rig env recover", detail)

    def test_command_detail_adds_env_up_hint(self):
        done = subprocess.CompletedProcess(args=["dc", "exec"], returncode=2, stdout="", stderr="container is not running")
        self.assertIn("rig env up", dc_client.command_detail(done, ["exec", "--no-start", "workspace", "--", "true"]))


class SandboxProviderCli(unittest.TestCase):
    def test_wrap_accepts_argv_after_double_dash(self):
        script = ROOT / "scripts" / "sandbox_provider.py"
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "repo"
            (repo / ".rig").mkdir(parents=True)
            (repo / ".rig" / "harness.toml").write_text(
                'parent = "grok"\n\n[project]\nenabled = true\n\n[workers]\nclaude = true\n'
                '[sandbox]\nprovider = "host"\n')
            proc = subprocess.run(
                [sys.executable, str(script), "wrap", "--repo", str(repo), "--worker", "claude",
                 "--job-dir", str(repo / "job"), "--job-id", "j1", "--", "echo", "hi"],
                capture_output=True, text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn(b"echo\0hi\0", proc.stdout.encode())


if __name__ == "__main__":
    unittest.main()