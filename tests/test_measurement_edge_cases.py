"""Regression tests for three counterexamples found by an invariant hunt on measurements."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

import property_support as support
import measurements

PRINT = "import json; print(json.dumps({'value': %r}))"


def row(samples):
    ordered = sorted(samples)
    return {"median": ordered[len(ordered) // 2], "min": ordered[0], "max": ordered[-1]}


class MeasurementEdgeCases(unittest.TestCase):
    def sampled(self, directory, value):
        measure = {"id": "m", "argv": [sys.executable, "-c", PRINT % value], "cwd": ".", "runs": 1,
                   "metric": {"source": "stdout_json", "key": "value"}}
        return measurements.sample(directory, ["subject.txt"], measure)

    def test_a_ratio_does_not_depend_on_the_unit_of_the_samples(self):
        bound = {"direction": "lower", "threshold": {"kind": "ratio", "value": 3}}
        with tempfile.TemporaryDirectory() as name:
            directory = Path(name)
            (directory / "subject.txt").write_text("x")
            achieved = {}
            for unit, scale in (("milli", 1.0), ("unit", 1e-3), ("kilo", 1e-6), ("mega", 1e-9)):
                before, after = self.sampled(directory, 4.26 * scale), self.sampled(directory, 1.37 * scale)
                self.assertGreater(after["median"], 0, unit)  # a small value must not collapse to zero
                achieved[unit] = measurements.evaluate(bound, before, after)["achieved"]
        for unit, value in achieved.items():
            self.assertAlmostEqual(value, 4.26 / 1.37, places=6, msg=f"{unit}: {achieved}")

    def test_an_unchanged_value_has_ratio_one_even_at_zero(self):
        for value in (0, 0.0, 7, -3):
            for direction in ("lower", "higher"):
                with self.subTest(value=value, direction=direction):
                    same = row([value, value, value])
                    bound = {"direction": direction, "threshold": {"kind": "ratio", "value": 0.9}}
                    result = measurements.evaluate(bound, same, same)
                    self.assertEqual((result["achieved"], result["passed"]), (1.0, True))
                    strict = {"direction": direction, "threshold": {"kind": "ratio", "value": 2}}
                    self.assertFalse(measurements.evaluate(strict, same, same)["passed"])

    def test_the_reported_value_agrees_with_the_verdict(self):
        for label, rng in support.cases():
            with self.subTest(label):
                required = float(rng.randint(1, 50))
                nudge = rng.choice([0.0, 1e-3, 1e-6, 4e-7, 1e-9, 1e-13]) * rng.choice([-1, 1])
                bound = {"direction": "lower", "threshold": {"kind": "ratio", "value": required}}
                result = measurements.evaluate(bound, row([required * (1 + nudge)]), row([1.0]))
                self.assertEqual(result["achieved"] >= result["required"], result["passed"], f"{label} {result}")
                json.dumps(result, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
