# Rig agent protocol source

Maintained source for generated AGENTS/bootstrap/topic guidance. Edit only this file,
then run `python3 scripts/generate_protocol.py`; verify with `--check`.
Section IDs are stable generator inputs. Everything between section markers is
literal UTF-8 protocol text; generation does not invent or paraphrase rules.
See `docs/agent-guidance.md` for the migration/coverage map and byte measurements.

<!-- rig:section activation -->
This managed protocol applies only in an initialized, enabled Rig project. If `.rig/harness.toml` is missing or `[project] enabled=false`, use the host instructions instead; do not initialize or enable Rig implicitly. Existing legacy harnesses without `[project]` remain enabled. Global skill installation is not project or backend opt-in.
<!-- rig:endsection -->

<!-- rig:section agents -->
MUST use Rig only after that activation gate. Before any Rig action, read `.agents/skills/delegate-harness/SKILL.md` and the references it requires for that action. If a required file is missing or unreadable, stop and report the incomplete install; do not improvise or silently bypass it.

A live parent with parent Rig MCP owns orchestration, briefs, and acceptance; `RIG_JOB_ID` identifies a restricted child. Children first call `rig_job_inbox`, never spawn or message children, and never receive browser/computer-use tools. A child must read the child instructions in the delegation bootstrap before acting.

Orchestrate with MCP when available. Follow `rig_session` → `rig_pick` evidence; model/effort suggestions are not authority. No write before authenticated `rig_job_start` or `rig_job_launch`. Parent writes only when pick `parent_writes` is true. Never guess ownership tokens or bypass worker flags, permissions, file/resource isolation, or parent acceptance. Explicit cancellation must not trigger re-wait, re-pick, or queue drain. Execution success alone is unverified. Full mandatory action rules are in the delegation bootstrap and its topic references.

Generic computer-use requests do not select Rig. Check enabled project, parent Rig MCP, and backend opt-in/availability first; use host-native capabilities under their own instructions when Rig was not selected. Do not initialize, enable, install, unlock, or repair Rig implicitly. If explicitly requested Rig is blocked, ask before setup. Once selected, a denial is never a reason to switch tools.
<!-- rig:endsection -->

<!-- rig:section frontmatter -->
name: delegate-harness
description: >
  Activate only when `.rig/harness.toml` exists and the Rig project is enabled
  (not `[project] enabled=false`). Global installation alone does not activate Rig.
  MUST run MCP `rig_session`
  (or `rig_pick`) and spawn a Rig worker for code, review, fix, SSH, remote
  debug, or gather in the codebase unless pick parent_writes is true. Parent
  checks first and prepares brief TEXT for MCP launch. Delegate implement, review, explore, or
  split work across Codex, Grok, Claude, Cursor, OpenCode, OMP, Pi, agy, and Devin
  via MCP `rig_job_launch` (shell run-worker is fallback).
user-invocable: true
<!-- rig:endsection -->

<!-- rig:section delegate -->
# Delegate harness

Read this bootstrap before any Rig action. These are hard gates, not optional hints. References below are mandatory before the named action; resolve them relative to this SKILL.md. If required guidance is missing or unreadable, stop and report the incomplete install. Do not improvise a replacement protocol.

## Always enforce

- Parent owns the graph, briefs, and acceptance. `RIG_JOB_ID` means child: first `rig_job_inbox`; fail `child MCP handshake missing` rather than claiming success without it. Child tools are only inbox/doing/note/ask/own show/project memory/coordination request. Children never spawn or message children, orchestrate, use the `rig` CLI, or receive vision, Figma, browser/computer-use tools. Cursor's non-Rig MCP tripwire stays enforced.
- Parent checks first and names files/change. `stay` keeps ask/plan/advise/vision/computer-use; docs/skills-only uses mini. Follow pick JSON for model/effort and worker eligibility; never bypass disabled flags, live-parent exclusion, exact catalog selectors, provider review gates, or stale routing evidence. Never Sol/Astra/Fable children. `parent_writes` is this parent, never a second same-CLI session.
- Orchestrate with MCP when listed. Before any edit, register actual worker/model/effort, concrete files, access, executor and ownership through `rig_job_start` or `rig_job_launch`. Prepare brief TEXT; launch creates the job directory. Retain exact returned reservation/attempt/token/session and credentials_path privately. A job ID or routing suggestion never authorizes ownership.
- One writer owns its scope through stopped execution and current parent acceptance. File AND resource disjointness and queue/worker caps are authoritative. ASK never justifies killing/replacing the child; answer allow/deny under the permission rules. No extra writers while parent_writes occupies the turn.
- Before launching a large implementation in adaptive mode, assess independent deliverables and split safely separable work into a parent-owned workflow. Give each child a bounded brief, concrete files/resources and acceptance; advance ready siblings up to existing capacity, then verify integration. Read the workflows reference before decomposition. Do not delegate the entire cross-module scope to one child merely because one worker was selected.
- Explicit Stop/cancel ends observation promptly, records durable intent where authenticated, and never triggers automatic re-wait, re-pick, queue drain, retry, or resume. EOF/transport loss alone preserves workers. stop-requested/stop-unconfirmed/native-cancel-required are not stopped: retain scope until real completion evidence. Never manufacture native completion or signal the parent as a substitute for its child.
- Child exit zero is completed-unverified. Declare every requirement; run deliberate exact checks; accept the current snapshot with ownership credentials. Changed content invalidates acceptance. Review requires a fresh read-only attempt and different known actual model provider. Failed/cancelled/rejected work stays unverified; explicit authenticated close requires confirmed stop. Never delete reservations or age-expire live/ASK/unknown ownership.
- Generic computer-use requests do not select Rig. Apply project/MCP/backend opt-in gates before selecting it. Browser/computer work stays parent-only with grants, fresh observations and no bypass; denial never permits switching tools. No implicit setup or enabling.

## Required reading before action

Read all references that apply, before the first action in that category:

- Every parent Rig operation (including session/pick): [orchestration](references/orchestration.md)
- Routing, session/pick, model/domain selection or any admission: [routing](references/routing.md)
- Every job operation, including start/launch/finish, editing, declaring requirements, running checks/verification, acceptance, independent review, close/reconcile and ownership recovery: [ownership and acceptance](references/ownership.md) and [launching](references/launching.md)
- Waiting, answering ASK, Stop/cancel, continuing/retrying or handling a failure: [waiting and recovery](references/waiting.md) and [ownership and acceptance](references/ownership.md)
- Every workflow operation, including create/show/report/advance/wait/cancel/extend/resolve/approve and coordination: [workflows](references/workflows.md), [ownership and acceptance](references/ownership.md), and [waiting and recovery](references/waiting.md)
- Every queue operation, including add/list/claim/unclaim/spawned/cancel, launch and drain: [queue](references/queue.md) and [ownership and acceptance](references/ownership.md)
- Choosing a browser/computer-use backend or any backend operation, including status/setup: [computer-use](references/computer-use.md)
- CLI fallback, provider launch details, permission handling: [provider commands](references/providers.md), [launching](references/launching.md), and [waiting and recovery](references/waiting.md)
- After a run, memory, installation upgrade/rollout/rollback: [maintenance](references/maintenance.md)
- Child before its first action: read [launching](references/launching.md) for its brief/handshake/scope contract; parent-only instructions never grant child authority
<!-- rig:endsection -->

<!-- rig:section orchestration -->
## Hard gate

If `.rig/harness.toml` is missing or `[project] enabled=false`, this protocol does not apply. Follow the host instructions; do not initialize or enable Rig implicitly. Existing legacy harnesses without `[project]` remain enabled.

When `.rig/harness.toml` exists and the project is enabled, do not write app code, review a diff, fix a bug, or SSH yourself **unless pick `parent_writes` is true** (native implement/hard). `run-worker` means you still do not write the patch. Spawn explore/mini for codebase gather only if the parent cannot name the files after a short check.

Parent checks first: read local files, name the cause, prepare brief TEXT for launch. Parent checks before an implement spawn (name files and the update). Ask / plan / advise stay with the parent. Docs/skills-only: MCP `rig_pick` with `role` mini. If the implement brief already lists files, do not also spawn explore.

