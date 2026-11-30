# Phase 6: Ambitious recipes

Priority P2, 1.5 to 2 days, depends on phases 2, 3 and 4. Status: completed 2026-11-30; see the progress notes in `plan.md` for deviations.

## Objective

Add three recipes whose goals are ambitious and whose acceptance is mechanical.
Each one is a template plus preview-time rules that refuse a workflow lacking
the evidence that makes the goal safe.

## Recipes

| Recipe | Stages | Preview refuses unless |
|--------|--------|------------------------|
| `optimize` | implement, independent review, final verify | the `implement` contract has at least one `measurement` criterion and one `check` criterion (the regression suite) |
| `prune` | implement, final verify | the `implement` contract has a `measurement` criterion with `direction: lower` and a `check` criterion |
| `invariant-hunt` | research (read-only, lists invariants), implement (tests), final verify | the `implement` contract has a `check` criterion and a `review_assertion` for reported counterexamples |

Notes on behavior:

- `optimize` and `prune` are the direct uses of phases 3 and 4: the worker is
  given the stretch target, and acceptance uses the threshold plus the suite.
- `prune` measures with a `stdout_json` command chosen by the parent, such as a
  line or file count over the scoped paths. Rig does not pick the metric.
- `invariant-hunt` writes one test per invariant that holds. An invariant that
  does not hold is reported as a counterexample: a failing reproduction stored
  under the job's `evidence/`, not added to the suite, and covered by the review
  assertion. No formal proof is claimed.
- The existing rule that a research stage cannot read files its writer will edit
  still applies. `invariant-hunt` satisfies it because its writer only creates
  new test files.

## Files

- Create `templates/workflows/optimize.v1.json`, `prune.v1.json`,
  `invariant-hunt.v1.json`.
- Modify `scripts/workflow_recipes.py`: `NAMES`, and a per-recipe
  required-evidence rule evaluated in `preview()`.
- Modify `scripts/preparation_inputs.py`: `recipe` enum.
- Modify the installer manifest that ships templates, covered by
  `tests/test_workflow_recipe_install.py`.
- Modify `docs/workflow-recipes.md`, `README.md` (recipe list),
  `docs/agent-protocol.md` (then regenerate).
- Extend `tests/test_workflow_recipes.py` and
  `tests/test_workflow_acceptance_contracts.py`.

## Steps

1. Templates and catalog entries for `optimize` and `prune`.
2. Required-evidence rules in `preview()` with clear refusal messages.
3. `invariant-hunt` template and its counterexample evidence convention.
4. Documentation, one worked parameter file per recipe under `docs/examples/`.

## Success criteria

- `rig workflow recipe list` shows six recipes and each new one previews from
  its documented example.
- Previewing `optimize` without a measurement criterion fails with a message
  naming the missing evidence type.
- Existing recipes produce byte-identical previews.

## Follow-up, not in the first release: `bug-to-property`

Stages would be research (read-only, git history), implement (new test files
only) and final verify, with preview refusing unless every `check` criterion on
`implement` declares a historical baseline.

A property test for an old bug is only meaningful if it fails on the commit
before the fix. Phase 2 baselines run on the admitted snapshot, where the bug is
already fixed, so this recipe needs one extension to the criterion:

```json
"expect_fail_before": {"ref": "<full commit SHA before the fix>", "overlay": ["tests/test_prop_save.py"]}
```

Rig creates a temporary detached worktree at `ref`, copies the overlay files
from the post-work tree into it, runs the check there, records a baseline with
the ref and overlay hashes, and removes the worktree. Because the overlay comes
from the finished work, this baseline runs after execution stops, through
`rig_job_check` with a `--baseline` option, not at admission. Acceptance
requires it to be red.

This is deferred because historical worktrees are the riskiest piece of the
design. Revisit it after red-then-green checks have been used on real work.
