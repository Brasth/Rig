# Task preparation

For a large implementation, prepare one bounded brief per independently testable deliverable and use an adaptive workflow to run eligible children in parallel. The parent assigns separate file and resource ownership, defines shared interfaces, and includes a final integration verification stage. The scheduler executes the parent's graph; it does not split a broad brief automatically. See [adaptive workflows](usage.md#adaptive-workflows). An existing worker's held files remain unavailable until its execution is confirmed stopped and ownership is explicitly released.

A clear brief gives the worker the findings, decisions, files and checks it needs to begin. Normally your parent agent prepares this for you. Try:

> "Prepare a brief with the relevant findings, decisions, files and checks, then implement the save fix."

The parent reads the code; `rig_task_prepare` only assembles the selected inputs. It does not launch work or run checks.

Save as `task.json` after adapting paths, checks and evidence to your project (illustrative example):

```json
{
  "task": "Fix save handler to be atomic",
  "files": ["src/save.py", "tests/test_save.py"],
  "checks": [{"id": "tests", "argv": ["python3", "-m", "unittest", "discover", "-s", "tests", "-p", "test_save.py"], "cwd": "."}],
  "findings": [
    {"statement": "save() truncates on error, leaving partial files", "status": "verified",
     "evidence": [{"path": "src/save.py", "line": 42}]}
  ],
  "decisions": [{"choice": "Write to temp file, then rename", "reason": "Atomic on POSIX"}],
  "changes": [
    {"path": "src/save.py", "change": "Use atomic write pattern"},
    {"path": "tests/test_save.py", "change": "Add interrupted-write test"}
  ],
  "reading_order": [
    {"path": "src/save.py", "reason": "Entrypoint"},
    {"path": "tests/test_save.py", "reason": "Existing test structure"}
  ],
  "unknowns": [],
  "remaining_work": "low"
}
```