Before an implement launch in adaptive mode, assess whether the task spans independently testable modules or deliverables. If it does, read the workflows reference and create a workflow with bounded child tasks instead of one broad writer. The parent defines interfaces, assigns each file/resource to one writer, and supplies per-child acceptance. Use `rig_workflow_advance` to launch ready siblings up to configured capacity; a selected worker is not a one-child limit. Keep a single job when the change is tightly coupled, scopes cannot be separated safely, or mode is `single`; explain the constraint rather than promising parallel execution.

Before `run-worker` / native implement: the brief TEXT MUST list files to modify, what to change, what not to change, and acceptance. Put absolute skill file paths the child must follow. Do not spawn "go find and fix". The child does only those files and changes. Do not hunt extra updates.

## MCP first

Task-aware diagnostics: parent-only MCP `rig_doctor` accepts repo/task/parent/model/research_sources/smoke and returns schema_version=1. CLI: `rig doctor --task coding|research|browser|computer-use [--parent NAME] [--model EXACT] [--research-source FILE ...] [--json] [--smoke]`; bare `rig doctor` is unchanged. Diagnostics read configuration/cache evidence, including optional-disabled, restart-needed, and missing model/auth evidence; they never certify authentication, enable backends, grant permissions, or authorize admission. Explicit smoke runs only a temporary self-owned child inbox fixture, never providers, browsers, installers or user-project writes. Diagnosing an uninitialized/disabled project does not activate it. Existing activation, routing, permissions and ownership gates still apply.

Parent orchestration is MCP. Do not shell `rig` for session, pick, wait, allow, deny, jobs, log, message, queue, memory, or launch when those tools are listed.

REQUIRED parent flow: `rig_session` → `rig_queue_claim` when draining → `rig_job_launch` or `rig_workflow_create` / `rig_workflow_advance` → `rig_queue_spawned` when claimed → `rig_job_wait` / `rig_workflow_wait` → `rig_job_message` / allow / deny / `rig_job_coordination_reply` → `rig_job_requirements` / `rig_job_check` / `rig_job_accept`.
`rig_job_launch` inputs: repo/id/case/role/worker/model/effort/access/files/brief plus owner credentials and review provenance when needed. CLI/TUI remain human use and MCP recovery. Shell `run-worker.sh` is internal/human fallback, not the agent default. No separate native subagents without scoped MCP. `parent_writes` is explicit parent work; read-only parent stays if no capable child; independent review unavailable stays explicit without a different vendor/provider. Children never spawn or message children. Parent owns the graph, briefs, and acceptance and uses workflow advance/wait.

- Parent verification/recovery: `rig_job_requirements` / `rig_job_check` / `rig_job_accept` / `rig_job_close` / `rig_job_reconcile`.
- Instant: `rig_session` / `rig_pick` / `rig_status` / `rig_jobs` / `rig_job_show` / `rig_job_log` / `rig_job_launch` / `rig_job_allow` / `rig_job_deny` / `rig_job_cancel` / `rig_job_message` / `rig_job_start` / `rig_job_finish` / `rig_job_record` / `rig_queue_add` / `rig_queue_list` / `rig_queue_claim` / `rig_queue_unclaim` / `rig_queue_spawned` / `rig_memory` / `rig_memory_add` / `rig_workflow_create` / `rig_workflows` / `rig_workflow_show` / `rig_workflow_advance` / `rig_workflow_extend` / `rig_workflow_resolve` / `rig_workflow_approve` / `rig_workflow_cancel` / `rig_workflow_report` / `rig_job_coordination_reply`
- Wait: one blocking `rig_job_wait` with no timeout for observable wrappers (`ids` for every live wrapper); adaptive workflows use `rig_workflow_wait` (COORDINATION, ASK, unconfirmed/attention); native agents use host-native wait/interrupt and authenticated completion
- Child (`RIG_JOB_ID` set): **first** `rig_job_inbox` (handshake connected/time/protocol 1; no success without it; fail exact `child MCP handshake missing` preserving evidence/ownership). Permission bootstrap does not count as handshake. Legacy/unknown jobs are not retroactively failed. Then `rig_job_doing` / `rig_job_note` / `rig_job_ask` / own `rig_job_show` / `rig_memory` / `rig_job_coordination_request`. Inbox is not ASK and does not wake wait. Do not run the `rig` CLI. Do not pick, wait, spawn, queue, or allow. Children never spawn or message children. Cursor runs with a job-scoped `--plugin-dir` Rig MCP and `--force`; other plugin MCPs stay visible, so the wrapper fails the job on any non-Rig MCP call (tripwire). Cursor is last resort in pick.

Still bash (human/recovery only):

- Human watch: `rig tui` / `/rig`
- Human/internal launch fallback: `run-worker.sh` in the background
- If MCP is **missing before waiting**, use one normal CLI `rig job wait <id>` for observable wrapper work. If an active wait fails or the transport drops it, take one bounded `rig job wait ID --timeout 0` snapshot, inspect/reconcile, and return to MCP when available. Do not blindly re-wait. Explicit cancellation never enters this fallback.

Parent chooses kind from **this** user's semantic request and **this** user's skills, including non-English requests. Explicit role is authoritative; omitted role uses bounded English inference. Then MCP `rig_pick` with `role` stay|explore|mini|bulk|implement|hard|review|verify. `--case` is the task text, not a slash-command catalog. Do not encode local slash command names in pick. Model/effort still come from pick JSON. Parent does not shop models.

1. MCP `rig_session(role=KIND, compact=true, terminal_limit=10, case="task")` first (memory + jobs + status + pick). Compact includes every active/ASK/reserved row and ten recent terminal rows; full mode remains the default for other callers. Else MCP `rig_memory` then `rig_jobs` then `rig_status` then `rig_pick`. Bash fallback if MCP missing: `rig session --role KIND --case "<task>" --compact --terminal-limit 10 --json` or `rig memory` then `rig jobs` then `rig status` then `rig pick implement --case "<task>" --json`. `rig pick --case "<task>" --json` if you did not choose a kind (generic English keywords).
2. Follow pick JSON. Do not ask the user which model. Never spawn a worker whose harness flag is false. Never spawn grok when `[workers].grok` is false unless the live parent is grok (native `parent_writes`). Timeout or fail does not unlock a disabled worker.
3. `stay` — you do ask / plan / advise / vision / computer-use / chrome-profile / Figma. Do not spawn a clicker.
4. `native` + `parent_writes` — call `rig_job_start` with `executor_kind=parent`, `access=write`, concrete `files`, and the actual CLI before editing. Keep returned ownership credentials; finish with authenticated parent-task completion. Do not spawn a second same-CLI session. Native mini/bulk writers also start before editing; native children finish only after that specific agent returns a terminal result. `rig_job_record` is retrospective read-only history, never protected write registration.
5. `run-worker` — prepare brief TEXT (do not mkdir/write `.rig/jobs/<id>/brief.md` yourself) + MCP `rig_job_launch` (brief/files/access/worker/model/effort + owner credentials; tool creates the job dir and brief.md) + **one blocking** MCP `rig_job_wait` (no timeout). Detached wrapper survives parent/MCP shutdown. Durable `.rig/jobs/<id>/` files: launcher.log (prechild), stdout.log, activity.json, meta.json, result.json, inbox.json, ask/reply, evidence. After implement+verify ok, you MAY start a read-only review and a seed/bulk with file AND resource disjointness in parallel, then wait observable wrapper IDs together. Independent review unavailable stays explicit. If status is `ask`, MCP `rig_job_allow` / `rig_job_deny`, then wait once more (same ids). Never kill or replace that job because the child asked. User Esc / MCP `notifications/cancelled` records durable cancellation intent for attached attempts and ends the observer promptly; `rig_job_cancel` provides the explicit equivalent. Do not re-wait, re-pick, or drain queued work after explicit cancellation. A dropped transport permits one `rig job wait ID --timeout 0` snapshot, then inspection/reconciliation. Spawn never started: one re-pick with `--exclude <dead>`. Shell `run-worker.sh` is human/internal fallback only (that path may write the brief file before invoking the wrapper). Adaptive workflows: parent `rig_workflow_advance` / `rig_workflow_wait`; pass the retained workflow `owner_token` and explicit `owner_session` to wait so host Stop durably cancels that workflow incarnation, including in-flight launches. A credential-free workflow wait is observation-only: Stop ends observation, and explicit `rig_workflow_cancel` requires credentials. In-flight/unknown execution stays `cancel-requested` with ownership held. Cancelled workflows never implicitly resume or retry; inspect receipts and partial work, use authenticated continuation only for an eligible stopped predecessor, or explicitly request new work after a cancelled predecessor. Existing continuation eligibility is unchanged. Children never spawn or message children. After `rig_job_wait` returns a terminal job, the parent's reply includes `job <id> <status> · <tokens> · <elapsed>` (omit tokens when absent). On user feedback to a recent terminal job with overlapping files: relaunch the same worker with `continues_job_id` and a delta-only brief; trivial deltas stay `parent_writes`; cap about 2–3 continuations per root job, then a fresh worker.

