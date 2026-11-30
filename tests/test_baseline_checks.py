"""Red-then-green: an expected-red check must fail on the admitted content before work starts."""
import json
import sys
from unittest.mock import patch

import test_acceptance_contract as base
from test_native_admission import NativeHarness
import acceptance_contract as contracts
import admission
import baseline_checks
import change_evidence as evidence
import preparation_binding
import preparation_inputs
import verification

# Passes only once the work has been done.
FIXED = [sys.executable, "-c", "import sys; sys.exit(0 if open('subject.txt').read() == 'after\\n' else 3)"]


class RedThenGreen(NativeHarness):
    # Borrow the contract helpers without inheriting (and re-running) that suite's tests.
    contract, begin, snapshot, check, refs, assertion, accept = (
        getattr(base.AcceptanceContracts, name)
        for name in ("contract", "begin", "snapshot", "check", "refs", "assertion", "accept"))

    def red_contract(self, argv=None, **criterion):
        row = {"id": "fixed", "description": "The fix changes the outcome of this check",
               "scope": ["subject.txt"], "evidence_type": "check", "verifier_role": "parent",
               "expect_fail_before": True, "check": {"id": "tests", "argv": argv or FIXED}}
        row.update(criterion)
        return {"schema_version": 1, "contract_id": "red-green", "revision": 1, "criteria": [row]}

    def refused(self, contract, pattern, name="writer"):
        result = self.call("rig_job_start", id=name, role="parent", files=["subject.txt"],
                           acceptance_contract=contract)
        self.assertTrue(result.get("isError"), result)
        self.assertRegex(json.dumps(result), pattern)
        # Nothing stays held: the same scope is immediately admissible again.
        self.assertEqual([row for row in admission._records(self.repo) if row.get("stage") != "released"], [])
        return result

    def work(self):
        self.begin(self.red_contract())
        (self.repo / "subject.txt").write_text("after\n")
        return self.check(argv=FIXED)

    def baseline_path(self):
        return self.folder / "baselines" / "tests.json"

    def test_red_baseline_then_green_check_is_accepted(self):
        lease = self.start(acceptance_contract=self.red_contract())
        folder = self.repo / ".rig/jobs/writer"
        record = evidence.read_json(folder / "baselines/tests.json")
        self.assertEqual((record["status"], record["exit_code"], record["phase"]), ("red", 3, "baseline"))
        self.assertEqual(record["before_snapshot_id"], record["after_snapshot_id"])
        self.assertEqual(record["before_snapshot_id"], evidence.snapshot(self.repo, ["subject.txt"])["snapshot_id"])
        self.assertEqual(record["attempt_id"], lease["attempt_id"])
        self.assertEqual(record["contract_fingerprint"], lease["contract_fingerprint"])
        # The baseline is not a check result: it can never satisfy the requirement itself.
        self.assertEqual(verification._check_rows(folder), [])
        self.lease, self.folder = lease, folder
        self.assertFalse(self.finish(lease).get("isError"))
        (self.repo / "subject.txt").write_text("after\n")
        with self.assertRaisesRegex(ValueError, "missing required check"):
            self.accept()
        self.check(argv=FIXED)
        accepted = self.accept()
        outcome = accepted["criterion_outcomes"][0]
        self.assertEqual((outcome["baseline"], outcome["baseline_exit_code"]), ("red", 3))
        self.assertEqual(outcome["baseline_snapshot_id"], record["before_snapshot_id"])
        self.assertNotEqual(outcome["baseline_snapshot_id"], accepted["snapshot_id"])
        self.assertEqual(verification.assessment(self.repo, folder, refresh=True)["state"], "verified")

    def test_check_that_already_passes_refuses_admission(self):
        (self.repo / "subject.txt").write_text("after\n")
        self.refused(self.red_contract(), "baseline check already passes: tests")
        (self.repo / "subject.txt").write_text("before\n")
        self.start(name="second", acceptance_contract=self.red_contract())  # the scope was not left held

    def test_inconclusive_baselines_refuse_admission(self):
        cases = {
            "missing program": ([str(self.repo / "no-such-program")], "could not start"),
            "exit 127": ([sys.executable, "-c", "import sys; sys.exit(127)"], "exit 127"),
            "exit 126": ([sys.executable, "-c", "import sys; sys.exit(126)"], "exit 126"),
            "changes scope": ([sys.executable, "-c", "open('subject.txt','w').write('x'); raise SystemExit(1)"],
                              "changed the scoped files"),
        }
        for name, (argv, pattern) in cases.items():
            with self.subTest(name):
                (self.repo / "subject.txt").write_text("before\n")
                self.refused(self.red_contract(argv), "inconclusive.*" + pattern, name=name.replace(" ", "-"))

    def test_baseline_timeout_is_inconclusive(self):
        hang = [sys.executable, "-c", "import time; time.sleep(30)"]
        with patch.object(baseline_checks, "TIMEOUT_SECONDS", 0.3):
            self.refused(self.red_contract(hang), "inconclusive.*timed out")

    def test_missing_or_edited_baseline_blocks_acceptance(self):
        self.work()
        path = self.baseline_path()
        original = path.read_text()
        path.unlink()
        with self.assertRaisesRegex(ValueError, "missing red baseline"):
            self.accept()
        for name, change in {"exit code": {"exit_code": 0}, "status": {"status": "passed"},
                             "snapshot": {"before_snapshot_id": "0" * 64}, "argv": {"argv": ["true"]},
                             "attempt": {"attempt_id": "another"}}.items():
            with self.subTest(name):
                path.write_text(json.dumps({**json.loads(original), **change}))
                with self.assertRaisesRegex(ValueError, "baseline"):
                    self.accept()
        path.write_text(original)
        output = self.folder / "baselines/tests.stdout.log"
        output.write_text("rewritten\n")
        with self.assertRaisesRegex(ValueError, "baseline output changed"):
            self.accept()
        output.write_text("")
        self.assertEqual(self.accept()["state"], "verified")

    def test_losing_the_baseline_after_acceptance_downgrades_it(self):
        self.work()
        self.accept()
        self.assertEqual(verification.assessment(self.repo, self.folder, refresh=True)["state"], "verified")
        self.baseline_path().unlink()
        assessed = verification.assessment(self.repo, self.folder, refresh=True)
        self.assertEqual(assessed["state"], "pending")
        self.assertIn("missing red baseline", assessed["reason"])

    def test_a_red_baseline_is_reused_not_rerun(self):
        lease = self.start(acceptance_contract=self.red_contract())
        folder = self.repo / ".rig/jobs/writer"
        reservation = admission.get_reservation(self.repo, lease["reservation_id"])
        first = evidence.read_json(folder / "baselines/tests.json")
        (self.repo / "subject.txt").write_text("after\n")  # a re-run would now pass
        self.assertEqual(baseline_checks.bind(self.repo, folder, reservation), [first])

    def test_baseline_runs_before_any_reservation_exists(self):
        seen = []
        original = baseline_checks._execute
        def execute(*args, **kwargs):
            seen.append(list(admission._records(self.repo)))
            return original(*args, **kwargs)
        with patch.object(baseline_checks, "_execute", side_effect=execute):
            self.start(acceptance_contract=self.red_contract())
        self.assertEqual(seen, [[]])  # one run, outside admission: nothing was reserved yet

    def test_content_changed_between_baseline_and_admission_is_refused(self):
        original = baseline_checks.prepare
        def prepare(*args, **kwargs):
            prepared = original(*args, **kwargs)
            (self.repo / "subject.txt").write_text("someone else edited this\n")
            return prepared
        with patch.object(baseline_checks, "prepare", side_effect=prepare):
            self.refused(self.red_contract(), "scoped files changed between the baseline check and admission")

    def test_bind_without_prepared_results_runs_the_check_itself(self):
        lease = self.start(acceptance_contract=self.red_contract())
        folder = self.repo / ".rig/jobs/writer"
        reservation = admission.get_reservation(self.repo, lease["reservation_id"])
        first = evidence.read_json(folder / "baselines/tests.json")
        (folder / "baselines/tests.json").unlink()
        again = baseline_checks.bind(self.repo, folder, reservation)[0]
        self.assertEqual((again["status"], again["exit_code"]), ("red", 3))
        self.assertEqual(again["before_snapshot_id"], first["before_snapshot_id"])
        baseline_checks.require_red(folder, {**reservation}, reservation["acceptance_contract"]["criteria"][0]["check"])

    def test_temporary_baseline_output_is_removed(self):
        made = []
        original = baseline_checks.prepare
        def prepare(*args, **kwargs):
            made.append(original(*args, **kwargs))
            return made[-1]
        with patch.object(baseline_checks, "prepare", side_effect=prepare):
            self.start(acceptance_contract=self.red_contract())
        self.assertFalse(made[0]["directory"].exists())
        self.assertTrue((self.repo / ".rig/jobs/writer/baselines/tests.stdout.log").is_file())

    def test_refusals_are_logged_because_they_leave_no_job_behind(self):
        self.assertEqual(baseline_checks.refusals(self.repo), {"total": 0, "by_kind": {}, "recent": []})
        (self.repo / "subject.txt").write_text("after\n")
        self.refused(self.red_contract(), "already passes", name="passes")
        (self.repo / "subject.txt").write_text("before\n")
        self.refused(self.red_contract([str(self.repo / "no-such-program")]), "inconclusive", name="missing")
        original = baseline_checks.prepare
        def prepare(*args, **kwargs):
            prepared = original(*args, **kwargs)
            (self.repo / "subject.txt").write_text("edited meanwhile\n")
            return prepared
        with patch.object(baseline_checks, "prepare", side_effect=prepare):
            self.refused(self.red_contract(), "scoped files changed", name="changed")
        (self.repo / "subject.txt").write_text("before\n")
        self.start(name="admitted", acceptance_contract=self.red_contract())  # an admitted job logs nothing
        log = baseline_checks.refusals(self.repo)
        self.assertEqual(log["total"], 3)
        self.assertEqual(log["by_kind"], {"already_passes": 1, "content_changed": 1, "inconclusive": 1})
        first, second, third = log["recent"]
        self.assertEqual((first["kind"], first["subject"], first["exit_code"], first["stage"]),
                         ("already_passes", "tests", 0, "before-admission"))
        self.assertEqual((second["kind"], second["subject"]), ("inconclusive", "tests"))
        self.assertEqual((third["kind"], third["stage"]), ("content_changed", "admission"))
        self.assertEqual(first["contract_id"], "red-green")
        self.assertRegex(first["contract_fingerprint"], "^[a-f0-9]{64}$")
        self.assertFalse((self.repo / ".rig/jobs/passes").exists())  # nothing else records the refusal
        self.assertEqual(baseline_checks.refusals(self.repo, limit=1)["recent"], [third])

    def test_refusal_log_is_bounded_tolerant_and_never_blocks_admission(self):
        path = self.repo / ".rig" / baseline_checks.REFUSAL_LOG
        (self.repo / "subject.txt").write_text("after\n")
        with patch.object(baseline_checks, "MAX_REFUSAL_LOG_BYTES", 600):
            for index in range(8):
                self.refused(self.red_contract(), "already passes", name=f"again-{index}")
        kept = baseline_checks.refusals(self.repo)["total"]
        self.assertTrue(1 <= kept < 8, kept)
        path.write_text(path.read_text() + "not json\n[1, 2]\n")
        self.assertEqual(baseline_checks.refusals(self.repo)["total"], kept)
        with patch.object(baseline_checks, "_log_refusal", wraps=baseline_checks._log_refusal) as logged, \
                patch("pathlib.Path.open", side_effect=OSError("disk full")):
            error = baseline_checks.BaselineError("x", kind="already_passes", subject="tests", exit_code=0)
            baseline_checks._log_refusal(self.repo, None, "before-admission", error)  # swallowed
        self.assertEqual(logged.call_count, 1)
        child = baseline_checks.BaselineError("baseline checks are parent-only", kind="parent_only")
        baseline_checks._log_refusal(self.repo, None, "admission", child)
        self.assertEqual(baseline_checks.refusals(self.repo)["total"], kept)

    def test_refusals_command_prints_counts(self):
        import contextlib
        import io
        (self.repo / "subject.txt").write_text("after\n")
        self.refused(self.red_contract(), "already passes")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(baseline_checks.main(["--repo", str(self.repo)]), 0)
        self.assertIn("1 refused admission(s): 1 already_passes", output.getvalue())
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            baseline_checks.main(["--repo", str(self.repo), "--json"])
        self.assertEqual(json.loads(output.getvalue())["by_kind"], {"already_passes": 1})

    def test_contract_without_the_field_runs_nothing(self):
        self.begin()
        self.assertFalse((self.folder / "baselines").exists())
        self.check()
        self.assertion()
        self.assertNotIn("baseline", self.accept()["criterion_outcomes"][0])

    def test_only_a_true_flag_on_a_parent_check_is_valid(self):
        def normalize(contract, **options):
            return contracts.normalize(self.repo, contract, ["subject.txt"], **options)
        normalized = normalize(self.red_contract())
        self.assertIs(normalized["criteria"][0]["expect_fail_before"], True)
        self.assertNotEqual(contracts.fingerprint(normalized),
                            contracts.fingerprint(normalize(self.contract(review=False))))
        for value in (False, 1, "true", None, [True]):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "must be true when present"):
                normalize(self.red_contract(expect_fail_before=value))
        review = self.contract()
        review["criteria"][1]["expect_fail_before"] = True
        with self.assertRaisesRegex(ValueError, "cannot masquerade"):
            normalize(review)
        with self.assertRaisesRegex(ValueError, "requires verifier_role parent"):
            normalize(self.red_contract(verifier_role="independent-review"), independent_review=True)
        # The option stays out of the requirement row that rig_job_check compares exactly.
        self.assertEqual(contracts.requirements(normalized)["requirements"],
                         [{"id": "tests", "argv": FIXED, "cwd": "."}])

    def test_shared_check_needs_one_baseline_when_any_criterion_expects_red(self):
        contract = self.red_contract()
        contract["criteria"].append({**contract["criteria"][0], "id": "also"})
        del contract["criteria"][1]["expect_fail_before"]
        self.begin(contract)
        self.assertEqual(sorted(path.name for path in (self.folder / "baselines").glob("*.json")), ["tests.json"])
        (self.repo / "subject.txt").write_text("after\n")
        self.check(argv=FIXED)
        outcomes = {row["criterion_id"]: row for row in self.accept()["criterion_outcomes"]}
        self.assertEqual(outcomes["fixed"]["baseline"], "red")
        self.assertNotIn("baseline", outcomes["also"])

    def test_children_cannot_run_baselines(self):
        lease = self.start(acceptance_contract=self.red_contract())
        reservation = admission.get_reservation(self.repo, lease["reservation_id"])
        (self.repo / ".rig/jobs/writer/baselines/tests.json").unlink()
        with patch.dict("os.environ", {"RIG_JOB_ID": "child"}):
            with self.assertRaisesRegex(ValueError, "parent-only"):
                baseline_checks.bind(self.repo, self.repo / ".rig/jobs/writer", reservation)
            with self.assertRaisesRegex(ValueError, "parent-only"):
                baseline_checks.prepare(self.repo, self.red_contract(), ["subject.txt"])

    def test_preparation_projects_the_flag_into_the_contract(self):
        def draft(**check):
            return preparation_inputs.normalize(self.repo, {
                "task": "Fix the subject", "files": ["subject.txt"],
                "checks": [{"id": "tests", "argv": FIXED, **check}]})
        plain, red = draft(), draft(expect_fail_before=True)
        self.assertNotIn("expect_fail_before", plain["checks"][0])
        self.assertNotIn("expect_fail_before", preparation_binding.contract_for(self.repo, plain)["criteria"][0])
        self.assertIs(preparation_binding.contract_for(self.repo, red)["criteria"][0]["expect_fail_before"], True)
        with self.assertRaisesRegex(ValueError, "must be true when present"):
            draft(expect_fail_before=False)


if __name__ == "__main__":
    import unittest
    unittest.main()
