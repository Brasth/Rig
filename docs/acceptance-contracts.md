# Acceptance contracts

An optional acceptance contract states the required result **before work starts**.
It extends Rig's admission, required-check execution, scoped change evidence and
parent acceptance. Worker `ok` is still execution success, not acceptance.

## Version 1

Pass `acceptance_contract` to `rig_job_start` or `rig_job_launch`. The native CLI
uses `rig job start --acceptance-contract contract.json` with its normal scope,
executor and ownership options. No contract is added to old jobs automatically;
jobs without one retain the existing requirements/manual-criteria behavior.
Workflow nodes may explicitly include their own `acceptance_contract`; contracts are never silently inherited. The workflow normalizer validates each named node scope, includes the contract in its spec hash, and forwards it unchanged to fresh job admission. See [workflow recipes](workflow-recipes.md) for explicit stage mappings and examples.

```json
{
  "schema_version": 1,
  "contract_id": "fix-save-button",
  "revision": 1,
  "criteria": [
    {
      "id": "save-tests",
      "description": "The save regression test passes",
      "scope": ["app.py", "tests/test_save.py"],
      "evidence_type": "check",
      "verifier_role": "parent",
      "check": {
        "id": "save-tests",
        "argv": ["python3", "-m", "unittest", "discover", "-s", "tests", "-p", "test_save.py"],
        "cwd": "."
      }
    },
    {
      "id": "save-reviewed",
      "description": "Review the save flow and report remaining limitations",
      "scope": ["app.py"],
      "evidence_type": "review_assertion",
      "verifier_role": "parent",
      "artifact_kind": "review-note"
    }
  ]
}
```

Every criterion is required. IDs must be unique simple names. There are at most
64 criteria, each description at most 2,048 characters; the normalized contract
is at most 256 KiB. Criterion scopes are concrete repository-relative source
files within the admitted job's scope, not globs, directories, `.git`, `.rig` or
paths outside the repository. Scope does not grant permission to access a file.
Checks specify exact argv and cwd; a shared check ID must use identical values.
Unsupported fields, versions, kinds or malformed data are rejected.

At admission, Rig freezes the normalized contract and its SHA-256 fingerprint in
the reservation, then writes `acceptance-contract.json` and projects the existing
`requirements.json` before activation. The binding is:

- `job_id`, `reservation_id`, `attempt_id`
- `contract_fingerprint`, `contract_id`, `revision`
- The existing full admitted-scope content `snapshot_id` for each check, assertion
  and acceptance; a criterion's smaller scope does not weaken that binding

Changing descriptions, scopes, checks, evidence kinds or revision changes the
fingerprint. There is no in-place rewrite API: create a fresh admitted attempt
with the revised contract and rerun checks/reviews. A new attempt cannot reuse
old acceptance or check records. Existing requirements cannot be removed,
redefined or appended for a contracted attempt. Re-submitting the identical
projected requirements is allowed. Fingerprints are drift detection, not
signatures or an OS security boundary against another process under the same
user account.

## Checks and review assertions

1. Start or launch with the complete contract, then do the admitted work
2. Confirm execution stopped through the existing authenticated finish flow
3. Run every `rig_job_check` using its exact declared ID, argv and cwd, and
   `rig_job_measure` for every measurement criterion
4. Record each deliberate review assertion with `rig_job_criterion`
5. Inspect `rig_job_show`, then call the existing `rig_job_accept` against the
   current content snapshot and explain the outcome

A check criterion is computed only from actual parent-authorized check execution,
including its exit code, unchanged before/after snapshots, preserved output and
current contract binding. A text claim cannot pass a check criterion.

A review assertion is explicitly labeled `parent_assertion`, with the recording
parent's owner session/CLI and the declared verifier role. It is not an objective
check result or proof of human review. A screenshot, file, model statement or
successful worker exit never records or accepts an assertion automatically.
The parent must inspect the evidence and judge the specific criterion.

`rig_job_criterion` takes normal job ownership credentials and these fields:

```json
{
  "id": "writer-job",
  "criterion_id": "save-reviewed",
  "contract_fingerprint": "<current 64-character SHA-256>",
  "snapshot_id": "<current scoped-content snapshot>",
  "result": "pass",
  "rationale": "Reviewed the requested behavior and the attached local notes.",
  "evidence_refs": [
    {
      "path": "evidence/review.txt",
      "sha256": "<SHA-256 of the existing file bytes>",
      "kind": "review-note"
    }
  ]
}
```

For CLI use, save the fields above **without `id`** in an assertion JSON and run
`rig job criterion writer-job --file assertion.json` with the same reservation,
attempt and owner-session flags used for checks (`RIG_OWNER_TOKEN` carries the
token). This command records a finding; it does not create the referenced files.

