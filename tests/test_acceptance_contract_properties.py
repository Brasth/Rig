"""Generated-input properties of the acceptance contract normalizer."""
import copy
import json
import os
import tempfile
import unittest
from pathlib import Path

import property_support as support
import acceptance_contract as contracts
import change_evidence as evidence

EXPECTED = (contracts.ContractError, evidence.EvidenceError)
GOLDEN = {
    "check-only": (
        {"schema_version": 1, "contract_id": "golden-check", "revision": 1, "criteria": [
            {"id": "tests", "description": "The tests pass", "scope": ["app.py"],
             "evidence_type": "check", "verifier_role": "parent",
             "check": {"id": "tests", "argv": ["python3", "-m", "unittest"], "cwd": "."}}]},
        "089447f2fe536c881ee97b7088b0a5ec09a7923b31a329d4d664d22f25bddbf3"),
    "review-only": (
        {"schema_version": 1, "contract_id": "golden-review", "revision": 7, "criteria": [
            {"id": "reviewed", "description": "The parent reviewed the change",
             "scope": ["lib/util.py", "app.py"], "evidence_type": "review_assertion",
             "verifier_role": "parent", "artifact_kind": "review-note"}]},
        "a2825f303f9b74b17f89a36bf202f0d72edd45649cf280e3bc4e237664a0dee1"),
    "mixed-shared-check": (
        {"schema_version": 1, "contract_id": "golden-mixed", "revision": 42, "criteria": [
            {"id": "z-unit", "description": "Unit tests pass", "scope": ["tests/test_app.py"],
             "evidence_type": "check", "verifier_role": "parent",
             "check": {"id": "suite", "argv": ["python3", "tests/run.py", "--all"], "cwd": "tests"}},
            {"id": "a-core", "description": "Core tests pass", "scope": ["lib/deep/core.py"],
             "evidence_type": "check", "verifier_role": "parent",
             "check": {"id": "suite", "argv": ["python3", "tests/run.py", "--all"], "cwd": "tests"}},
            {"id": "m-notes", "description": "Notes were inspected", "scope": ["notes [draft].txt"],
             "evidence_type": "review_assertion", "verifier_role": "parent", "artifact_kind": "note"}]},
        "2d09fc643d3ca2185ad7e425c801e54d3db5ae8a1f79a82c0b330906296567c3"),
}


class ContractProperties(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        base = Path(cls.temporary.name).resolve()
        cls.repo = support.make_repo(base / "repo")
        (base / "outside.txt").write_text("outside\n")
        os.symlink(base, cls.repo / "escape")
        cls.before = support.tree(cls.repo)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def normalize(self, value):
        return contracts.normalize(self.repo, value, list(support.FILES))

    def test_normalization_is_idempotent(self):
        for label, rng in support.cases():
            with self.subTest(label):
                first = self.normalize(support.contract(rng))
                self.assertEqual(self.normalize(copy.deepcopy(first)), first, label)

    def test_fingerprint_ignores_key_criteria_and_scope_order(self):
        for label, rng in support.cases():
            with self.subTest(label):
                value = support.contract(rng)
                expected = contracts.fingerprint(self.normalize(value))
                again = contracts.fingerprint(self.normalize(support.shuffled(rng, value)))
                self.assertEqual(again, expected, label)

    def test_every_semantic_change_changes_the_fingerprint(self):
        for label, rng in support.cases():
            value = support.contract(rng)
            name, changed = support.semantic_mutation(rng, value)
            with self.subTest(label, mutation=name):
                self.assertNotEqual(contracts.fingerprint(self.normalize(changed)),
                                    contracts.fingerprint(self.normalize(value)), f"{label} {name}")

    def test_invalid_contracts_are_refused_with_a_contract_error(self):
        seen = set()
        for label, rng in support.cases(max(support.CASES, 4 * len(support.INVALID))):
            name, broken = support.invalid_mutation(rng, support.contract(rng))
            seen.add(name)
            with self.subTest(label, mutation=name):
                try:
                    result = self.normalize(broken)
                except EXPECTED:
                    continue
                except Exception as error:  # the property: no other exception type escapes
                    self.fail(f"{label} {name}: unexpected {type(error).__name__}: {error}")
                self.fail(f"{label} {name}: accepted as {json.dumps(result)[:200]}")
        self.assertEqual(support.tree(self.repo), self.before, "normalization wrote to the repository")
        if support.CASES >= 200:
            self.assertEqual(seen, {name for name, _ in support.INVALID}, "some invalid mutations never ran")

    def test_normalized_scopes_stay_inside_the_repository(self):
        for label, rng in support.cases():
            with self.subTest(label):
                for row in self.normalize(support.contract(rng))["criteria"]:
                    self.assertEqual(row["scope"], sorted(set(row["scope"])), label)
                    for name in row["scope"]:
                        path = Path(name)
                        self.assertFalse(path.is_absolute(), label)
                        self.assertNotIn("..", path.parts, label)
                        self.assertNotIn(path.parts[0].casefold(), {".rig", ".git"}, label)
                        self.assertTrue((self.repo / path).resolve().is_relative_to(self.repo), label)

    def test_requirements_projection_is_deterministic(self):
        for label, rng in support.cases():
            with self.subTest(label):
                value = support.contract(rng)
                normalized = self.normalize(value)
                projected = contracts.requirements(normalized)
                self.assertEqual(contracts.requirements(self.normalize(support.shuffled(rng, value))), projected, label)
                ids = [row["id"] for row in projected["requirements"]]
                self.assertEqual(ids, sorted(set(ids)), label)
                self.assertEqual(set(ids), {row["check"]["id"] for row in normalized["criteria"]
                                            if row["evidence_type"] == "check"}, label)
                for row in projected["requirements"]:
                    self.assertEqual(set(row), {"id", "argv", "cwd"}, label)

    def test_golden_fingerprints_do_not_drift(self):
        # Later contract fields must be optional and omitted when absent, so
        # these contracts keep these exact fingerprints.
        for name, (value, expected) in GOLDEN.items():
            with self.subTest(name):
                self.assertEqual(contracts.fingerprint(self.normalize(value)), expected)


if __name__ == "__main__":
    unittest.main()
