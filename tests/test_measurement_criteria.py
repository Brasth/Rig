"""Measurement criteria: accepted on an observed before/after difference, never on a claim."""
import json
import math
import sys
from unittest.mock import patch

import test_acceptance_contract as base
from test_native_admission import NativeHarness
import acceptance_contract as contracts
import admission
import change_evidence as evidence
import measurements
import rig_mcp
import verification

# Prints the size of the scoped file: a number the work can change, with no timing involved.
SIZE = [sys.executable, "-c", "import json; print(json.dumps({'bytes': len(open('subject.txt').read())}))"]


class MeasurementCriteria(NativeHarness):
    # Borrow the contract helpers without inheriting (and re-running) that suite's tests.
    contract, begin, snapshot, check, refs, assertion, accept = (
        getattr(base.AcceptanceContracts, name)
        for name in ("contract", "begin", "snapshot", "check", "refs", "assertion", "accept"))

    def setUp(self):
        super().setUp()
        (self.repo / "subject.txt").write_text("x" * 90)

    def measured(self, measure=None, **criterion):
        row = {"id": "smaller", "description": "The subject shrinks to a third or less",
               "scope": ["subject.txt"], "evidence_type": "measurement", "verifier_role": "parent",
               "measure": {"id": "size", "argv": SIZE, "runs": 3,
                           "metric": {"source": "stdout_json", "key": "bytes"},
                           "direction": "lower", "threshold": {"kind": "ratio", "value": 3}, **(measure or {})}}
        row.update(criterion)
        return {"schema_version": 1, "contract_id": "measured", "revision": 1, "criteria": [row]}

    def measure(self, name="size"):
        return measurements.run_after(self.repo, self.folder, name, **self.auth(self.lease))

    def tool(self, measure, **credentials):
        return rig_mcp.call_tool("rig_job_measure", {"repo": str(self.repo), "id": "writer", "name": measure, **credentials})

    def refused(self, contract, pattern, name="writer"):
        result = self.call("rig_job_start", id=name, role="parent", files=["subject.txt"],
                           acceptance_contract=contract)
        self.assertTrue(result.get("isError"), result)
        self.assertRegex(json.dumps(result), pattern)
        self.assertEqual([row for row in admission._records(self.repo) if row.get("stage") != "released"], [])

    def normalize(self, contract):
        return contracts.normalize(self.repo, contract, ["subject.txt"])

    def test_baseline_then_measured_improvement_is_accepted(self):
        self.begin(self.measured())
        before = evidence.read_json(self.folder / "measurements/size.before.json")
        self.assertEqual((before["samples"], before["median"], before["phase"]), ([90.0, 90.0, 90.0], 90.0, "before"))
        self.assertEqual(before["attempt_id"], self.lease["attempt_id"])
        (self.repo / "subject.txt").write_text("x" * 30)
        with self.assertRaisesRegex(ValueError, "missing current measurement: size"):
            self.accept()
        result = self.measure()
        self.assertEqual(result["samples"], [30.0, 30.0, 30.0])
        self.assertEqual(result["evaluation"]["achieved"], 3.0)
        self.assertTrue(result["evaluation"]["passed"])
        accepted = self.accept()
        outcome = accepted["criterion_outcomes"][0]
        self.assertEqual((outcome["provenance"], outcome["achieved"], outcome["before_median"], outcome["after_median"]),
                         ("computed_measurement", 3.0, 90.0, 30.0))
        self.assertEqual(accepted["method"], "checks")
        self.assertEqual(verification.assessment(self.repo, self.folder, refresh=True)["state"], "verified")

    def test_missing_the_threshold_blocks_acceptance_and_names_the_value(self):
        self.begin(self.measured())
        (self.repo / "subject.txt").write_text("x" * 45)
        self.assertFalse(self.measure()["evaluation"]["passed"])
        with self.assertRaisesRegex(ValueError, r"did not meet its threshold: size \(achieved 2.0, required ratio 3.0 lower\)"):
            self.accept()

    def test_content_changed_after_measuring_makes_it_stale(self):
        self.begin(self.measured())
        (self.repo / "subject.txt").write_text("x" * 30)
        self.measure()
        (self.repo / "subject.txt").write_text("y" * 30)
        with self.assertRaisesRegex(ValueError, "did not observe the current content"):
            self.accept()
        self.measure()
        self.accept()
        (self.repo / "subject.txt").write_text("z" * 30)
        self.assertEqual(verification.assessment(self.repo, self.folder, refresh=True)["state"], "pending")

    def test_edited_or_missing_records_block_acceptance(self):
        self.begin(self.measured())
        (self.repo / "subject.txt").write_text("x" * 30)
        self.measure()
        for phase, pattern in (("before", "missing baseline measurement"), ("after", "missing current measurement")):
            path = self.folder / f"measurements/size.{phase}.json"
            original = path.read_text()
            with self.subTest(phase, change="edited"):
                path.write_text(json.dumps({**json.loads(original), "samples": [1.0, 1.0, 1.0], "median": 1.0}))
                with self.assertRaisesRegex(ValueError, pattern):
                    self.accept()
            with self.subTest(phase, change="deleted"):
                path.unlink()
                with self.assertRaisesRegex(ValueError, pattern):
                    self.accept()
            path.write_text(original)
        self.assertEqual(self.accept()["state"], "verified")

    def test_failed_remeasurement_replaces_an_earlier_pass(self):
        self.begin(self.measured())
        (self.repo / "subject.txt").write_text("x" * 30)
        self.measure()
        with patch.object(measurements, "sample", side_effect=measurements.MeasurementError("run 1 of 3 exited 2")):
            with self.assertRaisesRegex(ValueError, "exited 2"):
                self.measure()
        with self.assertRaisesRegex(ValueError, "measurement failed: size"):
            self.accept()

    def test_unusable_baseline_refuses_admission(self):
        cases = {
            "nonzero": ([sys.executable, "-c", "raise SystemExit(5)"], "exited 5"),
            "not-json": ([sys.executable, "-c", "print('fast')"], "not one JSON object"),
            "missing-key": ([sys.executable, "-c", "print('{}')"], "has no 'bytes' value"),
            "not-finite": ([sys.executable, "-c", "print('{\"bytes\": NaN}')"], "not a finite number"),
            "boolean": ([sys.executable, "-c", "print('{\"bytes\": true}')"], "not a finite number"),
            "changes-scope": ([sys.executable, "-c", "open('subject.txt','a').write('x'); print('{\"bytes\": 1}')"],
                              "changed the scoped files"),
            "missing-program": ([str(self.repo / "no-such-program")], "could not start"),
        }
        for name, (argv, pattern) in cases.items():
            with self.subTest(name):
                self.refused(self.measured({"argv": argv}), pattern, name=name)

    def test_unusable_baseline_measurement_is_logged_as_a_refusal(self):
        import baseline_checks
        self.refused(self.measured({"argv": [sys.executable, "-c", "raise SystemExit(5)"]}), "exited 5")
        log = baseline_checks.refusals(self.repo)
        self.assertEqual(log["by_kind"], {"measurement_unusable": 1})
        self.assertEqual((log["recent"][0]["subject"], log["recent"][0]["contract_id"]), ("size", "measured"))

    def test_measure_timeout_refuses_admission(self):
        slow = [sys.executable, "-c", "import time; time.sleep(30)"]
        with patch.object(measurements, "TIMEOUT_SECONDS", 0.3), \
                patch.object(__import__("baseline_checks"), "TIMEOUT_SECONDS", 0.3):
            self.refused(self.measured({"argv": slow}), "timed out")

    def test_wall_time_uses_the_clock_seam_and_flags_overlap_as_noisy(self):
        ticks = iter([0, 0.100, 1, 1.120, 2, 2.110,    # before: 100, 120, 110 ms
                      3, 3.050, 4, 4.105, 5, 5.040])   # after: 50, 105, 40 ms
        quick = [sys.executable, "-c", "pass"]
        contract = self.measured({"argv": quick, "metric": {"source": "wall_time_ms"},
                                  "threshold": {"kind": "ratio", "value": 2}})
        with patch.object(measurements, "_clock", side_effect=lambda: next(ticks)):
            self.begin(contract)
            result = self.measure()
        before = evidence.read_json(self.folder / "measurements/size.before.json")
        self.assertEqual(before["samples"], [100.0, 120.0, 110.0])
        self.assertEqual(result["samples"], [50.0, 105.0, 40.0])
        evaluation = result["evaluation"]
        self.assertEqual((evaluation["before_median"], evaluation["after_median"], evaluation["achieved"]),
                         (110.0, 50.0, 2.2))
        self.assertTrue(evaluation["passed"])
        self.assertTrue(evaluation["noisy"])  # one after-run (105) is no better than the best before-run (100)
        self.assertTrue(self.accept()["criterion_outcomes"][0]["noisy"])

    def test_evaluation_rules(self):
        def run(direction, kind, value, before, after):
            measure = {"direction": direction, "threshold": {"kind": kind, "value": value}}
            row = lambda samples: {"median": sorted(samples)[len(samples) // 2], "min": min(samples), "max": max(samples)}
            return measurements.evaluate(measure, row(before), row(after))
        self.assertEqual(run("lower", "ratio", 2, [10, 10, 10], [5, 5, 5])["achieved"], 2.0)
        self.assertFalse(run("lower", "ratio", 2, [10, 10, 10], [6, 6, 6])["passed"])
        self.assertEqual(run("higher", "ratio", 3, [2, 2, 2], [8, 8, 8])["achieved"], 4.0)
        self.assertTrue(run("lower", "absolute", 5, [10, 10, 10], [5, 5, 5])["passed"])
        self.assertFalse(run("higher", "absolute", 5, [1, 1, 1], [4, 4, 4])["passed"])
        self.assertTrue(run("lower", "ratio", 0.5, [10, 10, 10], [15, 15, 15])["passed"])  # a regression bound
        zero = run("lower", "ratio", 100, [10, 10, 10], [0, 0, 0])
        self.assertEqual((zero["passed"], zero["achieved"]), (True, "unbounded"))
        unchanged = run("lower", "ratio", 1, [0, 0, 0], [0, 0, 0])  # no quotient exists; unchanged is ratio 1
        self.assertEqual((unchanged["passed"], unchanged["achieved"]), (True, 1.0))
        self.assertFalse(run("lower", "ratio", 2, [0, 0, 0], [0, 0, 0])["passed"])
        self.assertFalse(run("lower", "ratio", 2, [10, 10, 10], [5, 5, 5])["noisy"])
        self.assertTrue(run("higher", "ratio", 1, [5, 6, 7], [6, 8, 9])["noisy"])
        json.dumps(zero, allow_nan=False)

    def test_stretch_target_is_reported_and_never_required(self):
        contract = self.measured({"stretch": {"kind": "ratio", "value": 100}})
        self.assertNotEqual(contracts.fingerprint(self.normalize(contract)),
                            contracts.fingerprint(self.normalize(self.measured())))
        self.begin(contract)
        (self.repo / "subject.txt").write_text("x" * 30)   # 3x: meets the floor, far from the target
        evaluation = self.measure()["evaluation"]
        self.assertEqual((evaluation["passed"], evaluation["stretch_met"], evaluation["stretch_target"]),
                         (True, False, 100.0))
        outcome = self.accept()["criterion_outcomes"][0]
        self.assertEqual((outcome["result"], outcome["stretch_met"]), ("pass", False))
        self.assertEqual(verification.assessment(self.repo, self.folder, refresh=True)["state"], "verified")

    def test_stretch_met_and_absence(self):
        def run(direction, kind, value, stretch, before, after):
            measure = {"direction": direction, "threshold": {"kind": kind, "value": value}}
            if stretch is not None:
                measure["stretch"] = {"kind": kind, "value": stretch}
            row = lambda samples: {"median": sorted(samples)[len(samples) // 2], "min": min(samples), "max": max(samples)}
            return measurements.evaluate(measure, row(before), row(after))
        self.assertNotIn("stretch_met", run("lower", "ratio", 2, None, [10], [5]))
        self.assertTrue(run("lower", "ratio", 2, 10, [100], [10])["stretch_met"])
        self.assertTrue(run("lower", "ratio", 2, 10, [100], [0])["stretch_met"])
        self.assertFalse(run("lower", "ratio", 2, 10, [100], [20])["stretch_met"])
        self.assertTrue(run("higher", "ratio", 2, 4, [5], [20])["stretch_met"])
        self.assertTrue(run("lower", "absolute", 50, 10, [100], [10])["stretch_met"])
        self.assertFalse(run("lower", "absolute", 50, 10, [100], [40])["stretch_met"])
        self.assertTrue(run("higher", "absolute", 50, 90, [10], [95])["stretch_met"])
        missed = run("lower", "ratio", 3, 10, [100], [50])
        self.assertEqual((missed["passed"], missed["stretch_met"]), (False, False))

    def test_stretch_validation_and_brief_line(self):
        import preparation_handoff
        stretch = lambda **change: self.normalize(self.measured(change))["criteria"][0]["measure"]
        self.assertEqual(stretch(stretch={"kind": "ratio", "value": 3})["stretch"], {"kind": "ratio", "value": 3.0})
        self.assertNotIn("stretch", stretch())
        invalid = {
            "weaker ratio": {"stretch": {"kind": "ratio", "value": 2}},
            "other kind": {"stretch": {"kind": "absolute", "value": 1}},
            "weaker absolute lower": {"threshold": {"kind": "absolute", "value": 10}, "stretch": {"kind": "absolute", "value": 20}},
            "weaker absolute higher": {"direction": "higher", "threshold": {"kind": "absolute", "value": 10},
                                       "stretch": {"kind": "absolute", "value": 5}},
            "zero ratio": {"stretch": {"kind": "ratio", "value": 0}},
            "text": {"stretch": {"kind": "ratio", "value": "100"}}, "extra": {"stretch": {"kind": "ratio", "value": 9, "x": 1}},
            "null": {"stretch": None},
        }
        for name, change in invalid.items():
            with self.subTest(name), self.assertRaises(ValueError):
                stretch(**change)
        stretch(threshold={"kind": "absolute", "value": 10}, stretch={"kind": "absolute", "value": 2})
        line = preparation_handoff.measurement_requirement(stretch(stretch={"kind": "ratio", "value": 100}))
        self.assertEqual(line, "Target: at least 100x lower than before the work. Required for acceptance: "
                               "Median 'bytes' over 3 run(s) must be at least 3x lower than before the work.")
        absolute = stretch(threshold={"kind": "absolute", "value": 10}, stretch={"kind": "absolute", "value": 2})
        self.assertIn("Target: at most 2. Required for acceptance:", preparation_handoff.measurement_requirement(absolute))

    def test_prepared_brief_changes_with_the_stretch_value(self):
        import preparation_binding
        import preparation_inputs
        measure = self.measured()["criteria"][0]["measure"]
        def built(value):
            draft = preparation_inputs.normalize(self.repo, {
                "task": "Shrink the subject", "files": ["subject.txt"],
                "measurements": [{**measure, "stretch": {"kind": "ratio", "value": value}}]})
            return preparation_binding.build(self.repo, draft)
        (first, details), (second, _) = built(100), built(50)
        self.assertIn("Target: at least 100x lower than before the work.", details["brief"])
        self.assertEqual(details["contract"]["criteria"][0]["measure"]["stretch"], {"kind": "ratio", "value": 100.0})
        self.assertNotEqual(first["fingerprint"], second["fingerprint"])

    def test_contract_validation(self):
        normalized = self.normalize(self.measured())
        measure = normalized["criteria"][0]["measure"]
        self.assertEqual((measure["cwd"], measure["threshold"]["value"]), (".", 3.0))
        self.assertEqual(self.normalize(normalized), normalized)
        self.assertEqual(contracts.fingerprint(self.normalize(self.measured({"threshold": {"kind": "ratio", "value": 3.0}}))),
                         contracts.fingerprint(normalized))
        self.assertNotEqual(contracts.fingerprint(self.normalize(self.measured({"runs": 4}))),
                            contracts.fingerprint(normalized))
        self.assertEqual(contracts.requirements(normalized), {"requirements": [], "manual_criteria": []})
        invalid = {
            "runs zero": {"runs": 0}, "runs many": {"runs": 31}, "runs bool": {"runs": True},
            "source": {"metric": {"source": "cpu"}}, "key missing": {"metric": {"source": "stdout_json"}},
            "key on wall time": {"metric": {"source": "wall_time_ms", "key": "x"}},
            "direction": {"direction": "faster"}, "kind": {"threshold": {"kind": "percent", "value": 1}},
            "ratio zero": {"threshold": {"kind": "ratio", "value": 0}},
            "value text": {"threshold": {"kind": "ratio", "value": "3"}},
            "value bool": {"threshold": {"kind": "absolute", "value": True}},
            "value infinite": {"threshold": {"kind": "absolute", "value": math.inf}},
            "argv empty": {"argv": []}, "cwd outside": {"cwd": ".."}, "unknown key": {"shell": True},
            "id": {"id": "bad id"},
        }
        for name, change in invalid.items():
            with self.subTest(name), self.assertRaises(ValueError):
                self.normalize(self.measured(change))
        for name, change in {"with check": {"check": {"id": "c", "argv": SIZE}}, "with artifact": {"artifact_kind": "note"},
                             "with red flag": {"expect_fail_before": True},
                             "independent": {"verifier_role": "independent-review"}}.items():
            with self.subTest(name), self.assertRaises(ValueError):
                contracts.normalize(self.repo, self.measured(**change), ["subject.txt"], independent_review=True)
        twice = self.measured()
        twice["criteria"].append({**twice["criteria"][0], "id": "again"})
        with self.assertRaisesRegex(ValueError, "measure IDs must be unique"):
            self.normalize(twice)
        check = self.contract(review=False)
        check["criteria"][0]["measure"] = self.measured()["criteria"][0]["measure"]
        with self.assertRaisesRegex(ValueError, "cannot use review artifacts or measures"):
            self.normalize(check)

    def test_mixed_contract_needs_the_check_the_review_and_the_measurement(self):
        contract = self.contract()
        contract["criteria"].append(self.measured()["criteria"][0])
        self.begin(contract)
        (self.repo / "subject.txt").write_text("x" * 10)
        self.check()
        self.assertion()
        with self.assertRaisesRegex(ValueError, "missing current measurement"):
            self.accept()
        self.measure()
        accepted = self.accept()
        self.assertEqual(accepted["method"], "mixed")
        self.assertEqual(sorted(row["provenance"] for row in accepted["criterion_outcomes"]),
                         ["computed_check", "computed_measurement", "parent_assertion"])

    def test_tool_is_parent_only_and_needs_a_declared_measure_and_stopped_execution(self):
        self.assertIn("rig_job_measure", rig_mcp.PARENT_TOOL_NAMES)
        self.assertNotIn("rig_job_measure", rig_mcp.CHILD_TOOL_NAMES)
        self.lease = self.start(acceptance_contract=self.measured())
        self.folder = self.repo / ".rig/jobs/writer"
        running = self.tool("size", **self.auth(self.lease))
        self.assertTrue(running.get("isError"), running)
        self.assertIn("confirmed stopped", json.dumps(running))
        self.assertFalse(self.finish(self.lease).get("isError"))
        (self.repo / "subject.txt").write_text("x" * 9)
        unknown = self.tool("other", **self.auth(self.lease))
        self.assertIn("must match a measurement criterion", json.dumps(unknown))
        missing_token = self.tool("size")
        self.assertTrue(missing_token.get("isError"), missing_token)
        result = self.tool("size", **self.auth(self.lease))
        self.assertFalse(result.get("isError"), result)
        self.assertEqual(json.loads(result["content"][0]["text"])["evaluation"]["achieved"], 10.0)
        with patch.dict("os.environ", {"RIG_JOB_ID": "child"}):
            with self.assertRaisesRegex(ValueError, "parent-only"):
                self.measure()

    def test_preparation_projects_measurements_into_the_brief_and_contract(self):
        import preparation_binding
        import preparation_handoff
        import preparation_inputs
        measure = self.measured()["criteria"][0]["measure"]
        def draft(**extra):
            return preparation_inputs.normalize(self.repo, {"task": "Shrink the subject", "files": ["subject.txt"], **extra})
        plain, prepared = draft(manual_criteria=["Reviewed"]), draft(measurements=[measure])
        self.assertNotIn("measurements", plain)
        row = preparation_binding.contract_for(self.repo, prepared)["criteria"][0]
        self.assertEqual((row["evidence_type"], row["measure"]["threshold"]), ("measurement", {"kind": "ratio", "value": 3.0}))
        self.assertFalse([gap for gap in preparation_binding.draft_gaps(self.repo, prepared) if "checks" in gap])
        brief = preparation_handoff.render({**prepared, "task": "Shrink the subject"})
        self.assertIn("- Required measurement size:", brief)
        self.assertIn("Median 'bytes' over 3 run(s) must be at least 3x lower than before the work.", brief)
        # The prepared object, brief and contract bind together at launch like any other preparation.
        preparation, details = preparation_binding.build(self.repo, prepared)
        preparation_binding.validate_launch(self.repo, preparation, brief=details["brief"], files=["subject.txt"],
                                            acceptance_contract=details["contract"], access="write")
        self.assertIn("- Required measurement size:", details["brief"])
        with self.assertRaises(ValueError):
            draft(measurements=[{**measure, "runs": 0}])
        with self.assertRaisesRegex(ValueError, "duplicate measure ID"):
            draft(measurements=[measure, measure])


if __name__ == "__main__":
    import unittest
    unittest.main()
