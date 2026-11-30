# Phase 4: Stretch targets

Priority P2, half a day, depends on phase 3. Status: completed 2026-11-30; see the progress notes in `plan.md` for deviations.

## Objective

Let a brief state an ambitious target next to the required floor, so the worker
aims high while acceptance stays honest. Without this, an ambitious number in a
contract only produces failed jobs.

## Design

A measurement criterion may add `stretch`, with the same shape as `threshold`:

```json
"threshold": {"kind": "ratio", "value": 3},
"stretch":   {"kind": "ratio", "value": 100}
```

- `stretch` must be at least as demanding as `threshold` in the declared
  direction; otherwise normalization rejects it.
- It never affects acceptance. The assessment reports `stretch_met` and the
  achieved value.
- The worker brief gains one rendered line per such criterion, for example:
  "Target: 100x lower `import-speed`. Required for acceptance: 3x." The line is
  produced from the contract, so the brief and the contract cannot disagree.

## Files

- Modify `scripts/acceptance_contract.py` (validation).
- Modify `scripts/verification.py` (`stretch_met` in the assessment).
- Modify `scripts/preparation_handoff.py` `render()` and the brief assembly in
  `scripts/task_preparation.py` for the target line.
- Modify `scripts/outcome_metrics.py` to record the achieved value and
  `stretch_met` if that module already records per-job outcomes; otherwise leave
  it and note the gap.
- Modify `docs/acceptance-contracts.md` and `docs/task-preparation.md`.
- Extend `tests/test_measurement_criteria.py` and
  `tests/test_preparation_handoff.py`.

## Success criteria

- A job that meets the threshold but not the stretch can be accepted and shows
  `stretch_met: false`.
- A stretch weaker than its threshold is rejected at normalization.
- The prepared brief contains the target line and its fingerprint changes when
  the stretch value changes.
