# Phase 5: Probed findings

Priority P2, 1.5 days, depends on phase 1. Independent of phases 2 to 4. Status: completed 2026-11-30; see the progress notes in `plan.md` for deviations.

## Objective

Make `verified` on a finding mean that something was executed. Today
`rig_task_prepare` checks structure only, and a finding is "verified" because
the parent says so and points at a file.

## Design

`rig_task_prepare` keeps its documented promise that it never runs anything.
Execution moves to a separate, explicit, parent-only step.

1. A finding may carry a probe:

   ```json
   {"statement": "save() truncates on error", "status": "verified",
    "evidence": [{"path": "src/save.py", "line": 42}],
    "probe": {"argv": ["python3", "repro/truncate.py"], "cwd": ".", "expect_exit": 1}}
   ```

2. New `rig task probe --file task.json` (MCP `rig_task_probe`) runs each probe
   read-only through the sandbox provider and writes a receipt under
   `.rig/probes/`: argv, cwd, exit code, output hash, and the content hashes of
   the finding's evidence paths. It returns the same `task.json` with a
   `probe_receipt` reference on each probed finding.
3. `rig_task_prepare` validates receipts without executing: the receipt exists,
   its argv matches the probe, the exit code equals `expect_exit`, and the
   evidence files still hash the same.
4. New readiness gaps:
   - `finding-unprobed`: a finding declares a probe but has no fresh matching
     receipt.
   - `hypothesis-unverified`: a decision lists a `hypothesis` finding in a new
     optional `based_on` field. This requires an optional `id` on findings.
5. The rendered brief marks each finding as `probed`, `verified (unprobed)` or
   `hypothesis`, so the worker knows which claims were executed.

A finding without a probe behaves exactly as today.

## Files

- Modify `scripts/preparation_handoff.py`: schema (`id`, `probe`,
  `probe_receipt`, `based_on`), `readiness()`, `render()`.
- Create `scripts/task_probe.py`: runner and receipt format.
- Modify `scripts/task_preparation.py`: receipt validation only.
- Modify `scripts/mcp_tools/context_recipes.py` and `scripts/mcp_tools/schemas.py`:
  register `rig_task_probe` as parent-only.
- Modify `scripts/preparation_binding.py` if the receipt reference must be part
  of the preparation fingerprint (it should be).
- Modify `docs/task-preparation.md`, `docs/agent-protocol.md` (then regenerate).
- Add `tests/test_task_probe.py`; extend `tests/test_preparation_handoff.py`
  and `tests/test_task_preparation.py`.

## Success criteria

- `rig_task_prepare` still performs no execution; a test asserts that no
  subprocess is started.
- Editing an evidence file after probing turns the finding into a
  `finding-unprobed` gap.
- A child process (`RIG_JOB_ID` set) cannot call `rig_task_probe`.
- An existing `task.json` without probes produces a byte-identical preparation.

## Risks

- A probe is arbitrary argv chosen by the parent. It runs under the same
  sandbox and parent-only rules as `rig_job_check`, and must not get write
  access to the repository.
