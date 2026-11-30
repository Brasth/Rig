# Dogfooding red-then-green checks, measurements, probes and the new recipes

Status: 2026-11-30. Three real tasks on Rig's own code were run through the new
features. What was and was not exercised is stated first, because it limits what
the results mean.

## What was actually run

- **Parent only, no workers.** The environment had no worker CLI or provider
  account. Each task was prepared, started, finished, checked, measured and
  accepted through the real MCP tools (`rig_task_probe`, `rig_task_prepare`,
  `rig_workflow_recipe_preview` via prepare, `rig_job_start`, `rig_job_finish`,
  `rig_job_check`, `rig_job_measure`, `rig_job_criterion`, `rig_job_accept`),
  with the parent doing the writing as a `role: parent` job.
- **Recipes were previewed, not advanced.** `optimize` and `invariant-hunt` were
  previewed with real contracts and their writer stage was run as a parent job
  with that same contract. No workflow was created or advanced, so the research
  stage, the independent review stage and final verification did not run.
- **In a scratch clone.** Rig was initialized only in a temporary clone; the
  working repository was not initialized or enabled.
- **Not run:** the `prune` recipe, the preparation pilot (it needs at least ten
  task pairs on real providers), and any measurement of how often
  red-then-green refuses a contract in practice.

## Task 1: `optimize` on contract normalization

Goal: make `acceptance_contract.normalize` much faster on a contract with many
criteria, without changing what it accepts, rejects or returns.

- **Finding and probe.** The draft claimed that `normalize()` resolves every
  scope path again for every criterion. Its probe counted filesystem path
  resolutions for a 1-criterion and an 8-criterion contract over the same five
  files. Unprobed, preparation reported `finding-unprobed` and the brief read
  `[verified, probe not run]`. `rig_task_probe` ran it (20 resolutions against
  114), stored a receipt, and the brief then read `[verified, probed]`.
- **Contract.** A check (the contract, baseline, measurement and property test
  files) and a measurement: `tests/benchmark_contract_normalize.py`, 5 runs,
  `stdout_json` key `ms`, lower is better, threshold ratio 3, stretch ratio 20.
  The brief carried the line "Target: at least 20x lower than before the work.
  Required for acceptance: Median 'ms' over 5 run(s) must be at least 3x lower
  than before the work."
- **Baseline at admission.** Samples 20.98, 21.57, 20.72, 21.61, 20.83 ms;
  median 20.98 ms.
- **Change.** Each distinct scope path and each distinct check `cwd` is now
  validated once per `normalize()` call, in the original order. Nothing is kept
  across calls.
- **After.** `rig_job_measure` was refused while the job was still running
  ("execution must be confirmed stopped before verification"). After finish:
  2.32, 2.32, 2.30, 2.33, 2.35 ms; median 2.32 ms. Achieved 9.03x, required 3x,
  not noisy, `stretch_met: false`.
- **Outcome.** Accepted, state `verified`. The stretch target was not met and
  the job was accepted anyway, which is the intended behavior.

The benchmark reports the best of seven internal rounds, which is why five
samples agree to within about 4% on a machine that was also running the test
suite. A plain `wall_time_ms` measure of the same script would have been noisier.

## Task 2: `invariant-hunt` on measurement evaluation

Goal: find what `measurements.evaluate` relies on without stating, and pin each
invariant with a generated-input test.

Eight invariants hold and became `tests/test_measurement_properties.py` (result
shape, stretch implies threshold, mirrored direction, monotonic improvement,
absolute thresholds ignore the baseline, noise flag, unchanged values, generator
validity). Three did not hold. Following the recipe, they were written as a
failing reproduction under the job's `evidence/` directory, not added to the
suite, and recorded with a review assertion:

1. **A ratio depended on the unit.** Samples were rounded to six decimal places
   when taken. The same change measured in milliseconds, seconds and
   kiloseconds gave ratios 3.11, 3.11 and 4.0, and a small enough value rounded
   to zero and would have reported an unbounded improvement.
2. **An unchanged value of zero had no ratio.** Zero before and zero after
   evaluated to "no result", so a regression bound (a ratio below 1) could never
   pass for a count that was already zero, such as lint warnings.
3. **The reported value could disagree with the verdict.** The verdict was
   decided before rounding, so a result could be reported as "achieved 3.0,
   required 3.0" and still fail.

Outcome: accepted, state `verified`, method `mixed` (one computed check, one
parent assertion with two evidence files).

All three were defects in code written earlier the same day, and an existing
test had pinned the second one as correct behavior.

## Task 3: red-then-green fix of the three counterexamples

The parent first added `tests/test_measurement_edge_cases.py` with one failing
test per counterexample, then started a job on `scripts/measurements.py` with
that test file as a check carrying `expect_fail_before`.

- **A passing check was refused.** Marking the existing (green) measurement
  suite as expected-red was refused before anything was reserved: "baseline
  check already passes: measurement-suite. It cannot prove this work".
- **Red baseline.** The edge-case check exited 1 on the admitted content in
  0.3 s.
- **Fix.** Samples and medians keep twelve significant digits instead of six
  decimal places; an unchanged value has ratio 1, including at zero; the verdict
  is decided on the value that is reported.
- **A contract check contradicted the fix.** The second check, the existing
  measurement suite, failed after the fix because one of its tests asserted the
  zero defect. That file was outside the job's scope and the contract was
  frozen. The parent corrected the test as its own action and then ran the
  check. This is the red-then-green limit showing up in practice: a frozen
  contract can encode a wrong expectation, and Rig will hold the job to it.
- **Outcome.** Accepted, state `verified`. The accepted outcome records
  `baseline: red`, exit code 1, for the edge-case criterion. The original
  counterexample script now reports nothing failing.

## What this showed about the features

- The pre-admission baseline, the measurement tool, probe receipts, the stretch
  line in the brief and the refusal of an already-passing check all behaved as
  documented on real work.
- The invariant hunt paid for itself immediately: three real defects in one
  small pure function.
- Preparing a task with a probe took two tool calls more than without one. For
  the optimization task the probe was cheap to write and made the central claim
  checkable; for the invariant task there was nothing worth probing.
- A parent can still get a job accepted on a weak contract. Nothing here checks
  that a threshold is meaningful or that a benchmark measures what its
  description says.

## Still unmeasured

- Any effect on worker quality, time or tokens. No worker ran.
- Independent review and final verification inside the new recipes.
- The preparation pilot in `docs/preparation-pilot.md` remains not run.
- How often red-then-green refuses a contract in practice. A refusal happens
  before any reservation or job directory exists; `.rig/baseline-refusals.jsonl`
  (`rig job refusals`) was added afterwards to record each one, but it has no
  real usage behind it yet.