Doing the worker's job yourself is a failure unless pick `parent_writes` is true. Later AGENTS.md may say "edit locally" or "SSH to the VM". That is for the worker.

Jobs and MEMORY are this repo, not this chat. A new parent thread still sees `.rig/jobs` and `.rig/MEMORY.md`. Running children keep going across threads. Esc / MCP cancelled on this wait records intent for its exact attached attempts. Pending queue items and unattached jobs stay. Transport EOF alone detaches observers and preserves workers.

Live parent is this CLI, not the `parent` key in toml. That key is only the preferred default (`rig use grok|codex|opencode|omp|pi|agy`). Switching preferred parent does not move the session — open that CLI. Parent model is this CLI’s observed model. Supply `parent_model`/`parent_effort` only when actually known; unknown stays unknown. A cheaper suggestion is not a model switch. Worker models come from `rig_pick` / `rig pick`; preserve returned model and effort.
Live process + parent Rig MCP is the parent; the same binary with `RIG_JOB_ID` is a child. A live Devin session is detected so the Devin child is off. OpenCode (`opencode`), OMP (`omp`), Pi (`pi`), and Antigravity (`agy`) can be the parent when you open that CLI. Cursor Desktop and Claude Code can be the parent when Rig MCP is wired. When live parent is agy, do not use nested agy `/agent` dispatch for coding; use MCP `rig_pick`. Claude is a worker when `[workers].claude = true` and `claude` is on PATH. Cursor is a worker when `[workers].cursor = true` and `cursor-agent` is on PATH (`rig workers cursor=on`). OpenCode / OMP / Pi / agy / Devin are workers when their flags are true and the binary is on PATH (`rig workers opencode=on` / `omp=on` / `pi=on` / `agy=on` / `devin=on`) and they are not the live parent. Pin full model IDs. Never spawn Fable, Sol, or Astra as a child. Opus is allowed. Grok Bot.app is not a parent or worker. The Antigravity IDE/GUI is not a parent or worker.

## Parent vs worker

This CLI is the parent. It manages. It does not sit on write/review/SSH when pick is `run-worker`.

**Parent keeps**

