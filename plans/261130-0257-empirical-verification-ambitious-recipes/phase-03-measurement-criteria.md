# Phase 3: Measurement criteria

Priority P1, 2 to 3 days, depends on phase 2. Status: completed 2026-11-30; see the progress notes in `plan.md` for deviations.

## Objective

Add a third evidence type so that a goal such as "make this faster" or "delete
code" is accepted on a measured before/after difference instead of a review
note.

## Design

```json
{
  "id": "import-speed",
  "description": "Cold import is at least three times faster",
  "scope": ["src/loader.py"],
  "evidence_type": "measurement",
  "verifier_role": "parent",
  "measure": {
    "id": "import-speed",
    "argv": ["python3", "bench/import_time.py"],
    "cwd": ".",
    "runs": 7,
    "metric": {"source": "wall_time_ms"},
    "direction": "lower",
    "threshold": {"kind": "ratio", "value": 3}
  }
}
```

- `metric.source` is `wall_time_ms` (Rig times the process) or `stdout_json`
  with a `key`, where the command prints one JSON object containing a finite
  number. The second form covers line counts, bundle sizes and benchmark output.
- `runs` is 1 to 30. Every run must exit 0, otherwise the measurement fails.
- The baseline is taken at admission on the admitted snapshot, reusing the
  phase 2 baseline hook. The after-measurement is run by the parent with a new
  `rig_job_measure` tool (CLI `rig job measure`) once execution is confirmed
  stopped, and binds to the current snapshot like a check.
- The statistic is the median. `ratio` compares medians in the declared
  direction; `absolute` compares the after-median to a fixed value.
- The record keeps every sample, the median, minimum and maximum, and sets
  `noisy: true` when the before and after ranges overlap. A noisy pass is still
  a pass but is shown to the parent before acceptance.
- Before and after must come from the same sandbox provider and container
  identity. A mismatch makes the measurement stale, because numbers from
  different machines are not comparable.
- No value is ever estimated or carried over from another attempt.

## Files

- Modify `scripts/acceptance_contract.py`: validate `measure`, add it to
  `requirements()` under a new `measurements` key.
- Modify `scripts/verification.py`: `run_measurement()`, manifest handling for
  `measurements`, `_required_passes`, `assessment()` with provenance
  `computed_measurement`.
- Modify `scripts/mcp_tools/schemas.py` and `scripts/mcp_tools/jobs.py`: add
  `rig_job_measure` with the same ownership arguments as `rig_job_check`.
- Modify `scripts/harness.py` or the CLI dispatcher that owns `rig job check` to
  add `rig job measure`.
- Modify `scripts/job_evidence_view.py`, `scripts/preparation_inputs.py`
  (`measurements[]` in `task.json`) and `scripts/task_preparation.py`.
- Modify `docs/acceptance-contracts.md`, `docs/task-preparation.md`,
  `docs/agent-protocol.md` (then regenerate).
- Add `tests/test_measurement_criteria.py`; extend the phase 1 generator.

## Steps

1. Schema, normalization and fingerprint tests.
2. Sampling runner with a fake-clock seam so tests do not depend on real time.
3. Baseline at admission and `rig_job_measure` afterwards.
4. Threshold evaluation, noise flag and staleness rules.
5. Tool, CLI, evidence view, preparation projection.
6. Documentation and protocol regeneration.

## Success criteria

- A job whose after-median misses the threshold cannot be accepted, and the
  assessment names the achieved value.
- Changing a scoped file after measuring makes the measurement stale.
- `stdout_json` rejects non-JSON output, a missing key, and non-finite numbers.
- Tests are deterministic and add no real sleeps.

## Risks

- Wall-time on a shared machine is noisy. The plan reports noise instead of
  hiding it and recommends `stdout_json` from a purpose-built benchmark.
- Admission becomes slower by `runs` executions per measurement criterion.
