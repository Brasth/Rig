# Preparation pilot: smoke run with one task

Status: 2026-11-30. One task was run in cohorts A, B and C with a real Claude
worker to prove the pilot procedure works end to end. The verdict is
`insufficient-evidence`, as expected for one pair against a minimum of ten. The
statement in `docs/preparation-pilot.md` that benefits are unmeasured stands.

## What was actually run

- **Three real worker runs.** Each cohort launched a wrapper worker through
  `rig_job_launch`: Claude Code with `claude-haiku-4-5-20251001` at low effort,
  the profile `rig_session` picked for a low/low/low assessment.
- **Not the everyday pair.** Only the Claude CLI was installed. A Claude parent
  excludes the Claude worker, so the parent was a script calling the parent MCP
  tools with `RIG_PARENT=codex` forced. Parent timings therefore describe that
  script, not a real parent agent.
- **In a scratch clone.** Rig was initialized only in a temporary clone at commit
  `dd03257`; the working repository was not initialized or enabled. The pilot
  flag was turned on only there, for cohort C.

## The task

`tests/benchmark_contract_normalize.py` crashed with a traceback for
`--rounds 0` and `--calls 0`. The task was to reject values below 1 for
`--criteria`, `--rounds` and `--calls` with an argparse usage error. All cohorts
used the same check, declared with `expect_fail_before: true`: the values 0 and
-1 for each option exit 2 without a traceback, and a valid run still prints JSON.
The check failed on the admitted content in every cohort, so admission was not
refused.

Cohort A used a hand-written brief. Cohorts B and C ran `rig_task_probe` on two
findings (both probes passed), then `rig_task_prepare`, and launched the returned
brief, contract and preparation unchanged. The file was restored between cohorts.

## Results

| Cohort | Job | Outcome | First pass | Total | Worker | Worker tokens (input / output / cached input) |
|--------|-----|---------|-----------|-------|--------|-----------------------------------------------|
| A | `pilot-a1-argval` | accepted | yes | 90.9 s | 70 s | 122 / 3,529 / 267,107 |
| B | `pilot-b1-argval` | accepted | yes | 44.5 s | 28 s | 74 / 2,360 / 161,497 |
| C | `pilot-c1-argval` | accepted | yes | 40.1 s | 34 s | 82 / 2,904 / 188,498 |

`rig pilot evaluate` recognized all three runs as valid members of their cohorts
and returned `insufficient-evidence` for B vs A, C vs B and C vs A (1 comparable
pair each, 10 required). It reported no deltas, which is correct.

The times above are single observations and are not evidence of anything.
Cohort A ran first, the parent was a script, and one run cannot separate the
brief from ordinary variation.

## What the smoke run showed about running the full pilot

1. **Cohort C did nothing on this task.** The pick was already the lowest
   effort, so the recorded decision was `pilot=on baseline=low requested=low
   effective=low reason=unchanged`. A full pilot needs tasks assessed at the
   standard tier, and `supported_efforts` declared for that exact model in
   `.rig/routing.json`; otherwise C is identical to B and the C vs B comparison
   measures nothing.
2. **Worker token totals stay unknown for Claude workers.** The worker reports
   `input`, `output` and `cached_input` but no `total`, and the pilot compares
   `total` only, so `worker_tokens_total` was unknown in all three runs. Token
   deltas would be missing from a Claude-only pilot.
3. **A parent that exits loses its launch.** The first cohort A attempt
   (`pilot-a-argval`) was released as "unlaunched owner process stopped" because
   the one-shot script exited before the wrapper claimed the reservation. No
   worker started. The parent process must stay alive across launch.
4. **`rig_job_wait` straight after `rig_job_launch` returns an error.** In all
   three cohorts the first wait found the job still `reserved` and returned the
   reconciliation text as an error; a second wait behaved normally. A real
   parent following "one blocking wait" would see an error on a healthy job.
5. **Every child Rig call asked for permission.** The Claude worker asked the
   parent to allow `rig_job_inbox`, `rig_job_doing`, `rig_job_note` and
   `rig_memory`, three to five asks per run, each answered with
   `rig_job_allow`. This adds parent round trips to every run and is part of the
   measured time.
6. **One worker committed its change.** The cohort C worker ran `git commit` in
   the clone after editing. The brief did not forbid it. Briefs for a full pilot
   should say not to commit, so every cohort leaves the same kind of result.

Items 3 to 5 were observed, not investigated; whether each is intended behaviour
is open.

## Not done

- The ten-task pilot. It needs standard-tier tasks, the effort declaration from
  item 1, and ideally the everyday parent and worker pair.
- The optional `expect_fail_before` cohort comparison from phase 7 part C.
- No default setting was changed.