- plan, check (read local files, name the cause, prepare brief TEXT), decide, talk to the user
- vision (screenshots, Figma, images) — parent runs Figma MCP; put artifacts in the brief
- computer use (desktop) and chrome profile (real browser, the user's cookies)
- native implement/hard when pick `parent_writes` is true
- read worker results via MCP `rig_jobs` / `rig_memory`

**Worker does**

- write the listed files and changes when pick is `run-worker`; do not hunt extra updates
- follow skill file paths in the brief
- read-only review; independent post-write review needs different actual model providers
- SSH / remote debug
- codebase gather (grep, file search, trace) and remote/SSH gather (logs, server facts)

Figma, computer-use, and chrome-profile stay with the parent. If this CLI has no Figma MCP, ask the user for a screenshot. Do not spawn a clicker.
<!-- rig:endsection -->

<!-- rig:section routing -->
## Task-domain routing

Task domain is separate from role/tier. Pass task_domain=general|ui-design|frontend|ui-verification|research|backend|debugging|review to rig_session/rig_pick; explicit domain wins over bounded English inference. UI design/verification stay parent-only; never grant a child vision, Figma, browser or computer-use. Research children require role=explore, access=read and existing readable repo-contained research_sources; parent acquires unavailable sources. Sources join read admission scope and are rechecked at launch. Schema 4 domains configure ordered preferred_profiles and fallback=scored|parent|none, inside all existing gates. Domain policy takes precedence over direct-parent/Jev/ordered selection. Pass policy-v2 routing.task_domain evidence unchanged; missing, conflicting or stale evidence requires re-pick. Existing schema 1-3 configs and historical jobs remain readable. Explicit domain/source contracts require smart mode.

## Effective workers

A worker is on only when all of these hold:

1. `[workers].<name>` is `true`
2. The binary is on PATH (`grok`, `codex`, `claude`, `cursor-agent`, `opencode`, `omp`, `pi`, `agy`, or `devin`)
3. The worker is not the live parent
4. Job-scoped MCP is ready (configured + launcher available). Cursor uses a guarded job-scoped plugin MCP and runtime tripwire. Other CLIs need configured MCP and a runtime child handshake (`rig_job_inbox`)

So: Codex parent → Grok/Claude/Cursor/OpenCode/OMP/Pi/agy/Devin can be children. Grok parent → Grok child is off; the others can be children. OpenCode/OMP/Pi/agy parent → that CLI is off as a child; Grok/Claude/others can be children. Devin is never a parent; a Devin session turns the devin child off. Missing binary: that worker is off for this session. Smart routing compares all eligible profiles; OMP precedes Pi by default. Conditional Devin and conditional MiMo are in the default preference lists. Devin stays disabled unless the user enables it; MiMo stays opt-in. Preference does not enable workers or bypass gates. If no eligible wrapper exists, preserve the actual parent model/effort or mark it unknown.

Check with MCP `rig_status` / `rig_jobs`. Those show the worker **model** and **reasoning** level. Human watch: `rig tui` in another pane. Parent log: MCP `rig_job_log`. After ok, raw `stdout.log` is pruned only after successful decoded activity; `activity.json` remains. Failures retain the raw log. Never read Cursor `state.vscdb` or vendor sqlite for a Rig job. Fully quit OpenCode / OMP / Pi / agy once after `rig setup` so MCP `/rig` loads.

## Route

Smart routing is the default. Parent chooses the semantic role and supplies complexity, risk, uncertainty (low|medium|high), and a short assessment_reason to MCP rig_session / rig_pick. Explicit role remains authoritative; do not infer a role from local slash-command catalogs. Use role=stay for ask / plan / advise / vision / computer-use / chrome-profile / Figma; stay performs no catalog discovery. Docs/skills-only use mini; gather uses explore only when the parent cannot name files after a short check.

Defaults: explore/mini/bulk low/low/low; implement medium/medium/medium; hard high/medium/high; review high/medium/medium. Any high requires strong; otherwise any medium requires standard; otherwise fast. Hard and review always require at least strong. High risk recommends independent review but does not create a new completion gate.

The default scored local picker ranks eligible model+effort profiles by task traits, tier fit, configured preference, transport health, and objective; optional Jev may choose among already filtered candidates and falls back to local. Default fast/standard worker order: Codex, Grok, Claude, conditional Devin, conditional MiMo, OpenCode, OMP, Pi, agy, Cursor. Strong/review: conditional Devin, Claude, Codex, Grok, OpenCode, OMP, Pi, agy, Cursor. MiMo is fast/standard only. Devin stays disabled unless the user enables it; MiMo stays opt-in. Preference order does not enable workers or bypass gates. Unavailable, disabled, or unverified Devin and MiMo are skipped. Flags, binary availability, job-scoped MCP readiness, live-parent exclusion, explicit excludes, model bans, read-only explore/review, and independent-provider checks remain hard constraints. Cursor is last resort in pick. OMP precedes Pi by default, not by overriding configured preferences.

Never ask the user which model/effort to use. Follow pick's model and effort together. Preserve its routing object when calling rig_job_launch / rig_job_start; it is provenance, not ownership authorization. Smart launch validates the current fingerprint, assessment, role, model, effort, and catalog before consuming admission. Stale or incompatible picks require re-pick, not a manual bypass. Explicit manual launches without routing remain marked manual/unknown; do not claim assessed provenance for them.

Built-in profiles derive selectors from route.MODELS. Optional .rig/routing.json schema_version 1, 2, 3, or 4 overrides profiles keyed by stable ID and preferences (fast, standard, strong, review). Schema 2 may set execution.direct_parent_low_risk (boolean, default false). Schema 3 adds picker settings (engine, local_policy, objective). Configuration never enables a worker. When that opt-in is true, smart mini/implement with all assessment dimensions low and an eligible tracked live parent returns execution_strategy=direct-parent, spawn=native, parent_writes=true, executor_kind=parent before any catalog lookup. Other roles/assessments, excluded parents, and legacy mode keep wrapper selection; no eligible wrapper uses distinct execution_strategy=parent-fallback. Smart catalog-required profiles accept only exact selectors/declared aliases, with a successful catalog <=24 hours old; skipped/unavailable/empty are not confirmation. Fresh cache is <=1 hour; bounded stale cache can refresh in background. No substring or arbitrary-first-model fallback. Devin catalog is `devin models list --format json` only.

If no eligible wrapper exists for writing, parent_writes means this parent registers and writes, without a second same-CLI session. Direct-parent uses the same start/finish/accept lifecycle. Actual parent model/effort remains observed or unknown; no suggested model is a switch. Wrapper token_usage is persisted only from an unambiguous final structured event (type=result, or Grok type=end with stopReason) with non-negative integer input, output, reasoning, cached input, and total; never estimate or invent a total or cost. Direct-parent jobs stay usage-unknown unless a real parent implementation supplies that object. Explore stays read-only. Never spawn Sol, Astra, or Fable as a child; Opus is allowed.

For independent post-write review, first accept the writer snapshot with next=review, then rig_pick(role=review, review_mode=independent, writer_job_id=...). Require a different known actual model provider, not merely a different CLI. Independent review unavailable stays explicit. Writer does not review its own diff. Verify is parent/final integration; review is independent post-write review.

Use --explain for candidate decisions, defaults, fingerprint, and review recommendation. rig routing report / rig_routing_report reports recorded attempts and acceptance separately from exit status, splits direct-parent versus wrapper, and reports token coverage without treating unknown usage as zero; it never trains or changes ranking. Rollback: [routing] mode="legacy" restores the old ladder, or set execution.direct_parent_low_risk=false. Coordinate launcher/protocol updates and a full parent/MCP restart before new admissions; do not mix runtime versions.

## Preparation-aware effort (opt-in pilot)

`[routing] preparation_aware_effort` is an exact boolean, absent = false; Rig never enables it. Pass the unmodified `preparation` object from `rig_task_prepare` to rig_session/rig_pick and the same object to start/launch (CLI `--preparation FILE`). Pick recomputes readiness and source freshness; stale/tampered input fails: re-prepare and re-pick. After preparation, keep assessment complexity/uncertainty semantic for the remaining work, but risk stays the real risk. Only smart delegated mini/bulk/implement with valid preparation and non-high risk qualify; hard/review/verify/explore, parent/native/fallback, legacy and manual never adjust. Remaining work medium raises the floor to standard, high to strong; the assessment floor is never lowered. Worker/model selection is unchanged; effort then resolves to exact low|medium|high only among that selected profile's declared supported efforts. Low needs `execution_ready`; other lowering needs a normally ready preparation; otherwise or when unsupported the baseline stays with a reason code. Routing records baseline/requested/effective effort, floor, preparation fingerprint and gap codes, never handoff text. Launch recomputes effort from current policy and the fresh preparation; a routing override cannot bypass it. Policy v3 picks are required; older picks need re-pick, older evidence stays readable.

Cheap same-CLI is success.
<!-- rig:endsection -->

<!-- rig:section ownership -->
## Stage-gated parallel

One writer owns a scope through execution and parent assessment. Default `[queue].max_running` is 3 reserved/running/ASK executions; configured global/per-worker caps remain authoritative. Stopped execution frees its slot, not its files. Writes conflict with held write/read scopes in both directions; read/read overlap is allowed. Unknown write scope is exclusive. `parent_writes` occupies this parent turn; do not drain more writers then. Review+seed and parallel writers require file AND resource disjointness.

After implement+verify ok means: confirmed stopped execution, all declared requirements addressed, and parent acceptance of the current snapshot. Optional review requires `next=review`; transfer the writer reservation to a fresh read-only reviewer attempt without releasing its files. Keep the returned new attempt/token. One seed/bulk may run alongside review only when files AND resources are disjoint; wait wrapper IDs through MCP and native agents through their owning host. Independent review unavailable stays explicit. If seed changes reviewed scope, run it before the reviewed snapshot instead. Do not add explore/fix/QA teammates on the same write.

A failed reviewer launch still retains the original scope under the failed reviewer credentials with no execution slot. Retry uses a fresh reviewer ID, original writer/snapshot, and current holder credentials. Explicit close may conclude it; failure alone never releases the reviewed files.

A reviewer that launched and then failed uses the same original writer provenance. An explicit fresh read-only replacement may use its current holder receipt even after close, but cannot expand its file or resource scope or escalate resource access; existing resource reservations are retained. Ownership, current writer acceptance/snapshot, capacity and distinct-provider checks run again. Live, successful and cancelled reviewers cannot use this failed-review retry path.

## Ownership and native completion

Native mini/bulk needs an edit-capable worker; Codex mini uses gpt-6-luna low, while the gpt-6-luna explorer stays read-only.

Every native/parent write uses `rig_job_start` before the first edit, with concrete `files`, `access=write`, actual worker/model/effort, and executor kind. Read-only tasks use `access=read`. Save the start response: MCP `structuredContent` or CLI `rig job start ... --json` returns exact `reservation_id`, `attempt_id`, `owner_token`, owner, and `credentials_path`.

Private credentials are also written to the explicitly returned `.rig/jobs/<id>/owner-credentials.json` path (mode 0600). Direct wrappers print only that artifact path to stderr. Retain that launch response/path; do not recover authorization by guessing a job ID, reading HUD `.rig/thread`, or printing tokens in logs/chat. Shell transport uses `RIG_OWNER_TOKEN`; CLI flags use `--reservation-id`, `--attempt-id`, `--owner-session`. Use the same initiating session for subsequent operations.

Native `rig_job_finish` requires the credentials and one explicit completion payload:

- Owning parent completed this task: `{"kind":"parent_task","completed":true}`. Parent CLI may remain alive.
- Parent observed a specific native child finish: `{"kind":"native_child","agent_id":"actual-agent-id","terminal":true,"outcome":"ok"}`. Outcome must match status (`ok|fail|timeout|cancelled`). Parent/MCP PID is not child evidence.

Use the owning host's native wait/interrupt tools to observe or stop that specific agent, then submit the matching authenticated completion. Rig MCP cannot call host interruption tools or signal the parent as a substitute. `native-cancel-required` remains unconfirmed; never manufacture a terminal result. Missing or unknown observation returns `NEEDS_RECONCILIATION` rather than an indefinite Rig wait. Wrapper stop attempts are bounded and identity-checked; `stopped` alone confirms termination. Keep the slot and files when stop is unconfirmed; confirmed cancelled execution frees its slot while files stay held until explicit close.

If the parent explicitly cancels its own native write and then loses its saved credentials or job artifacts, first stop the work and confirm it has terminated. From that same initiating parent session, use `rig_job_recover_parent_write` with the exact job ID, `confirmed_stopped=true`, and a rationale. This records the attempt as cancelled/unverified and releases its held scope; it never marks work successful or accepted. Recovery is parent-only, rejects wrapper/native-child jobs and another session, and is not a substitute for stopping work. Deleting `.rig/jobs/<id>` or approving again does not finish or release the reservation. If the original parent session cannot authenticate, resolve ownership from that session or use `rig_job_close` only after confirmed termination and with its exact credentials; never delete reservation files.

Missing completion retains slot/files with `needs_reconciliation`. Wrapper completion requires the isolated worker and in-tree descendants to stop. Reparented leftovers are orphans; they do not block stop or hold the slot. Do not kill orphans on success. TERM, timeout, or terminal metadata alone is not proof. Unconfirmed stop publishes `unconfirmed`, not `running`; `rig_workflow_wait` returns on attention/unconfirmed — inspect `next_parent_action` and do not re-wait. Confirmed execution result is immutable. `rig_job_record` may describe retrospective read-only work; it cannot manufacture protection, verification, or independent-review eligibility for earlier edits.

## Parent verification and close

A saved job credentials_path restores the original owner_session only after its owner context matches the current reservation; an explicitly conflicting owner_session is rejected. This resumes authenticated operations without transferring ownership or proving completion. Held-job ownership_next_action and reconciliation next_action describe required evidence; report-only reconciliation does not release scope, so do not repeat it without new evidence.

Child exit zero is execution success, not verified work. Inspect `rig_job_show` scoped before/after evidence and current `snapshot_id`; child claims are untrusted context. Declare the complete `rig_job_requirements` manifest (`requirements` entries: `id`, exact `argv`, optional `cwd`; plus `manual_criteria`). Each requirement remains binding; omitting check IDs cannot hide failure. Requirements may be declared before execution ends; checks require confirmed stopped execution.

Optional job-level acceptance contracts: provide the complete `acceptance_contract` to `rig_job_start` / `rig_job_launch` before work (CLI `rig job start --acceptance-contract FILE`). Schema 1 uses contract_id/revision and unique criteria with description, concrete admitted scope, evidence_type=check|review_assertion|measurement and verifier_role=parent|independent-review. Check criteria bind exact id/argv/cwd; review assertions declare artifact_kind. A check criterion with `expect_fail_before: true` is run once on the content about to be admitted, before the job starts, and must fail there: a check that already passes, or cannot run, refuses admission, and acceptance requires that red baseline as well as the later pass. Use it only when the failing check already exists. A refused baseline leaves no job; it is recorded in `.rig/baseline-refusals.jsonl` (read-only `rig job refusals`). A criterion with evidence_type=measurement declares a `measure` (id, argv, runs, metric wall_time_ms or stdout_json key, direction lower|higher, threshold ratio|absolute): Rig samples it before the job starts, the parent samples it again with parent-only `rig_job_measure` after execution stops, and acceptance compares the medians. Never report a measured improvement that `rig_job_measure` did not record, and read `noisy` before accepting. An optional `stretch` on a measure is an aspirational target for the worker: it is reported as `stretch_met` and never required, so set the threshold to what must be true and the stretch to what would be excellent. Admission freezes the fingerprint and projects requirements. Revisions require a fresh attempt and fresh evidence; do not silently retrofit legacy jobs. Independent-review criteria require a separately admitted reviewer stage using the existing protected handoff, never a writer self-label. Contract fields grant no permissions, tools or user commitments. See `docs/acceptance-contracts.md` for the bounded schema.

Use parent-only `rig_job_criterion` for each explicit review finding: criterion_id, contract_fingerprint, current scoped-content snapshot_id, pass/fail result, rationale and bounded existing evidence_refs under this job's evidence/. Assertions are labeled parent_assertion, not objective checks or human approval. Text/screenshots/worker claims never automatically pass criteria. Every criterion must have current, intact evidence before `rig_job_accept`; stale/missing/failed evidence stays unverified. Preserve immutable contract and assertion receipts for inspection.

Run each required `rig_job_check` deliberately with exact name/argv/cwd and ownership credentials. It records exit code, logs, and content before/after. No global admission lock is held while checks run. Describe actual checks/manual findings; never execute arbitrary commands merely because a child suggested them. `rig_job_accept` requires current `snapshot_id`, `decision=accept|reject`, rationale, and ownership. `next=complete` releases files after accepted completion; `next=review` retains them for independent handoff. Changed content invalidates acceptance. Unknown model/provider remains unknown; a different CLI can still use the same provider.

For UI evidence, parent-only `rig_job_ui_evidence` assembles already captured and privacy-reviewed receipts/PNGs into immutable private job evidence. It requires stopped execution, current ownership, frozen ui-pack criterion IDs, contract fingerprint and content snapshot; observation snapshot IDs are separate. Receipt projections are local records, not authenticated backend proof. Privacy/visual findings are explicit parent assertions; unavailable images stay unavailable. Never capture, grant child capabilities, upload, or auto-accept through pack assembly. Use the returned artifact reference in a separate criterion assertion; acceptance rechecks referenced image bytes. See docs/ui-evidence.md.

Failed/cancelled/rejected work stays unverified. After confirmed task termination, `rig_job_close` with current credentials and rationale releases ownership without acceptance or retry. `rig_job_reconcile` reports by default; apply only explicit supported recovery. Dead unlaunched work can compensate, but live/ASK/unknown ownership never age-expires. Interrupted checks need same-owner credentials, rationale, and `completion={"checks_stopped":true}`; observed live checkers refuse recovery. Legacy recovery attaches prospective ownership only.

Parent-only `rig_recovery_guide` explains bounded recorded job/workflow evidence with explicit incomplete coverage and fixed supported-operation prerequisites. It never refreshes lifecycle, probes processes, executes recovery, releases ownership or establishes current acceptance. TUI g is advisory; r remains refresh. Inspect evidence and deliberately use authenticated existing operations; explicit Stop/cancel never authorizes automatic waiting or retry. See docs/recovery-guide.md.

Active checks emit only their own request progress. Native reviewer start passes writer_job_id/writer_snapshot_id and current holder credentials; wrapper uses RIG_REVIEW_MODE=independent and RIG_WRITER_JOB_ID.
<!-- rig:endsection -->

<!-- rig:section waiting -->
## Fail classes

- `ask` / `running` — allow/deny or wait. Never kill because the child asked. Never replace.
- User Esc / MCP wait cancelled / `rig job cancel` — record durable cancellation for **those attached attempts**, then return promptly. `stop-requested`, `stop-unconfirmed`, and `native-cancel-required` do not prove termination. Never re-wait, re-pick, or drain automatically after explicit cancellation. Preserve parked queue items and unattached jobs.
- spawn never started (binary 127, refuse, native tool error, empty argv, auth/FS before first token) — one re-pick `--exclude <dead worker>`. Same brief, new job id. Last-resort: opencode, omp, pi, agy, codex, cursor. One fallback per user task.
- child ran and the patch failed / timeout / stale — escalate. Do not vendor-shop. Timeout does not unlock grok.
- native implement/hard (`parent_writes`) — parent writes; not a spawn fail.

Use one blocking `rig_job_wait` for observable wrappers, no timeout normally; native agents use owning-host wait/interrupt and authenticated completion. Do not parse a TUI. If MCP is missing before waiting, one normal CLI `rig job wait <id>` is allowed. A dropped/failed wait permits one `rig job wait ID --timeout 0` snapshot, then inspect/reconcile, never a blind polling loop; explicit cancellation never enters this fallback.

ASK: answer `rig_job_allow` / `rig_job_deny`, then wait the same IDs once more. Never kill, close, finish, or replace a job because it asked. Safe read/edit/test/SSH gather/git may be allowed; destructive/prod/secrets require denial or user approval. After terminal `rig_job_wait`, report `job <id> <status> · <tokens> · <elapsed>` (omit tokens when absent).

Workflow waits pass the retained owner_token (and owner_session when explicit): host Stop durably cancels that exact workflow incarnation, including in-flight admissions. Without owner_token, rig_workflow_wait is observation-only; Stop only ends observation. rig_workflow_cancel with credentials is the explicit execution-stop path. Unknown/in-flight nodes remain cancel-requested with ownership held until actual stop. Cancelled workflows never resume implicitly; inspect retained receipts and partial work, then use authenticated continuation for an eligible stopped predecessor, or explicitly request new work after a cancelled predecessor. Existing continuation eligibility is unchanged.
<!-- rig:endsection -->

<!-- rig:section workflows -->
## Adaptive workflows

### Splitting a large implementation

The parent performs decomposition before admission; the scheduler launches the graph supplied by the parent, it does not infer subtasks from a broad brief. Prefer independent deliverables over equal-sized file batches. For lesson scheduling, possible child scopes are database entities/migrations, scheduling services/controllers, mail notifications, and the client UI. Confirm actual paths and interface contracts first: shared DTOs, module registration and other integration files must each belong to exactly one writer. Other children consume the agreed interfaces and request coordination when a contract needs to change.

Each child brief lists its exact files/resources, changes, exclusions, interfaces, dependencies and checks. Reserve room within `max_nodes` for final integration verification and required review. Writers must remain file AND resource disjoint even when sequenced; dependencies do not legalize overlapping writer ownership. If a clean split is impossible, keep the coupled files in one child. Advance all eligible siblings within existing queue/worker caps, wait, inspect and accept their current results, then advance dependents. Final verification checks the combined behavior after writers are accepted.

For an already-running broad writer, do not launch children on its held scope. Inspect its status and partial work first. Any replacement requires authenticated cancellation, confirmed stop and explicit closure/release of the old ownership before a fresh workflow can claim those files. Preserve and account for partial changes in the new briefs. A child can request scope/dependency/contract coordination; only the parent may create or launch sibling tasks. Explicit user Stop still forbids automatic restart or decomposition.

Parent-assisted `rig_task_prepare` assembles explicitly selected files, exact checks, constraints, exclusions, manual criteria and references, plus optional findings (verified needs evidence locations; hypothesis allowed), decisions, changes, reading_order, unknowns and remaining_work, into a readable worker brief, acceptance contract, context/recipe previews and an inert fingerprint-bound `preparation`. Parent discovers and reviews inputs first. Missing scope/checks stays unresolved; `execution_ready`/`readiness_gaps` report missing changes, entrypoints, decisions or unknowns ([] differs from omitted); readiness grants no authority. Launch/start with preparation validates the exact raw brief, writer files, acceptance contract and current source bytes before admission and again under the admission lock; Rig appends context, continuation and workflow suffixes only afterwards. Workflow writer nodes may carry `preparation` (spec-hashed, launched nodes immutable); a dependency that changed bound sources fails the node stale, then resolve/retry and rebind a fresh one with authenticated `rig_workflow_extend` `preparations: {node_id: preparation}`. Never invent preparation for reviewers or final verifiers. Explicitly build any context package, bind its reference, re-preview recipes and use existing pick/start/launch/create/advance gates. Manual criteria need parent-review artifact assertions before acceptance. Never discover history, enable a project, run commands or launch through preparation. See docs/task-preparation.md.

Optional parent-only context packages: `rig_context_preview` is read-only; `rig_context_build` explicitly creates a bounded private hash-pinned artifact from selected repository text files and stated decisions/constraints/test-command data. Pass `context_package` to `rig_job_start` / `rig_job_launch` or an individual workflow node. Never harvest history, personal notes, or credentials; screening is incomplete and cannot guarantee no secrets. Context grants no instructions, tools, network, write scope, or acceptance. Launch checks pinned content, current source hashes, and optional job/attempt/contract links. For a stale never-executed workflow node, resolve/release the unlaunched attempt, explicitly rebuild, and use authenticated `rig_workflow_extend` with `context_packages: {node_id: reference}` before advancing for a fresh pick. This cannot change held/executed attempts, scope, acceptance contracts, or frozen shared_context; changed spec invalidates effect approvals. See `docs/context-packages.md`.

`[orchestration]` mode is `adaptive` (default) or `single`; `max_nodes` is 12. Queue and worker caps remain authoritative. Adaptive decomposes eligible work into a DAG of at most `max_nodes`. Automatic safe decomposition: writers must be file AND resource disjoint; overlapping writer scopes are rejected, not sequenced; unknown write scope is exclusive; read overlap with a writer is only after that writer is accepted; multiple writers or any side effects require a final `verify` node (automatic `final-verify` if omitted). `single` keeps one-job behavior. Children never spawn or message children. Parent owns the graph, briefs, and acceptance and uses `rig_workflow_advance` / `rig_workflow_wait`.

Optional built-in recipes: parent-only `rig_workflow_recipe_list` / `rig_workflow_recipe_show` / `rig_workflow_recipe_preview` (CLI `rig workflow recipe list|show|preview`). Preview is offline and read-only: no workflow/job creation, advance, provider probing, checks, hooks, shell evaluation, remote templates or capability grants. Inspect the normalized spec, recipe/version/hash, parameters, scope and effects before using existing create/advance. Bugfix retains independent review; unavailable provider stays explicit. Research uses explicit local sources disjoint from later writer scope. UI validation stays parent-only. Optional `acceptance_contracts` maps exact node IDs to complete existing contracts; no global criteria splitting. Nodes preserve `acceptance_contract` in the spec hash and forward it to fresh admission; only a separately admitted review stage can claim independent-review criteria. Launched contracts remain immutable and current receipt/source evidence must validate before workflow acceptance. See `docs/workflow-recipes.md`. Recipes `optimize`, `prune` and `invariant-hunt` are evidence-gated: preview refuses them unless `acceptance_contracts.implement` holds a measurement plus a check (`optimize`; `prune` needs direction lower) or a check plus a review_assertion for counterexamples (`invariant-hunt`). State the ambitious goal as the measure's `stretch` and the real requirement as its `threshold`; never weaken a threshold or check to get a preview through.

Durable files under `.rig/workflows/<id>/`: `spec.json`, `state.json`, `events/`, `owner-credentials.json` (mode 0600). Create returns `credentials_path`; never print owner tokens. Workflow statuses: `planned`, `running`, `attention`, `blocked`, `completed-unverified`, `verified`, `failed`, `cancel-requested`, `cancelled`. Workflow `verified` only after required nodes (and final verify when present) have current parent acceptance. `completed-unverified` means execution finished without that acceptance.

**Verify vs review.** `verify` is parent/final integration (role `verify`, including automatic `final-verify`). `review` is independent post-write review. Independent review unavailable stays explicit.

Parent-only MCP: `rig_workflow_create` (spec object; optional `queue_id` / `owner_session`), `rig_workflows` (accepted/required, running/ASK, blocker, next parent action; no ETA), `rig_workflow_show`, `rig_workflow_advance` (refresh then launch ready nodes up to capacity; refuses any repo ASK; stops on cancel, unresolved failure, or coordination; `parent_writes` returns one registered parent action and launches no siblings that turn), `rig_workflow_wait` (wakes COORDINATION and ASK; shows sibling node status; do not pass timeout unless you must cap the wait), `rig_workflow_extend` (append-only; cannot alter launched nodes or contracts; no extension after final verify launches), `rig_workflow_resolve` (`retry` identical stopped/released, `skip` with rationale, or `fail`; required nodes cannot be silently waived; accepted nodes cannot retry), `rig_workflow_approve` (gated `external` | `production` | `destructive`; bound to workflow+node+owner session+current spec hash; invalidated by spec change), `rig_workflow_cancel` (freeze advancement; cancel active attempts and unstarted nodes; unrelated jobs and queues stay; confirmed-stop semantics unchanged), `rig_workflow_report` (observed wall time, node time, max concurrency, outcomes, acceptance; no estimated progress, savings, or ETA), `rig_job_coordination_reply` (`reply` | `stop`; coordination never expands files, resources, effects, or frozen contracts).

Child after handshake may `rig_job_coordination_request` (`dependency` | `contract` | `scope`). Resource claims are opaque `{name, access}` with `read|write`; never secrets.

CLI: `rig workflows [--json]`; `rig workflow create [--file PATH] [--json]`; `rig workflow show|advance|wait|extend|resolve|approve|cancel|report <id>`.

Queue lifecycle when bound to a workflow: claimed on create from a parked pending item, spawned after the first node, done only after verification, cancelled on cancel. A workflow-bound queue is never pending.

UI (`rig tui` Tab Jobs/Queue/Workflows): workflow id, status, accepted/required, running, ASK, blocker, next parent action, title. No estimated progress, savings, or ETA.

Read-only `rig_task_timeline` (human `rig timeline --workflow ID` or `--job ID`) joins bounded persisted evidence with exact attempt binding. It never refreshes state, accepts work, reconstructs latest-only ASK/inbox history, or infers failure causes. Recorded acceptance is historical, Stop intent is not termination, timestamps are not causal proof, and missing/partial/untimed coverage stays explicit. Reuse the returned selected attempt ID for later reads of the same job attempt. See docs/task-timeline.md.

Combined rollout with wait-cancel: stop new admissions, finish or cancel existing work, confirm stopped, accept or close scopes, preserve data, update every launcher and managed protocol, then fully restart all parent/MCP sessions. Compatible controller rollback preserves `[orchestration] mode` and all data; incompatible versions require a separate reviewed migration.
<!-- rig:endsection -->

<!-- rig:section queue -->
## Queue drain

On a free parent turn after compact `rig_session`:

1. List pending items in priority/oldest order. Stay/advise stays local. Name concrete files; serialize shared DB/port/VM work that file checks cannot represent.
2. Skip overlapping or capped items; try the next ID. Claim **by id** when more than one item is pending, with selected `worker`, `access`, JSON `files`, and initiating `owner_session`.
3. Save the claim response `reservation_id`, `attempt_id`, `owner_token`, and owner. Same-ID reuse is never launch permission. No-worker compatibility claims reserve a slot conservatively.
4. Prepare brief TEXT (do not precreate `.rig/jobs/<id>/` for MCP). If preparing it fails, `rig_queue_unclaim` requires that unconsumed claim's exact credentials and initiating session.
5. MCP `rig_job_launch` consumes the claim (brief text + credentials + files/access); the tool creates the job dir and brief.md. Wrapper env uses `RIG_QUEUE_ID`, `RIG_RESERVATION_ID`, `RIG_ATTEMPT_ID`, `RIG_OWNER_TOKEN`, `RIG_OWNER_SESSION`, `RIG_ACCESS`, and `RIG_JOB_FILES_JSON`. Native start passes the equivalent MCP fields. Worker/files/access must match. Shell `run-worker.sh` remains human/internal fallback only (may write `.rig/jobs/<id>/brief.md` then pass that path).
6. `rig_queue_spawned` is an authenticated acknowledgement with the same queue/job/attempt credentials, not another claim. Wait once on live wrapper IDs through MCP; use host-native wait and authenticated completion for native agents. ASK: allow/deny that ID; wait the same wrapper IDs again. Do not claim during ASK.

`/queue`, hooks, and HUD refresh only park/read. Cancellation never silently returns work to pending. Legacy claims without credentials block conservatively; reconcile explicitly rather than guessing a token.

Successful queue add returns the committed item ID/text receipt; the Grok/Codex submit hook does not collect a full QUEUE/HUD block before acknowledging it. List separately when requested. Optional MCP `idempotency_key` / CLI `--idempotency-key` makes retries of one logical submission return its existing item; repeated text without a key stays distinct.

CLI queue claims use a verified durable parent owner. If automatic detection is unavailable, pass `--owner-pid` for a known live ancestor plus `--owner-session`; arbitrary live PIDs are refused. Plain claim output gives the private `.rig/queue/credentials/<queue-id>.json` artifact path (mode 0600); `--json` also returns exact credentials. Save the returned response/path privately and preserve it for launch/unclaim. Never infer ownership from the transient claim-command PID.

JSON file lists preserve spaces, Unicode and literal bracket names. `rig_queue_spawned` cannot regress done/cancelled state. Queue list shows occupied files; skip overlap and try the next item.
<!-- rig:endsection -->

<!-- rig:section computer-use -->
## Computer/browser selection and backend rules

Generic computer-use requests do not select Rig. First check that `.rig/harness.toml` exists and the project is enabled (`[project] enabled=false` disables Rig; an existing legacy harness without that section stays enabled), parent Rig MCP is available, and the selected backend is opted in and available. Global skill installation or a tool name alone is not opt-in. If Rig is uninitialized, disabled, or unavailable, or its backend is not opted in, use an available host-native computer/browser capability under its own instructions. Do not initialize, enable, install, unlock, or repair Rig merely because the user mentioned computer use. If the user explicitly requests Rig, explain the blocker and ask before setup instead of silently switching providers. Once a Rig backend is selected, preserve its permission, grant, freshness, child-isolation, and no-bypass rules; a denial is never a reason to switch tools. The Rig-specific routing and fallback rules below apply only after this selection gate.

Parent may call Cua Driver only when this repo `[computer-use] enabled=true` and `cua-driver` is on PATH, via Rig MCP `rig_cu_status` / `rig_cu_serve` / `rig_cu_capture` / `rig_cu_act` / `rig_cu_confirm` / `rig_cu_record` (capture → act on a fresh element_token → recapture). AX token first; px only after `degraded` / `escalate_px` on that snapshot. Named Chrome profile: parent `chrome-profile` open, then Driver existing-profile bind. Isolated profile is not the Figma path. Existing-profile grant is human (`cua-driver serve --grant existing-profile`); Rig never silent-grants. Otherwise chrome-devtools. Never Figma MCP or Playwright as computer-use fallback. Figma MCP remains parent file/node. Never the Hermes `computer_use` skill. Children never receive cua-driver or chrome-devtools MCP. Children never receive chrome-profile or `rig_cu_*`.
Parent may call BrowserSkill only when this repo `[browser-skill] enabled=true`, machine `~/.rig/browser-skill.json` opt_in=true, `bsk` on PATH, and the extension is connected, via Rig MCP `rig_bsk_status` / `rig_bsk_session` / `rig_bsk_observe` / `rig_bsk_act` / `rig_bsk_confirm` (`bsk session start --json`, optional `--no-focus`; retain `session_id`; `--session` on every scoped command; `session stop` with positional ID; observe → one click/fill/press on a fresh `@eN` ref → confirm; `rig_bsk_navigate` plus explicit tab list/borrow/return). nonempty `status.browsers` is connected. Never run `bsk install-skill`. Install is a Cua-style ask (default No). Website + real cookies → BSK. Native / canvas px → Driver. Neither effective → chrome-devtools. One backend per turn. Children never receive `bsk` or `rig_bsk_*`.
<!-- rig:endsection -->

<!-- rig:section launching -->
## Call another CLI

1. Prepare brief TEXT (do not mkdir or write `.rig/jobs/<id>/brief.md` before MCP launch; the tool creates that path). Start with: you are a worker, not the orchestrator; first Rig operation is `rig_job_inbox`; do not spawn codex, grok, claude, cursor, opencode, omp, pi, or agy; do only the files and changes in the brief; do not hunt extra updates; print a short summary; stop. Implement briefs MUST list files to modify, what to change, what not to change, and acceptance. If the parent used a skill the writer must follow, put the absolute `SKILL.md` path in the brief (not a slash command name). Parent already did Figma / computer-use / chrome: put artifacts; tell the child not to use those tools. Do not spawn "go find and fix". Explore/gather briefs may say what to find; they do not need a file-edit list.
2. MCP `rig_pick` with `role` (bash fallback: `pick=$(rig pick implement --case "<task>" --json)`) then MCP `rig_job_launch` with that brief TEXT plus files/access/worker/model/effort and owner credentials. Do not block this turn on the wrapper. Shell `run-worker.sh` is human/internal fallback only — that path may write `.rig/jobs/<id>/brief.md` first, then:
   `RIG_LIVE=1 RIG_ROLE=<kind> RIG_MODEL=<model> RIG_EFFORT=<effort> RIG_JOB_FILES_JSON=<JSON-array> RIG_ACCESS=<read-or-write> "${RIG_HOME:-$HOME/.rig}/scripts/run-worker.sh" <worker> <id> .rig/jobs/<id>/brief.md`
3. One normal blocking MCP `rig_job_wait` for observable wrapper work (no timeout), until ASK, result, cancellation, or an explicit reconciliation outcome. Adaptive workflows: `rig_workflow_wait` (COORDINATION, ASK, unconfirmed/attention; sibling node status). After wait returns, inspect `next_parent_action` (`accept` / `resolve` / `reconcile` / `allow_or_deny` / `advance`); re-wait only while nodes are actually `running` or `ask`. After implement+verify ok, one wait on wrapper review+seed IDs together (`ids`) only when file AND resource disjoint. Native agents use their host's wait/interrupt and authenticated completion. Do not parse a TUI. If MCP wait errors or the transport drops the tool, take one bounded `rig job wait ID --timeout 0` snapshot and inspect/reconcile. Never blindly re-wait, and never use this fallback after explicit cancellation.
   - ASK / status `ask`: **you** answer MCP `rig_job_allow` or `rig_job_deny`. Safe worker work (read/edit/test/ssh gather/git) → allow. Destructive/prod/secrets → deny or ask the user. Then wait **once** more (no timeout; same ids).
   - exit 0: child finished ok
   - spawn never started: **one** re-pick with `--exclude <dead worker>` (MCP `rig_pick` `exclude`, bash `rig pick --exclude`). Same brief, new job id. Last-resort: opencode, omp, pi, agy, codex, cursor. One fallback per task. Do not retry as Sol, Astra, or Fable. Do not spawn a worker whose harness flag is false. Timeout does not unlock grok.
   - child ran and the patch failed / timeout / stale: escalate. Do not vendor-shop.
   - exit 124: only if you passed `--timeout` and the job was still running when the cap hit. Do not pass a timeout in the normal path.
4. Never kill, close, finish, or replace a job because it is asking for permission. The same Claude job continues after you allow. Explicit user cancellation follows the cancellation protocol above; only confirmed termination permits close.

Parent findings in the brief: record checked facts as findings (verified with evidence locations, otherwise hypothesis), decisions (or an explicit empty list), per-file changes, reading_order entrypoints and unknowns so the child does not repeat discovery. With `rig_task_prepare`, launch the returned brief unchanged together with files, acceptance_contract and preparation. When a finding's claim can be checked by running something, give it a read-only `probe` (argv, cwd, expect_exit) and run parent-only `rig_task_probe` before preparing: it stores a receipt and returns the draft with `probe_receipt`, and the brief then marks that finding `verified, probed`. `rig_task_prepare` never executes a probe and refuses a stale receipt. Do not mark a finding verified because a probe was written; mark it verified because the probe was run and you read the result. List the finding ids a decision depends on in `based_on`, and resolve `finding-unprobed` and `hypothesis-unverified` gaps before low-effort execution.

Child with Findings/Reading order: start from them, read the affected code and validate each assumption before editing; hypotheses are unconfirmed. On mismatch or missing data, broaden reading only within the admitted files and references. Report contradictions, scope or contract problems with `rig_job_coordination_request` (or `rig_job_ask`) and stop that part. Never re-route yourself, expand scope, retry or cancel work.

Live child: `RIG_LIVE=1`. Default wrapper is dry-run.

Codex sandbox must allow writing `$HOME/.grok` (and `$HOME/.claude` / `$HOME/.cursor` / `$HOME/.opencode` / `$HOME/.omp` / `$HOME/.pi` / `$HOME/.gemini` if used) plus outbound network, or the child fails with `FS_PERMISSION_DENIED` creating a session. `rig setup` adds those writable roots.
<!-- rig:endsection -->

<!-- rig:section providers -->
## Child commands

Exact argv lives in `run-worker.sh`. Pass `RIG_MODEL` and `RIG_EFFORT` from MCP `rig_pick`. Defaults if unset: Codex `gpt-6-luna` low, Grok `grok-4.7` high, Claude Code `claude-sonnet-5-5` medium, Cursor `composer-2.5`. Explore: Codex `gpt-6-luna` low; mini writes: Codex `gpt-6-luna` low. Cheap Claude: `claude-haiku-4-5-20251001` low, Cursor `composer-2.5-fast`. Hard/review Claude Code: `claude-opus-5-5` high. Cursor hard `cursor-grok-4.6-high`; Cursor review `claude-opus-5-5-thinking-high`. Cursor has no `--effort` flag. Haiku cheap jobs record `low` on the board but do not pass `--effort` into Claude Code (Haiku print-mode hangs). OpenCode / OMP / Pi / agy / Devin smart profiles require exact selectors or declared aliases confirmed by the CLI catalog (cache `~/.rig/cache/model-catalogs.json`); legacy mode retains its older resolver. Never Sol/Astra/Fable. OpenCode preference: cheap `openai/gpt-5.4-mini` `--variant minimal`, implement `openai/gpt-6-luna` `--variant high`, hard/review `openai/gpt-5.6-terra` `--variant max`. OMP/Pi preference: cheap `grok-4.5` `--thinking low`, implement/hard `grok-4.6` `--thinking high`, review `claude-opus-5-5` `--thinking high`. agy preference: cheap `gemini-4-hydrogen-low` `--effort low`, implement `gemini-4-hydrogen-high` `--effort high`, hard `gemini-4-neon-high` `--effort high`, review `gemini-4-carbon-high` `--effort high`. Devin (child-only): exact `swe-2-medium` explore/mini/bulk, `swe-2-high` implement, `swe-2-max` hard/review. Never swe aliases, SWE-1.x, Fusion, or defaults.

Cursor child is print-mode `stream-json` with `--force --trust`. Do not use `--worktree` (edits must land in this repo). Binary is `cursor-agent`, not a random `agent`. Grok Bot.app cannot be spawned.

OpenCode child is `opencode run --format json --dir $REPO --auto`. OMP child is `omp -p --mode json --cwd $REPO --approval-mode write` (not `--auto-approve`). Pi child is `pi -p --mode json --approve`. agy child is `agy -p` with `--output-format json --mode accept-edits --print-timeout ${TIMEOUT_SECS}s --disable-slash-commands`. Devin child is `devin --print --prompt-file $BRIEF --model $MODEL --permission-mode accept-edits --respect-workspace-trust true`. No `--dangerously-skip-permissions`, `--permission-mode dangerous`, Fusion, or `devin cloud`. Devin injects job-scoped Rig stdio MCP into `.devin/mcp_config.local.json` (restore existing or remove created) and refuses a second Devin job in the same repo. Headless shell uses a scoped `permissions.allow` `command(*)` for the job, restored after. JSON `denied_actions` is a fail even if agy exits 0. Default preferences put OMP before Pi.

Claude Code child is print-mode `stream-json` (not buffered `json`), `acceptEdits`, print prompt last argv, no `--bare` (that drops OAuth), no `--dangerously-skip-permissions` (org managed settings can disable bypass). Anthropic remote deny rules like `Bash(eval $(wget*))` are invalid nested parens; they print to stderr and are skipped. `rig jobs` / `rig tui` hide that noise.

A Claude child with no TTY cannot click Allow. When it needs permission, the job status becomes `ask` and MCP `rig_job_wait` returns ASK. The parent answers MCP `rig_job_allow` / `rig_job_deny` — that is the interaction. Do not ignore it. Do not close the job. Do not spawn Grok/Codex/Cursor/OpenCode/OMP/Pi/agy instead. The work timeout pauses during `ask` and restarts after allow, so a slow allow does not kill the child. There is no Claude-style allow loop for agy.

Safe → allow: read, edit, test, ssh/gather, git status/diff/add/commit. Ask the user only for force-push, prod deploy, rm -rf outside the repo, or secrets. Human TUI: `y` / `n`.

Normal CLI wait when MCP is missing before waiting:

```bash
rig job wait <id>                  # one normal wrapper wait; exit 2 = ASK
rig job wait <id1> <id2>           # wait-all after parent acceptance (review + seed)
```

Transport recovery after a dropped/failed wait: `rig job wait ID --timeout 0` once, then inspect/reconcile. Explicit cancellation never re-waits, re-picks, or drains queued work.

```bash
rig job allow <id>                 # safe worker work — child continues
rig job deny <id> --reason "..."   # destructive / prod / secrets
rig job cancel <id>                # durable intent; stop confirmation remains separate
```
<!-- rig:endsection -->

<!-- rig:section maintenance -->
## After a run

Overwrite `.rig/STATE.md` with job id, worker, status, summary.
If there is one standing fact, MCP `rig_memory_add`. Do not edit MEMORY.md by hand. Bash fallback if MCP is missing: `rig memory add "one standing fact"`.

For an outdated fact, parent reads `rig_memory` structured sha256/facts, then uses `rig_memory_replace` or `rig_memory_remove` with that expected_sha256 and the exact selected fact. Stale hashes require rereading; never silently retry against changed memory. These two tools are parent-only.

Skip if there is no fact. The command drops duplicates and caps the file at about 120 lines. No transcripts.

Upgrade/rollback: stop new admissions, finish or cancel existing work, confirm stopped, accept or close scopes, preserve data (queue text, credentials, workflow spec/state/events, reservations). Update every launcher and managed source skill/protocol, then fully restart all parent/MCP sessions before admitting work. Never run mixed-version admission writers. Combined rollout with wait-cancel follows that sequence. Compatible controller rollback preserves `[orchestration] mode` and all data; incompatible versions require a separate reviewed migration.

Preserve worker/cap values, memory, custom agent overrides and unrelated AGENTS content. Prior-revision jobdata remains readable after rollback. Runtime rollback never deletes data.

Safe runtime updates are explicit: `rig update --revision FULL_COMMIT_SHA --dry-run`, then the same revision without `--dry-run`. In a terminal, bare `rig update` guides you through resolving official `main` to one full SHA, shows the dry-run preview, and asks before applying. Without a TTY, it prints the exact commands and exits 2 before any network access. The controller checks versioned compatibility and owned-file hashes, never runs setup/optional installers, and never migrates data or changes configuration. `rig update --rollback` restores only the previous successful controller transaction. Legacy/unversioned installs move to safe updates through an explicit `--migrate` bootstrap into a new root with private backup, reviewed setup/no optional installs, and fresh provenance; `--restore-migration` handles recovery and preserves live ownership safeguards. A pending update blocks new admissions and leases; use `rig update --status`, then `rig update --recover`. Never delete the marker or kill processes to bypass checks; fully restart parent/MCP sessions afterward.
<!-- rig:endsection -->
