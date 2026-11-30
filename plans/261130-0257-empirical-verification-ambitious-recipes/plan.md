---
title: "Empirical verification and ambitious recipes"
description: "Make Rig's acceptance evidence prove a change did something (red-then-green, measured deltas, probed findings), then add recipes for ambitious goals on top."
status: in-progress
priority: P2
effort: 8-11d
branch: feature/happy-shannon-yx8t7a
tags: [feature, backend, experimental]
blockedBy: []
blocks: []
created: 2026-11-30
---

# Empirical verification and ambitious recipes

## Overview

Rig already separates "worker finished" from "parent verified", but a check
criterion only proves that a command exits 0 after the work. This plan makes the
evidence stronger in three ways (a check that was red before, a number that
moved, a finding that was probed), lets a brief carry an ambitious target next to
its required floor, and then adds three recipes that are only safe once that
evidence exists.

The source is a pair of posts arguing that prompts should be ambitious ("make
this 100x faster", "turn every fixed bug into a property test") and empirical
("prove empirically"). The design choice here is that the harness enforces the
evidence; no magic words are added to worker briefs.

## Phases

| # | Phase | Effort | Depends on | Status |
|---|-------|--------|------------|--------|
| 1 | [Property-test safety net](phase-01-property-test-safety-net.md) | 1d | none | completed |
| 2 | [Red-then-green checks](phase-02-red-then-green-checks.md) | 2d | 1 | completed |
| 3 | [Measurement criteria](phase-03-measurement-criteria.md) | 2-3d | 2 | completed |
| 4 | [Stretch targets](phase-04-stretch-targets.md) | 0.5d | 3 | completed |
| 5 | [Probed findings](phase-05-probed-findings.md) | 1.5d | 1 | completed |
| 6 | [Ambitious recipes](phase-06-ambitious-recipes.md) | 1.5-2d | 2, 3, 4 | completed |
| 7 | [Dogfood and pilot](phase-07-dogfood-and-pilot.md) | 1d plus provider runs | 6 | partly completed |

Phase 5 touches only the preparation modules, so it can run in parallel with
phases 2 to 4. Phases 2, 3 and 4 all edit `scripts/acceptance_contract.py` and
`scripts/verification.py` and must run in sequence.

## Facts this plan relies on

These were read from the code on 2026-11-30, not assumed.

- `scripts/acceptance_contract.py` `normalize()` rejects unknown fields and
  accepts only `check` and `review_assertion` evidence types. The fingerprint is
  the SHA-256 of the normalized contract.
- `scripts/verification.py` `run_check()` requires the check to equal the
  manifest row `{"id", "argv", "cwd"}` exactly, so new per-check options cannot
  live inside the `check` object without changing that comparison.
- `rig_task_prepare` is documented and described in its MCP schema as never
  running checks. Probes therefore need their own tool.
- `pyproject.toml` has `dependencies = []` and `CONTRIBUTING.md` says the tests
  use only the standard library with no `pip install`. Property tests must be
  written with seeded `random`, not a third-party library.
- Recipes are a closed list: `NAMES` in `scripts/workflow_recipes.py`, one JSON
  template each in `templates/workflows/`, and the `recipe` enum in
  `scripts/preparation_inputs.py`.
- Agent guidance is generated: edit `docs/agent-protocol.md`, then run
  `python3 scripts/generate_protocol.py`.

## Cross-cutting rules

- Every new contract field is optional and is omitted from the normalized
  contract when absent, so existing contracts keep their fingerprints. A test in
  phase 1 pins this.
- Nothing new is inferred, estimated or auto-accepted. Baselines and
  measurements are real executions through the existing sandbox provider, and
  the parent still calls `rig_job_accept`.
- Each phase ends with `python3 tests/run_tests.py` green and
  `python3 scripts/generate_protocol.py --check` clean.
- Mixed-version runtimes stay unsupported; an older runtime reading a contract
  with a new field fails closed on "unsupported fields", which is the wanted
  behavior.

## Non-goals

- No change to routing, permissions, worker eligibility or cancellation.
- No statistical significance testing; measurements report samples and a
  median, and flag overlap as noisy.
- No automatic generation of contracts or thresholds by Rig.

## Decisions (2026-11-30)

1. Contracts using the new fields stay at `schema_version: 1`. Older runtimes
   already fail closed on unknown fields.
2. A red-then-green baseline that already passes refuses admission, naming the
   check, so no worker run is spent on a contract that cannot be proven.
3. `bug-to-property` and the historical-worktree baseline it needs are out of
   the first release; see the follow-up section of phase 6.
4. The pilot in phase 7 uses the everyday parent and worker pair, the minimum
   of 10 tasks across three cohorts, low-risk tasks only, and is optional until
   phases 1 to 3 have landed.

Phases 1 and 2 are the first deliverable.

## Progress

- Phase 1 is implemented. Its property tests found two defects in
  `change_evidence.normalize_files`, both fixed with regression tests: an
  over-long file name raised an uncaught `OSError`, and a scope such as
  `missing/..` was accepted as a file.

- Phase 2 is implemented. It differs from the phase file in two ways: the
  baseline check runs before the admission lock is taken and is attached under
  the lock only if the scoped files are unchanged (both start paths hold the
  global admission lock during setup), and jobs in the container sandbox are
  refused when they use the option. Phase 3 should reuse `baseline_checks.prepare`
  and `bind` for the before-measurement.

- Phase 3 is implemented. Deviations from the phase file: measurements are not
  added to `requirements.json` (they live only in the contract and the job's
  `measurements/` directory, so existing manifests are untouched); a ratio
  below 1 is allowed as a regression bound; the latest after-sample is the
  evidence, so a failed re-measurement replaces an earlier pass; container
  sandbox jobs are refused as in phase 2, which makes "same provider" hold by
  construction.
- Phase 4 is implemented. `stretch` must use the same kind as `threshold`.
  `scripts/outcome_metrics.py` records latency and first-pass data, not
  per-criterion values, so it was left alone; `stretch_met` is stored in the
  accepted criterion outcome in `verification.json`.
- `docs/agent-protocol.md` has paragraphs pinned literally by
  `tests/fixtures/protocol-migration.json`. Add new guidance as new sentences;
  do not edit the pinned lines.

- Phase 5 is implemented. Deviations: a stale or missing receipt is a hard
  refusal at prepare and at launch, not a readiness gap, because launch only
  requires `ready`; probes are not sandboxed (Rig refuses one that changes the
  finding's evidence files and documents that probes must be read-only);
  `rig_task_probe` validates the whole draft with the same normalizer as
  `rig_task_prepare`.
- Phase 6 is implemented with `optimize`, `prune` and `invariant-hunt`. The
  required-evidence rule lives in `workflow_recipes.REQUIRED_EVIDENCE`, not in
  the template files, whose field set is closed. `rig task prepare` reports
  missing recipe evidence as an unresolved item instead of failing.

- Phase 7, part A (dogfood) was done as parent-only jobs in a scratch clone:
  an `optimize`-style task, an `invariant-hunt`-style task and a red-then-green
  fix. See `docs/journals/261130-empirical-verification-dogfood.md`. The
  recipes were previewed but no workflow was advanced, because no worker was
  available. `prune` was not exercised.
- Phase 7, part B (preparation pilot) was not run: it needs real providers.
- Phase 7, part C is partly built. Refused admissions are now logged to
  `.rig/baseline-refusals.jsonl` and listed by `rig job refusals`, because a
  refusal leaves no reservation or job directory. The pilot schema was not
  extended to compare cohorts on that count.

## Unresolved questions

1. What budget and which providers should the phase 7 pilot use, and should the dogfood tasks be repeated with real workers?