Each assertion requires 1–16 explicit existing files below this job's `evidence/`
directory, each at most 16 MiB. Kind must match the criterion's `artifact_kind`.
Paths escaping that root, symlinks, hard links, non-regular files and incorrect
hashes are rejected. Artifacts are hashed locally; nothing is uploaded or fetched.
The generic artifact validator verifies the referenced file bytes, not external
URLs or arbitrary transitive references inside it. Evidence producers must copy
self-contained artifacts or provide a validator for a structured evidence kind.

Current assertions live in `criteria/<criterion-id>.json`; immutable previous
receipts remain in `criteria/history/`. Acceptance binds the complete canonical
assertion fingerprint, including its rationale and parent provenance; a changed
pointer or receipt invalidates that acceptance. Passing assertions remain pending until
explicit acceptance. A later failed assertion invalidates acceptance. Missing,
stale, changed or failed required evidence cannot be omitted by choosing a subset
of check IDs. Checks, assertions and acceptance serialize through the existing
admission mutation guard and verification lock.

## Red-then-green checks

A check that passes after the work proves little if it also passed before. A
check criterion may therefore add `"expect_fail_before": true`:

```json
{
  "id": "save-tests",
  "description": "The save regression test passes",
  "scope": ["app.py", "tests/test_save.py"],
  "evidence_type": "check",
  "verifier_role": "parent",
  "expect_fail_before": true,
  "check": {"id": "save-tests", "argv": ["python3", "-m", "unittest", "tests.test_save"], "cwd": "."}
}
```

`rig_job_start` and `rig_job_launch` then run that exact check once on the
content about to be admitted, before the job is activated or any worker is
started. The run is the baseline. It happens before the admission lock is
taken, so a slow test suite does not block other admissions; the result is
attached to the new attempt only if the scoped files are still unchanged, and
otherwise admission is refused so you can start again.

- **Red** (a nonzero exit other than 126 or 127, scoped files unchanged):
  admission continues. The record is kept in the job's `baselines/` directory
  with its exit code, output, content snapshot and contract binding.
- **Already passing** (exit 0): admission is refused with
  `baseline check already passes: <check id>`. Nothing is reserved. Declare a
  check that fails before the change, or remove the option.
- **Inconclusive** (the command could not start, exit 126 or 127, it ran longer
  than ten minutes, or it changed a scoped file): admission is refused, because
  a command that never ran is not a failing test.

Acceptance and `verification.assessment(refresh=True)` both require the red
baseline for this attempt and contract in addition to the passing post-work
check. A missing or changed baseline record or output blocks acceptance and
downgrades an earlier one. The accepted criterion outcome carries
`baseline: "red"` with the baseline exit code and snapshot. A baseline is never
a check result and cannot satisfy `rig_job_check`.

Limits:

- The check must be runnable before the work. If the failing test does not
  exist yet, the parent or an earlier accepted workflow stage adds it first; a
  worker cannot be asked to write the test that proves its own baseline.
- The option is valid only on `check` criteria with `verifier_role: "parent"`,
  and only as `true`. It is part of the fingerprint; contracts without it keep
  their existing fingerprints.
- When criteria share a check ID, one baseline is run if any of them sets the
  option.
- A workflow node's baseline runs when that node is admitted, not when the
  workflow is created.
- Every fresh attempt runs its own baseline, including a continuation of
  earlier work. If the earlier attempt already made the check pass, the new
  attempt is refused; drop the option from that attempt's contract.
- Jobs that run in the container sandbox are refused for now, because the
  baseline would have to run in a container that does not exist before
  activation.
- A red baseline can be red for the wrong reason, such as a flaky test. Read the
  preserved output before relying on it. Like fingerprints, the record detects
  drift; it is not a signature.

### Refused admissions are logged

A refused baseline leaves no reservation and no job directory, so the refusal is
appended to `.rig/baseline-refusals.jsonl`: when it happened, the kind
(`already_passes`, `inconclusive`, `content_changed`, `measurement_unusable`,
`sandbox_unsupported` or `sandbox_error`), the check or measure ID, the message,
the exit code where there is one, and the contract's ID and fingerprint.

```bash
rig job refusals
```

```bash
rig job refusals --json --limit 50
```

The command is read-only and prints the total, a count per kind and the most
recent entries. The count of `already_passes` is the number of contracts whose
check would have been accepted without proving anything. The log is local,
keeps the newer half once it passes 512 KiB, and is best effort: a problem
writing it never changes the outcome of an admission. It records refusals only;
an admitted job is described by its own `baselines/` and `measurements/`.

## Measurement criteria