MCP `rig_task_prepare` takes `repo` and `selection` with the same JSON. Supported recipes: `bugfix`, `research-implement`, `ui-validation`, `optimize`, `prune`, `invariant-hunt`. The last three stay unresolved until the draft carries the [evidence they require](workflow-recipes.md#ambitious-recipes).

## How it works

The tool validates the input structure (it does not prove the facts), then produces:

- **Brief** ready to show the worker (Goal, Findings, Decisions, Changes)
- **Acceptance contract** with checks to run after work
- **Preparation object** (fingerprinted, inert) to track the task

Fields (most optional):

| Field | Notes |
|-------|-------|
| `task` | Required; what to do |
| `files` | Writer files needed for executable work; helpful in draft |
| `findings` | Optional. `verified` requires evidence (path, optional line); `hypothesis` allowed without evidence; tool does not validate factual truth. A finding may add `id`, and a `probe` to show the claim was executed (see [probed findings](#probed-findings)) |
| `decisions` | Optional. Explicit choices made; `[]` means no decision needed; omitting signals readiness gap. `based_on` may list the finding ids a decision depends on |
| `changes` | Intended change per declared writer file, new or existing; `execution_ready` requires one for every writer |
| `reading_order` | Entrypoints and patterns; execution_ready requires every existing writer file listed here with reason |
| `checks` | Tests/validations to run after work. A check may add `"expect_fail_before": true`, which makes admission run it first and refuse a check that already passes (see [red-then-green checks](acceptance-contracts.md#red-then-green-checks)); OR use `manual_criteria` for parent-review (recorded evidence required, no auto-approval) |
| `measurements` | Optional. Exact commands whose number must improve: the `measure` fields of a [measurement criterion](acceptance-contracts.md#measurement-criteria) plus an optional `description`. Each becomes a measurement criterion and one line of the brief's Acceptance section. Add `stretch` to give the worker an ambitious target beside the required threshold; it is reported but never required |
| `unknowns` | `[]` means none remain; omission means not stated; otherwise list the unresolved questions |
| `remaining_work` | `"low"` \| `"medium"` \| `"high"` — work estimate after findings |

**ready** = required draft inputs present. **execution_ready** additionally needs: change for every writer file, reading entry for every existing writer, explicit decisions (or `[]`), unknowns explicitly `[]`, checks or manual_criteria. `readiness_gaps` lists missing items. Stale files, new files, edited brief, changed scope/contract → re-prepare & re-pick.

## Probed findings

`rig_task_prepare` checks structure, not truth: a finding is `verified` because
the parent says so. A probe lets it mean that something was executed.

```json
{"id": "truncates", "statement": "save() truncates on error", "status": "verified",
 "evidence": [{"path": "src/save.py", "line": 42}],
 "probe": {"argv": ["python3", "repro/truncate.py"], "cwd": ".", "expect_exit": 1}}
```

1. Run the probes. `rig task probe --file task.json --json` (MCP
   `rig_task_probe`, parent-only) executes each probe's exact argv and compares
   the exit status with `expect_exit` (default 0). For each probe that matches
   it stores a receipt under `.rig/probes/` and returns the draft with
   `probe_receipt` set on that finding. The CLI exits 1 if any probe failed.
2. Prepare with the returned draft. `rig_task_prepare` still executes nothing;
   it only checks each receipt.

What a receipt binds: the probe (argv, cwd, expected exit), the observed exit
status and the bytes of the finding's evidence files. If the probe is edited,
the receipt is changed or removed, or an evidence file changes, preparation is
refused as stale until the probe is run again. A preparation made while a
receipt was fresh is also refused at launch once it is not.

In the brief each finding reads `[verified, probed]`, `[verified, probe not
run]`, `[verified]` or `[hypothesis - validate before relying on it]`, so the
worker knows which claims were executed.

Two readiness gaps follow from this:

- `finding-unprobed`: a finding declares a probe that has not been run.
- `hypothesis-unverified`: a decision's `based_on` names a finding that is
  still a hypothesis.

Limits:

- Probes must be read-only. Rig runs them in the repository as the parent and
  refuses a probe that changes one of the finding's evidence files; it does not
  sandbox them. Projects configured for the container sandbox are refused.
- A probe that fails leaves the finding exactly as written. Rig never upgrades
  a hypothesis to verified; that remains the parent's judgment.
- A probe has two minutes. `probe_receipt` is valid only on a `verified`
  finding that declares the probe.
- Receipts are local to the repository's `.rig/` directory and detect drift;
  they are not signatures.
- Drafts without these fields behave and fingerprint exactly as before.

## Using the preparation

The returned **preparation object** is a fingerprinted record: inert (no access granted) and tied to exact source state.

```bash
rig task prepare --file task.json --json > prepared.json
rig pick implement --preparation prepared.json --json
```

Those commands do NOT launch work. The parent then calls MCP `rig_job_launch` or `rig_job_start` with exact returned brief, files, acceptance_contract, preparation, plus selected worker/model/effort/routing. Source runtime must support policy v3; re-pick after update/config change, full parent/MCP restart after runtime update.

Stale files (edited/new after preparation), edited brief, different scope/contract, or tampered object requires re-prepare & re-pick.

## Readiness gaps

Check `readiness_gaps` in the output:

- `draft-not-ready`, `change-missing`, `entrypoint-missing`, `decisions-missing`, `unknowns-missing`, `unknowns-open`, `acceptance-missing`, `finding-unprobed`, `hypothesis-unverified`

Fill gaps, re-run `rig task prepare`, then `rig pick` with the new preparation.

**Manual criteria:** For parent-review tasks (design, security), use `manual_criteria` array instead of `checks`. Each criterion becomes a parent review assertion; a `parent-review` evidence artifact must be recorded before acceptance (no automatic approval).

**Limits:** task.json ≤32 KiB, evidence/reading files ≤16 MiB each (separate [context limits](context-packages.md#bounds-and-screening) apply). Paths must be repo-relative (no absolute, URLs, `..`, or symlinks).
