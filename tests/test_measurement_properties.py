"""Generated-input properties of measurement evaluation (standard library only).

Found by reading ``measurements.evaluate`` for what it relies on without
stating. Replay a failure with the RIG_PROPERTY_SEED printed in its message.
"""
import json
import unittest

import property_support as support
import acceptance_contract as contracts
import measurements


def summary(samples):
    ordered = sorted(samples)
    middle = len(ordered) // 2
    median = ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2
    return {"median": median, "min": ordered[0], "max": ordered[-1]}


def samples(rng, *, positive=True):
    low = 0.001 if positive else 0.0
    center = rng.choice([rng.uniform(low, 5), rng.uniform(low, 5000), float(rng.randint(1 if positive else 0, 500))])
    spread = rng.choice([0.0, 0.02, 0.3])
    return [max(low, center * (1 + rng.uniform(-spread, spread))) for _ in range(rng.randint(1, 9))]


def measure(rng, *, kind=None, stretch=None):
    direction = rng.choice(["lower", "higher"])
    kind = kind or rng.choice(["ratio", "absolute"])
    value = round(rng.choice([rng.uniform(0.05, 0.99), rng.uniform(1, 40), float(rng.randint(1, 100))]), 6)
    result = {"direction": direction, "threshold": {"kind": kind, "value": value}}
    if rng.random() < 0.6 if stretch is None else stretch:
        harder = rng.uniform(1, 5)
        easier_is_larger = kind == "absolute" and direction == "lower"
        result["stretch"] = {"kind": kind, "value": round(value / harder if easier_is_larger else value * harder, 6)}
    return result


class EvaluationProperties(unittest.TestCase):
    def test_result_is_plain_json_with_a_stable_shape(self):
        for label, rng in support.cases():
            with self.subTest(label):
                declared = measure(rng)
                result = measurements.evaluate(declared, summary(samples(rng, positive=False)),
                                               summary(samples(rng, positive=False)))
                json.dumps(result, allow_nan=False)
                expected = {"passed", "achieved", "required", "kind", "direction", "noisy",
                            "before_median", "after_median"}
                if "stretch" in declared:
                    expected |= {"stretch_met", "stretch_target"}
                self.assertEqual(set(result), expected, label)
                self.assertIs(type(result["passed"]), bool, label)
                self.assertIs(type(result["noisy"]), bool, label)

    def test_meeting_the_stretch_implies_meeting_the_threshold(self):
        for label, rng in support.cases(4 * support.CASES):
            with self.subTest(label):
                result = measurements.evaluate(measure(rng, stretch=True), summary(samples(rng)), summary(samples(rng)))
                if result["stretch_met"]:
                    self.assertTrue(result["passed"], f"{label} {result}")

    def test_ratio_does_not_depend_on_the_unit(self):
        for label, rng in support.cases():
            with self.subTest(label):
                declared = measure(rng, kind="ratio")
                before, after, factor = samples(rng), samples(rng), rng.choice([1e-9, 0.001, 0.5, 3.0, 1000.0])
                first = measurements.evaluate(declared, summary(before), summary(after))
                second = measurements.evaluate(declared, summary([value * factor for value in before]),
                                               summary([value * factor for value in after]))
                self.assertAlmostEqual(first["achieved"], second["achieved"], delta=1e-9 * first["achieved"], msg=label)
                if abs(first["achieved"] - declared["threshold"]["value"]) > 1e-9 * first["achieved"]:
                    self.assertEqual(first["passed"], second["passed"], label)  # away from the boundary

    def test_swapping_the_states_and_the_direction_gives_the_same_ratio(self):
        for label, rng in support.cases():
            with self.subTest(label):
                declared = measure(rng, kind="ratio", stretch=False)
                mirrored = {**declared, "direction": "higher" if declared["direction"] == "lower" else "lower"}
                before, after = summary(samples(rng)), summary(samples(rng))
                first = measurements.evaluate(declared, before, after)
                second = measurements.evaluate(mirrored, after, before)
                self.assertEqual((first["achieved"], first["passed"], first["noisy"]),
                                 (second["achieved"], second["passed"], second["noisy"]), label)

    def test_a_better_result_never_turns_a_pass_into_a_failure(self):
        for label, rng in support.cases():
            with self.subTest(label):
                declared = measure(rng)
                before, after = samples(rng), samples(rng)
                improvement = rng.uniform(1.0, 10.0)
                better = [value / improvement if declared["direction"] == "lower" else value * improvement
                          for value in after]
                first = measurements.evaluate(declared, summary(before), summary(after))
                second = measurements.evaluate(declared, summary(before), summary(better))
                if first["passed"]:
                    self.assertTrue(second["passed"], f"{label} {first} {second}")

    def test_absolute_thresholds_ignore_the_baseline(self):
        for label, rng in support.cases():
            with self.subTest(label):
                declared = measure(rng, kind="absolute")
                after = summary(samples(rng))
                first = measurements.evaluate(declared, summary(samples(rng)), after)
                second = measurements.evaluate(declared, summary(samples(rng)), after)
                self.assertEqual((first["passed"], first["achieved"]), (second["passed"], second["achieved"]), label)
                # Reported to twelve significant digits, like a stored median.
                self.assertAlmostEqual(first["achieved"], after["median"], delta=1e-11 * after["median"], msg=label)

    def test_separated_ranges_are_not_noisy_and_overlapping_ones_are(self):
        for label, rng in support.cases():
            with self.subTest(label):
                declared = measure(rng)
                before = samples(rng)
                gap = rng.uniform(1.5, 4)
                clear = [value / (gap * max(before) / min(before)) for value in before]
                if declared["direction"] == "higher":
                    clear = [value * gap * max(before) / min(before) for value in before]
                self.assertFalse(measurements.evaluate(declared, summary(before), summary(clear))["noisy"], label)
                self.assertTrue(measurements.evaluate(declared, summary(before), summary(before))["noisy"], label)

    def test_unchanged_positive_values_have_ratio_one(self):
        for label, rng in support.cases():
            with self.subTest(label):
                declared = measure(rng, kind="ratio")
                same = summary(samples(rng))
                result = measurements.evaluate(declared, same, same)
                self.assertEqual(result["achieved"], 1.0, label)
                self.assertEqual(result["passed"], declared["threshold"]["value"] <= 1.0, label)

    def test_every_generated_measure_is_a_valid_contract_measure(self):
        # Keeps this generator honest: the properties above only matter for measures a contract can hold.
        for label, rng in support.cases():
            with self.subTest(label):
                declared = {"id": "m", "argv": ["x"], "runs": 3, "metric": {"source": "wall_time_ms"}, **measure(rng)}
                normalized = contracts.measure(support.ROOT, declared)
                self.assertEqual(normalized["threshold"], declared["threshold"], label)


if __name__ == "__main__":
    unittest.main()
