# Phase 7: Dogfood and pilot

Priority P3, 1 day of agent work plus real-provider runs that need you.

## Objective

Use the new features on Rig itself and replace two unmeasured claims with
measured ones. `docs/preparation-pilot.md` states that no real-provider pilot
has been run.

## Part A: dogfood the recipes (agent work)

1. Run `invariant-hunt` on `scripts/acceptance_contract.py` and
   `scripts/change_evidence.py`, extending the phase 1 properties. Record any
   counterexample as an issue.
2. Run `optimize` on the test suite's slowest module, with the suite's wall
   time as the measurement and the suite itself as the check. Choose the
   threshold after taking the baseline, and set a stretch target well above it.
3. Write the outcome of each run, including failures, to
   `docs/journals/`.

## Part B: preparation pilot (optional, needs real providers)

Use the everyday parent and worker pair and low-risk tasks only.

1. Pick at least 10 low-to-medium risk tasks and run each in cohorts A, B and C
   as `docs/preparation-pilot.md` describes.
2. Run `rig pilot evaluate --file pilot.json --json`.
3. Publish the verdict (`quality-held`, `quality-regression` or
   `insufficient-evidence`) in `docs/preparation-pilot.md`, replacing the
   "unmeasured" statement only if the evidence supports it.

## Part C: measure this plan's own features

Extend the pilot schema with one optional cohort comparison: the same tasks with
and without `expect_fail_before`. The outcome of interest is how many contracts
are refused at admission because the check already passed, which is the number
of false "verified" results the feature prevents.

## Success criteria

- Each dogfood run has a journal entry with real job IDs and outcomes.
- The pilot document reports a verdict backed by at least 10 comparable pairs,
  or says plainly that evidence is still insufficient.
- No default setting is changed by this phase.
