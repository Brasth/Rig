"""Probed findings: "verified" can mean a command was executed, and preparation stays inert."""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import preparation_binding
import preparation_inputs
import rig_mcp
import task_preparation as prep
import task_probe

HAS_BUG = [sys.executable, "-c", "import sys; sys.exit(0 if 'truncate' in open('app.py').read() else 1)"]


class ProbedFindings(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name).resolve()
        self.enterContext(patch.dict(os.environ, {"RIG_JOB_ID": "", "RIG_JOB_DIR": ""}))
        (self.repo / ".rig").mkdir()
        (self.repo / ".rig/harness.toml").write_text("[project]\nenabled=true\n")
        (self.repo / "app.py").write_text("def save():\n    truncate()\n")
        (self.repo / "notes.md").write_text("Saving loses data on error.\n")

    def selection(self, **finding):
        row = {"statement": "save() truncates on error", "status": "verified",
               "evidence": [{"path": "app.py", "line": 2}], "id": "truncates",
               "probe": {"argv": HAS_BUG}, **finding}
        return {"task": "Make save atomic", "files": ["app.py"],
                "checks": [{"id": "tests", "argv": ["python3", "-m", "unittest"]}],
                "findings": [row], "decisions": [{"choice": "Write then rename", "reason": "Atomic",
                                                  "based_on": ["truncates"]}],
                "changes": [{"path": "app.py", "change": "Atomic write"}],
                "reading_order": [{"path": "app.py", "reason": "Entrypoint"}], "unknowns": []}

    def gaps(self, result):
        return [row["code"] for row in result["readiness_gaps"]]

    def test_probe_then_prepare_marks_the_finding_probed(self):
        unprobed = prep.prepare(self.repo, self.selection())
        self.assertIn("finding-unprobed", self.gaps(unprobed))
        self.assertIn("[verified, probe not run] save() truncates on error", unprobed["brief"])
        self.assertFalse(unprobed["preparation"]["readiness"]["execution_ready"])
        probed = task_probe.run(self.repo, self.selection())
        self.assertEqual((probed["all_passed"], probed["probes_run"]), (True, 1))
        receipt = probed["selection"]["findings"][0]["probe_receipt"]
        self.assertEqual(probed["probes"][0]["receipt_id"], receipt)
        self.assertTrue((self.repo / ".rig/probes" / (receipt + ".json")).is_file())
        result = prep.prepare(self.repo, probed["selection"])
        self.assertEqual(self.gaps(result), [])
        self.assertIn("[verified, probed] save() truncates on error", result["brief"])
        self.assertTrue(result["preparation"]["readiness"]["execution_ready"])
        self.assertNotEqual(result["preparation"]["fingerprint"], unprobed["preparation"]["fingerprint"])

    def test_prepare_never_executes_a_probe(self):
        with patch("subprocess.Popen", side_effect=AssertionError("no execution")), \
                patch("subprocess.run", side_effect=AssertionError("no execution")):
            prep.prepare(self.repo, self.selection())
        probed = task_probe.run(self.repo, self.selection())["selection"]
        with patch("subprocess.Popen", side_effect=AssertionError("no execution")), \
                patch("subprocess.run", side_effect=AssertionError("no execution")):
            self.assertIn("[verified, probed]", prep.prepare(self.repo, probed)["brief"])

    def test_receipt_goes_stale_when_evidence_changes(self):
        probed = task_probe.run(self.repo, self.selection())["selection"]
        result = prep.prepare(self.repo, probed)
        (self.repo / "app.py").write_text("def save():\n    truncate()  # edited\n")
        with self.assertRaisesRegex(ValueError, "probe receipt is stale .*evidence file changed"):
            prep.prepare(self.repo, probed)
        # A preparation made while the receipt was fresh cannot be launched once it is not.
        with self.assertRaisesRegex(ValueError, "stale"):
            preparation_binding.inspect(self.repo, result["preparation"])

    def test_receipts_bind_the_exact_probe(self):
        probed = task_probe.run(self.repo, self.selection())["selection"]
        receipt = probed["findings"][0]["probe_receipt"]
        changed = copy.deepcopy(probed)
        changed["findings"][0]["probe"]["argv"] = [sys.executable, "-c", "pass"]
        with self.assertRaisesRegex(ValueError, "probe differs from the one that was run"):
            prep.prepare(self.repo, changed)
        path = self.repo / ".rig/probes" / (receipt + ".json")
        original = path.read_text()
        path.write_text(json.dumps({**json.loads(original), "exit_code": 0, "created_at": "edited"}))
        with self.assertRaisesRegex(ValueError, "receipt was changed"):
            prep.prepare(self.repo, probed)
        path.unlink()
        with self.assertRaisesRegex(ValueError, "probe receipt is missing"):
            prep.prepare(self.repo, probed)
        invented = copy.deepcopy(probed)
        invented["findings"][0]["probe_receipt"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "probe receipt is missing"):
            prep.prepare(self.repo, invented)

    def test_failed_probe_gives_no_receipt_and_changes_nothing_else(self):
        cases = {
            "wrong exit": ({"argv": HAS_BUG, "expect_exit": 1}, "exited 0, expected 1"),
            "cannot start": ({"argv": [str(self.repo / "no-such-program")]}, "could not start"),
            "edits evidence": ({"argv": [sys.executable, "-c", "open('app.py','a').write('#')"]},
                               "changed an evidence file"),
            "bad cwd": ({"argv": HAS_BUG, "cwd": "missing"}, "cwd must be a directory"),
        }
        for name, (probe, reason) in cases.items():
            with self.subTest(name):
                (self.repo / "app.py").write_text("def save():\n    truncate()\n")
                selection = self.selection(probe=probe)
                result = task_probe.run(self.repo, selection)
                self.assertFalse(result["all_passed"])
                self.assertIn(reason, result["probes"][0]["reason"])
                self.assertEqual(result["selection"], selection)
        with patch.object(task_probe, "TIMEOUT_SECONDS", 0.3):
            slow = task_probe.run(self.repo, self.selection(probe={"argv": [sys.executable, "-c", "import time; time.sleep(30)"]}))
        self.assertIn("timed out", slow["probes"][0]["reason"])

    def test_expected_nonzero_exit_and_stale_receipt_are_replaced(self):
        selection = self.selection(probe={"argv": [sys.executable, "-c", "raise SystemExit(3)"], "expect_exit": 3})
        first = task_probe.run(self.repo, selection)["selection"]
        self.assertIn("[verified, probed]", prep.prepare(self.repo, first)["brief"])
        (self.repo / "app.py").write_text("def save():\n    truncate()\n# later\n")
        second = task_probe.run(self.repo, first)["selection"]
        self.assertNotEqual(second["findings"][0]["probe_receipt"], first["findings"][0]["probe_receipt"])
        prep.prepare(self.repo, second)

    def test_decision_resting_on_a_hypothesis_is_a_gap(self):
        hypothesis = self.selection(status="hypothesis")
        del hypothesis["findings"][0]["probe"]
        result = prep.prepare(self.repo, hypothesis)
        self.assertEqual(self.gaps(result), ["hypothesis-unverified"])
        self.assertIn("rests on unverified finding truncates", result["readiness_gaps"][0]["message"])
        independent = copy.deepcopy(hypothesis)
        del independent["decisions"][0]["based_on"]
        self.assertEqual(self.gaps(prep.prepare(self.repo, independent)), [])

    def test_field_validation(self):
        def normalize(selection):
            return preparation_inputs.normalize(self.repo, selection)
        normalized = normalize(self.selection())["findings"][0]
        self.assertEqual(normalized["probe"], {"argv": HAS_BUG, "cwd": ".", "expect_exit": 0})
        invalid = {
            "receipt without probe": lambda s: (s["findings"][0].pop("probe"), s["findings"][0].update(probe_receipt="a" * 64)),
            "receipt on hypothesis": lambda s: s["findings"][0].update(status="hypothesis", probe_receipt="a" * 64),
            "receipt shape": lambda s: s["findings"][0].update(probe_receipt="abc"),
            "argv empty": lambda s: s["findings"][0].update(probe={"argv": []}),
            "argv text": lambda s: s["findings"][0].update(probe={"argv": "python3"}),
            "exit range": lambda s: s["findings"][0].update(probe={"argv": HAS_BUG, "expect_exit": 256}),
            "exit bool": lambda s: s["findings"][0].update(probe={"argv": HAS_BUG, "expect_exit": True}),
            "cwd traversal": lambda s: s["findings"][0].update(probe={"argv": HAS_BUG, "cwd": "../x"}),
            "probe extra": lambda s: s["findings"][0].update(probe={"argv": HAS_BUG, "shell": True}),
            "id shape": lambda s: s["findings"][0].update(id="bad id"),
            "duplicate id": lambda s: s["findings"].append(copy.deepcopy(s["findings"][0])),
            "unknown based_on": lambda s: s["decisions"][0].update(based_on=["other"]),
            "repeated based_on": lambda s: s["decisions"][0].update(based_on=["truncates", "truncates"]),
        }
        for name, change in invalid.items():
            selection = self.selection()
            change(selection)
            with self.subTest(name), self.assertRaises(ValueError):
                normalize(selection)

    def test_drafts_without_the_new_fields_are_unchanged(self):
        plain = self.selection()
        for key in ("id", "probe"):
            del plain["findings"][0][key]
        del plain["decisions"][0]["based_on"]
        draft = preparation_inputs.normalize(self.repo, plain)
        self.assertEqual(set(draft["findings"][0]), {"statement", "status", "evidence"})
        self.assertEqual(set(draft["decisions"][0]), {"choice", "reason"})
        result = prep.prepare(self.repo, plain)
        self.assertIn("- [verified] save() truncates on error", result["brief"])
        self.assertEqual(task_probe.run(self.repo, plain), {"selection": plain, "probes": [], "all_passed": True, "probes_run": 0})
        self.assertFalse((self.repo / ".rig/probes").exists())

    def test_tool_is_parent_only_and_needs_an_enabled_project(self):
        self.assertIn("rig_task_probe", rig_mcp.PARENT_TOOL_NAMES)
        self.assertNotIn("rig_task_probe", rig_mcp.CHILD_TOOL_NAMES)
        called = rig_mcp.call_tool("rig_task_probe", {"repo": str(self.repo), "selection": self.selection()})
        self.assertFalse(called.get("isError"), called)
        self.assertTrue(called["structuredContent"]["all_passed"])
        extra = rig_mcp.call_tool("rig_task_probe", {"repo": str(self.repo), "selection": self.selection(), "run": True})
        self.assertTrue(extra.get("isError"))
        with patch.dict(os.environ, {"RIG_JOB_ID": "child"}):
            with self.assertRaisesRegex(ValueError, "parent-only"):
                task_probe.run(self.repo, self.selection())
        (self.repo / ".rig/harness.toml").write_text("[project]\nenabled=false\n")
        with self.assertRaisesRegex(ValueError, "enabled"):
            task_probe.run(self.repo, self.selection())

    def test_cli_reports_and_returns_the_updated_draft(self):
        import contextlib
        import io
        path = self.repo / "task.json"
        path.write_text(json.dumps(self.selection()))
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = prep.main(["probe", "--file", str(path), "--repo", str(self.repo), "--json"])
        self.assertEqual(code, 0)
        self.assertRegex(json.loads(output.getvalue())["selection"]["findings"][0]["probe_receipt"], "^[a-f0-9]{64}$")
        path.write_text(json.dumps(self.selection(probe={"argv": HAS_BUG, "expect_exit": 9})))
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(prep.main(["probe", "--file", str(path), "--repo", str(self.repo)]), 1)
        self.assertIn("FAILED  save() truncates on error  (exited 0, expected 9)", output.getvalue())


if __name__ == "__main__":
    unittest.main()
