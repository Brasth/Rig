# Phase 2: Red-then-green checks

Priority P1, 2 days, depends on phase 1. Status: completed 2026-11-30; see the progress note in `plan.md` for the two deviations from this design.

## Objective

Let a check criterion declare that it must fail on the admitted snapshot before
the work and pass after it. This closes the largest gap in today's evidence: a
check that would have passed anyway.

## Design

The option sits on the criterion, not inside `check`, because `run_check()`
compares the check to the manifest row exactly and shared check IDs must stay
identical.

```json
{
  "id": "save-tests",
  "evidence_type": "check",
  "expect_fail_before": true,
  "check": {"id": "save-tests", "argv": ["python3", "-m", "unittest", "tests.test_save"], "cwd": "."}
}
```

- The baseline run happens during `rig_job_start` / `rig_job_launch`, after the
  contract is frozen and before the worker is activated, on the admitted
  snapshot and through the same sandbox provider as ordinary checks.
- The record is written under the job's `checks/` with `phase: "baseline"`, the
  contract binding keys, the admitted `snapshot_id`, exit code and preserved
  output.
- If the baseline exits 0, admission is refused with a message that the check
  already passes and cannot prove this work. Refusing early avoids spending a
  worker run on an unprovable contract.
- Exit codes 126 and 127, a timeout, or a sandbox error are "baseline
  inconclusive" and also refuse admission; a missing command is not a red test.
- At acceptance, `_required_passes` additionally requires, for each such
  criterion, a baseline record that is bound to this attempt and contract
  fingerprint and has a nonzero exit code.

## Limitation to document

The check must be runnable before the work. If the worker is expected to write
the failing test itself, the baseline cannot run. The supported pattern is that
the parent, or an earlier accepted workflow node, adds the failing test or a
reproduction command first. Running a check against another commit with
overlaid test files is a deferred follow-up described in phase 6.

## Files

- Modify `scripts/acceptance_contract.py`: accept `expect_fail_before` (must be
  the boolean `true` when present, only on `check` criteria, omitted from the
  normalized contract otherwise).
- Modify `scripts/verification.py`: add `run_baseline_check()` sharing the
  execution path of `run_check()`; extend `_required_passes` and `assessment()`
  to expose `baseline: red | missing | stale` per criterion.
- Modify `scripts/jobs.py` and the admission path it calls so start and launch
  run baselines before activation and roll the reservation back on refusal.
- Modify `scripts/mcp_tools/schemas.py` and `scripts/job_evidence_view.py` so
  the field is accepted and the baseline is visible in `rig_job_show`.
- Modify `scripts/preparation_inputs.py` so a `checks[]` row in `task.json` may
  carry `expect_fail_before`, and `scripts/task_preparation.py` so it is
  projected into the generated contract.
- Modify `docs/acceptance-contracts.md`, `docs/task-preparation.md`,
  `docs/agent-protocol.md` (then regenerate).
- Extend `tests/test_acceptance_contract.py`, `tests/test_task_preparation.py`
  and the phase 1 generator; add `tests/test_baseline_checks.py`.

## Steps

1. Normalizer field plus tests, including the golden-fingerprint test.
2. `run_baseline_check()` and its record format.
3. Admission wiring with rollback on a passing or inconclusive baseline.
4. Acceptance gate and assessment output.
5. Preparation projection, schemas, evidence view.
6. Documentation and protocol regeneration.

## Success criteria

- A contract whose check already passes is refused before any worker starts,
  and no reservation or held files remain.
- A red baseline followed by a green post-work check can be accepted; the same
  job with the baseline record deleted or edited cannot.
- A contract without the field behaves and fingerprints exactly as before.
- A workflow node carrying the field runs its baseline at that node's
  admission, not at workflow creation.

## Risks

- A flaky test can be red at baseline by accident. The record keeps the output,
  so the parent can see why it failed; the documentation should say so.
- Baseline runs add latency to admission. Only criteria that opt in pay it.
