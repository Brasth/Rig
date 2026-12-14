---
name: rig
description: >
  Check Rig worker jobs: which agent is running, what task it is doing, status, and logs.
  Use when the user asks about child agents, job status, what a worker is doing, live logs,
  or types /rig.
user-invocable: true
argument-hint: "[job-id]"
---

# Rig jobs

Show the user which Rig worker is running, the task, status, and a readable log. Do not guess. Use MCP.

Orchestration, launch, wait, accept, routing, and queue drain are **not** repeated here. Before any of that, read `.agents/skills/delegate-harness/SKILL.md` and every reference its bootstrap requires for the action.

## MCP for inspection (this command)

Do not shell `rig` for jobs, log, or message when MCP is listed.

- Board: `rig_session` (compact) or `rig_jobs` / `rig_job_show` / `rig_job_log`
- Steer a live child: `rig_job_message` (child pulls `rig_job_inbox` once per turn; inbox is not ASK)
- Child permission prompts: `rig_job_allow` / `rig_job_deny` — never kill or replace a job because the child asked

Human watch only: `rig tui` / `/rig` in another pane (not inside this session).

Bash fallback if MCP is **missing**:

```bash
rig session --role stay --case "show job status" --compact --terminal-limit 10 --json
rig jobs
rig job show [id]
rig job log <id>
rig job message <id> --text "steer"
rig job allow <id>
rig job deny <id> --reason "why"
```

A new Grok/Codex thread does not start a new job board. Jobs live in `.rig/jobs/`. If the user named an id, show that job; otherwise list jobs, then show the running one. MCP `rig_jobs` also prints a QUEUE block.

## What to report

- agent (grok / codex / claude / cursor / opencode / omp / pi / agy)
- role (implement, review, explorer, …)
- display state and reason: reserved, working, needs-input, verifying, completed-unverified, verified, failed, cancelled; keep underlying `status`/`effective` separate
- actual model/effort and provenance; unknown means unknown
- held reservation scope and whether an execution slot is still held; never owner tokens
- cancellation separately: `stop-requested` / `stop-unconfirmed` / `native-cancel-required` are not `stopped`
- parent verification: current snapshot, checks/manual method, missing requirements, independent-review status
- task (from the brief, not the worker preamble)
- doing (last decoded log line or `activity.json`)
- elapsed when present
- how to watch: MCP `rig_job_log`, or human `rig tui` in another pane
- Grok child: `open` line is `grok -r <session-id>`
- For a Rig job, use MCP `rig_job_log`. Do not read vendor session stores (`state.vscdb`, `~/.cursor` sqlite, …).

Safe worker work (read/edit/test/ssh gather/git) → allow. Destructive/prod/secrets → deny or ask the user. After allow, the parent waits once more through delegate-harness (no polling).

## Interpreting completion

Execution `ok` is **completed-unverified** until the parent declares requirements, runs deliberate checks, and accepts the current snapshot. A later content change invalidates acceptance.

Unconfirmed stop is not running. Reparented in-tree leftovers are **orphans**: they do not block stop or hold the slot; do not kill orphans on success. `stop-unconfirmed` means the worker is gone but stop is not proved.

Native finish needs authenticated completion from the host's wait/interrupt tools; Rig MCP cannot substitute. `native-cancel-required` and missing completion keep protection.

See delegate-harness references (ownership, waiting) for credentials, reconcile, recovery, review `next=review`, and TUI keys.