A goal such as "make this faster" or "delete code" is accepted on an observed
before/after difference. A criterion with `evidence_type: "measurement"`
declares an exact command that yields one number per run:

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
    "metric": {"source": "stdout_json", "key": "ms"},
    "direction": "lower",
    "threshold": {"kind": "ratio", "value": 3}
  }
}
```

- `metric.source` is `stdout_json` with a `key` (the command prints one JSON
  object holding a finite number under that key) or `wall_time_ms` (Rig times
  each run). `stdout_json` covers line counts, bundle sizes and purpose-built
  benchmarks, and is the better choice wherever timing would be noisy.
- `runs` is 1 to 30. Every run must exit 0 and leave the scoped files unchanged.
- `direction` says whether `lower` or `higher` is better.
- `threshold.kind` `ratio` is how many times better the after-median must be
  than the before-median. A value below 1 bounds a regression instead: `0.9`
  with `lower` allows the result to be up to about 11% worse. `absolute` is a
  bound on the after-median alone.

### Stretch targets

A measure may add `stretch` next to `threshold`, so the worker aims high while
acceptance stays on the floor:

```json
"threshold": {"kind": "ratio", "value": 3},
"stretch":   {"kind": "ratio", "value": 100}
```

- `stretch` uses the same `kind` as `threshold` and must be at least as
  demanding in the declared direction; a weaker one is rejected.
- It never affects acceptance. The evaluation and the accepted outcome report
  `stretch_met` and `stretch_target` beside the achieved value.
- A prepared brief states both numbers on one line, generated from the
  contract: "Target: at least 100x lower than before the work. Required for
  acceptance: ...". Changing the stretch changes the brief and the fingerprint.
- Contracts without `stretch` keep their fingerprints.

How it runs:

1. **Before.** `rig_job_start` and `rig_job_launch` sample the command on the
   content about to be admitted, through the same pre-admission step as
   [red-then-green checks](#red-then-green-checks) and outside the admission
   lock. If any run fails, times out or prints an unusable value, admission is
   refused and nothing is reserved. The samples are stored in the job's
   `measurements/<id>.before.json`.
2. **After.** Once execution is confirmed stopped, the parent calls
   `rig_job_measure` with the measure ID and the usual ownership credentials
   (CLI: `rig job measure JOB --name ID` with the reservation, attempt and
   owner-session flags). It samples the same command on the finished work,
   stores `measurements/<id>.after.json` and returns the samples and the
   evaluation. It does not accept the work.
3. **Acceptance.** `rig_job_accept` requires both records for this attempt and
   contract, an after-record that observed the current content, and a median
   comparison that meets the threshold. A miss names the achieved value. The
   accepted outcome has provenance `computed_measurement` with both medians.

Rules worth knowing:

- The statistic is the median. The outcome sets `noisy: true` when the before
  and after sample ranges overlap, meaning a single run could not tell the two
  states apart. A noisy pass is still a pass; read it before accepting.
- Samples and medians are kept to twelve significant digits, so a ratio does
  not depend on the unit the command reports in. The verdict is decided on the
  value that is reported.
- An unchanged value has ratio 1, including at zero. A count that is zero before
  and after therefore passes a regression bound and fails any ratio above 1.
  When the worse side is zero and the better side is not, the ratio is reported
  as `unbounded` and passes.
- The latest after-measurement is the evidence. A failed re-measurement replaces
  an earlier pass.
- Editing a scoped file after measuring makes the measurement stale, exactly as
  for checks. A missing or changed record blocks acceptance and downgrades an
  earlier one.
- Nothing is estimated, and no value is carried over from another attempt.
- Measure IDs are unique within a contract. A measurement criterion takes only
  `measure`: no `check`, `artifact_kind` or `expect_fail_before`, and only
  `verifier_role: "parent"`.
- The command must already work before the job starts, because the baseline is
  taken then.
- Jobs in the container sandbox are refused for now, for the same reason as
  red-then-green checks. Both samples therefore come from the same host.
- A contract may consist only of measurement criteria. Contracts without them
  keep their existing fingerprints.

## Independent review and existing protection

`verifier_role: "independent-review"` is supported only in a **separately admitted
reviewer job** using Rig's existing protected writer-snapshot handoff and different
known actual provider. Putting it on an ordinary writer job is rejected before
work rather than creating an impossible completion condition.

Accept the writer's own contract with `next=review` to retain protection, then
admit the read-only independent reviewer with its own contract. The reviewer
still needs confirmed stopped execution, its own checks/assertions and explicit
parent acceptance. This field does not spawn reviewers, waive provider gates,
assert human approval or grant capabilities. Review unavailability remains
explicit. Contracts do not change user approvals, permissions, tool access,
worker eligibility or production/merge commitments.

## Inspection and failure behavior

`rig_job_show` lists the contract, requirements, check, assertion and acceptance
artifacts. Current accepted assessments expose the contract fingerprint, revision
and per-criterion outcomes with `computed_check` versus `parent_assertion`
provenance. Changed source, contract, assertion or referenced artifact downgrades
current acceptance; retained files are not silently released. An accepted
`next=complete` still uses the existing authenticated release path. Historical
acceptance remains an audit record, never permission for new work.
