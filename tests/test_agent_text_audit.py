"""Executable checks for agent-facing text: single sources, budgets, and enforcement."""
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import agent_text_inventory  # noqa: E402
import worker_brief  # noqa: E402
from mcp_tools import schemas  # noqa: E402


class AgentTextAudit(unittest.TestCase):
    def test_worker_preamble_has_one_canonical_python_source(self):
        detect = (ROOT / "scripts/detect-binaries.sh").read_text()
        self.assertIn("worker_brief.py", detect)
        self.assertNotRegex(
            detect,
            r"WORKER_PREAMBLE='You are a worker, not the orchestrator\. Do not spawn",
        )
        match = re.search(
            r'if _canonical_preamble="\$\(python3 "\$_DETECT_BINARIES_DIR/worker_brief\.py" preamble',
            detect,
        )
        self.assertIsNotNone(match)
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts/worker_brief.py"), "preamble"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(proc.stdout, worker_brief.PREAMBLE)

    def test_launching_reference_includes_canonical_marker(self):
        launching = (ROOT / "skills/delegate-harness/references/launching.md").read_text()
        self.assertIn(worker_brief.MARKER.lower(), launching.lower())

    def test_child_tool_prose_matches_schema(self):
        bundle = (
            (ROOT / "skills/delegate-harness/SKILL.md").read_text()
            + (ROOT / "skills/delegate-harness/references/orchestration.md").read_text()
        ).lower()
        for name in schemas.CHILD_TOOL_NAMES:
            if name == "permission_prompt":
                continue
            self.assertIn(name, bundle)

    def test_default_mcp_profile_is_core_in_code(self):
        self.assertEqual(schemas.DEFAULT_TOOL_PROFILE, "core")
        self.assertEqual(len(schemas.CHILD_TOOL_ORDER), 8)

    def test_slash_command_skills_stay_within_byte_budget(self):
        jobs = (ROOT / "skills/rig-jobs/SKILL.md").read_bytes()
        queue = (ROOT / "skills/rig-queue/SKILL.md").read_bytes()
        self.assertLess(len(jobs), 4500, "rig-jobs should defer protocol bulk to delegate-harness")
        self.assertLess(len(queue), 4500, "rig-queue should defer drain rules to delegate-harness")

    def test_inventory_script_lists_core_surfaces(self):
        rows = {r.path: r for r in agent_text_inventory.inventory(ROOT)}
        for path in (
            "AGENTS.md",
            "docs/agent-protocol.md",
            "skills/delegate-harness/SKILL.md",
            "skills/rig-jobs/SKILL.md",
            "scripts/worker_brief.py",
        ):
            self.assertIn(path, rows)
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts/agent_text_inventory.py"), "--json"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("skills/rig-queue/SKILL.md", proc.stdout)

    def test_ablation_harness_documents_prune_rule(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts/agent_text_ablation.py"), "show-rule"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("median_delta_to_keep_larger", proc.stdout)
        self.assertIn("accept-test-guard", proc.stdout)


if __name__ == "__main__":
    unittest.main()