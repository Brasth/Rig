#!/usr/bin/env python3
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import worker_brief  # noqa: E402


class WorkerBrief(unittest.TestCase):
    def test_with_preamble_adds_hard_constraints_after_preamble(self):
        body = "## Goal\nDo the thing."
        text = worker_brief.with_preamble(body, constraints=["No network", "Keep interfaces"])
        self.assertTrue(text.startswith(worker_brief.PREAMBLE))
        pos = text.index(worker_brief.HARD_CONSTRAINTS_HEADER)
        self.assertLess(pos, text.index("## Goal"))
        self.assertIn("- No network", text)
        self.assertIn("- Keep interfaces", text)

    def test_with_preamble_constraints_are_idempotent(self):
        first = worker_brief.with_preamble("task", constraints=["Alpha"])
        second = worker_brief.with_preamble(first, constraints=["Alpha", "Beta"])
        self.assertEqual(first.count(worker_brief.HARD_CONSTRAINTS_HEADER), 1)
        self.assertEqual(second.count(worker_brief.HARD_CONSTRAINTS_HEADER), 1)
        self.assertNotIn("Beta", second)

    def test_with_preamble_omits_constraints_when_empty(self):
        legacy = worker_brief.with_preamble("legacy text")
        self.assertEqual(legacy, worker_brief.PREAMBLE + "\n\nlegacy text")
        self.assertNotIn(worker_brief.HARD_CONSTRAINTS_HEADER, legacy)


if __name__ == "__main__":
    unittest.main()