# Maintenance lifecycle: ClawSweeper review vs Hermes Kanban

**Scope.** Compare ClawSweeper's current review and guarded apply workflow ([repair was retired](clawsweeper-retirement.md)) with Hermes Kanban. **[V]** primary-source findings, **[P]** proposal, **[U]** open decisions.

## ClawSweeper: three paths, one exact-review step [V]

- Paths: exact event review (one item), hot intake (new/recent), normal backfill (due backlog); shared storage/apply, separate throughput. Cadence is per-repo (e.g. `openclaw/openclaw` hot `*/5`, normal min 9/29/49, apply q15m); target-dispatcher sweep is a 5-min fallback. No global cadence. ([scheduler](https://github.com/openclaw/clawsweeper/blob/main/docs/scheduler.md), [limits](https://github.com/openclaw/clawsweeper/blob/main/docs/limits.md))
- Exact events: content changes (edits, PR synchronize) update desired revision; label changes never trigger exact review; bot label churn ignored. ([dispatcher](https://github.com/openclaw/clawsweeper/blob/main/docs/target-dispatcher.md))

## Quiet period; when auto-review stops [V]

- First PR review waits 10 quiet minutes (`EXACT_REVIEW_INITIAL_PR_QUIET_MS`) of stable head/title/body/draft. Meaningful changes restart it (incl. webhook-less); comments/labels don't; no max-wait shortcut. Explicit requests bypass. Plus 90s dispatch debounce (max 3m); ≥2 completions/hour → 10m active-churn wait (max 15m).
- After one completed canonical PR review, ordinary events and scheduled scans **cannot re-review**. An explicit request such as `@clawsweeper re-review` is required. Durable `exact_review_pull_request_answers` survives restarts/report replacement; failed/stale attempts don't consume the first answer. Issues keep ordinary cadence. ([limits](https://github.com/openclaw/clawsweeper/blob/main/docs/limits.md))
- Cohorts: maintainer items before 2026-10-15 03:50 UTC are request-only for first review; newer treated like everyone else's. Draft/oversized gates remain. ([README](https://github.com/openclaw/clawsweeper/blob/main/README.md))
- `stop` adds `clawsweeper:human-review`, preventing further automatic handling; failed label write fails command.
- Parked, no timed retry: `source_incompatible`, `scanner_refused`, `source_drift_loop` (after 3 drift requeues) — released only by changed head/base/body, later verified explicit re-review, or retry-policy epoch change; replaying old commands/runs never releases.

## Leases, rechecks, evidence, isolation [V]

- Lease tuple (id/item/revision/run) checked at claim, pre-generation startup, and heartbeat. Superseding revision revokes lease; old worker gets 409 and kills its local process (GitHub run-id cancel deliberately unused — can't distinguish rerun). Duplicates can't kill sole owner. Expiry/orphan recovery for separate and in-place comment leases.
- Rechecks: intake binds live head/base/draft/body before lease snapshot; admission/publication recheck repo/number/URL; every mutation rechecked live immediately before applying. Review proposal-only; Codex has no write credentials during review.
- Evidence: `records/<slug>/items/<n>.md` (decision, evidence, snapshot hash). Apply reads decisions only from typed `review_record`; missing/unreadable → fresh review (`skipped_changed_since_review`), never inferred from prose.
- Isolation: the [review permissions profile](https://github.com/openclaw/clawsweeper/blob/main/.github/actions/setup-codex/review-permissions.toml) restricts filesystem writes and network destinations. The [review setup](https://github.com/openclaw/clawsweeper#safety-model) tests denied checkout writes, disallowed destinations and host loopback access. This is a review environment, not proof of safe arbitrary test execution.

## Hermes Kanban: states, claim, terminators [V]

([kanban](https://github.com/NousResearch/hermes-agent/blob/main/apps/docs/content/en/user-guide/features/kanban.md), [worker lanes](https://hermes-agent.nousresearch.com/docs/user-guide/features/kanban-worker-lanes))

- States: `triage|todo|ready|running|blocked|review|done|archived`. Kanban owns lifecycle truth; lanes execute, never own it.
- Claim: dispatcher (default 60s, in-gateway) promotes `todo→ready` when parents `done`, atomically claims, spawns assignee, reclaims stale/crashed (PID gone), reaps post-run workers. Liveness via `kanban_heartbeat`.
- One terminator per claim: `kanban_complete`→`done`; `kanban_request_review`→same-card `review` (approve completes, `kanban_request_changes` returns to implementer, no block-loop accounting); `kanban_block` (dependency→`todo` auto-resume; `needs_input|capability|transient`→human; repeats escalate to `triage`).
- For cards with a [PR completion contract](https://hermesagent.com/docs/user-guide/features/kanban#pr-completion-contracts), `complete_task` re-reads PR head/base and required checks on the exact revision. Missing, pending, failed, stale or neutral required evidence, zero-run acceptance or unreadable policy prevents completion. The terminal write rechecks run/status/contract under one SQLite lock. This check is a snapshot, not continuous monitoring or merge approval. `local-only` cards do not have this GitHub check.
- Isolation: per-board DB/workspace/dispatcher; `scratch` (deleted on completion), `dir:<abs>` (shared, trusted uid), `worktree` (preserved). Single-host trusted-local-user model.

## How to determine state [V]

- ClawSweeper: never from prose/labels/planner offers. Read queue durable facts (completion table, lease tuple/revision, parked reason) + typed `review_record`, then re-read live GitHub before acting; queue rejects already-answered offers.
- Hermes: `kanban_show` + `task_events` (`promoted/claimed/heartbeat/completed/blocked/review_requested/changes_requested/reclaimed/…`). Status is the row, not agent claim or diff.

## Separation for NousSweeper [P]

Use Kanban to track **work** (who owns the task and what happens next), not to grant permissions. NousSweeper records **evidence** (which revision was reviewed, findings, check results) and evaluates **authority** (which actions the operator permitted). An Observation review can finish with a report. It cannot authorize publication. If a PR changes after review, retain the report as history but require new evidence before acting. If the result of a write is unknown, reconcile with the target before retrying it. See [ClawSweeper orchestration](https://github.com/openclaw/clawsweeper/blob/main/docs/orchestration.md) and [action ledger](https://github.com/openclaw/clawsweeper/blob/main/docs/action-ledger.md).

## Recommended deferrals [P]

1. Review-only first; no repair/autofix/automerge/apply-close until evidence plane proven (mirrors post-2026-10-11 ClawSweeper).
2. No continuous post-completion monitoring; completion-time recheck only.
3. Defer multi-host/board federation and GitHub Enterprise (Hermes gate excludes it) until lease/identity semantics settle.
4. Defer in-place comment leases and cache-reuse lanes (throughput optimizations not yet needed).

## Unknowns [U]

Measure how often the quiet window still interrupts active work, how often reviewers request another pass, and how much inference is spent on superseded reviews before tuning defaults.
