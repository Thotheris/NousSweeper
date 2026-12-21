# NousSweeper implementation plan

Companion to `docs/ROADMAP.md`. The roadmap defines phases and exit gates;
this plan defines how to build them: seams, Phase 1's actionable steps in
full, later phases at the level needed to start, test scenarios, and
dogfooding. Nothing here claims code exists — the repository currently
contains research notes only.

> **All numeric targets in this plan are provisional only** (percentages,
> counts, durations, caps, sample sizes): planning targets to be
> baselined/recalibrated on dogfood measurements, not contractual
> guarantees. Merge is off by default; optional automatic merging is a
> Phase 6 capability under a separate grant (see Phase 6 below).

## Architecture seams (all phases)

Keep these boundaries strict; most Phase 1 pain comes from getting them
right once.

| Seam | Responsibility | Must never |
|---|---|---|
| **Sources** | Read local Git and GitHub (App) observations into one normalised evidence shape | Write anywhere; hold credentials beyond the App installation token |
| **Evidence store** | Append-only local ledger: observations, revisions, timestamps, freshness | Be overwritten by search results; store secrets/raw transcripts |
| **Policy/authority** | Decide what an observation entitles the operator/agent to do, per phase and per-repo opt-ins | Treat Kanban state, labels, search hits, or prose as permission |
| **Orchestration** | Hermes Kanban lifecycle for work items (Phase 2+) | Own evidence or grant authority |
| **Memory/search** | Rebuildable index over git + ledger (FTS5 baseline; QMD only if trial passes) | Be the source of truth for history or permission |
| **Execution** | Isolated checkouts, patch generation, test runs (Phase 3+) | Touch the operator's tree or GitHub before Phase 4 promotion |
| **Surfaces** | CLI (first), then read-only dashboard/TUI and read-only MCP | Be the only place a capability exists |

Cross-cutting rules:

- **Re-read live state before acting.** Any future write re-reads GitHub
  and local git immediately beforehand; queued/stale plans are rejected
  if head/base/body moved (the ClawSweeper exact-review lesson).
- **Freshness is data.** Every evidence record carries `observed_at`,
  source revision(s), and a computed freshness status. Stale items are
  labelled, never silently refreshed in place.
- **Park, don't loop.** Repeated drift/incompatibility parks an item for
  human release (changed head/base/body, explicit re-review, or policy
  epoch change) — never timed auto-retry. Default cap: 3 drift requeues.
- **One home per fact.** A fact lives in git, the ledger, or Kanban —
  referenced by id elsewhere, never copied into prose as truth.

## Phase 1 — Observation: actionable steps

### 1.0 — Audit reuse and prove coexistence before connecting Hermes

Read the [Hermes inventory](../research/hermes-reuse.md) against the selected upstream release. For each planned integration, exercise the public upstream facility first and document the missing behavior before implementing anything overlapping. Repeat on upgrades. Use the [runtime contract](adr/0003-private-hermes-runtime.md).

Test with a disposable personal installation containing sentinel config, skills, provider variables, a running gateway and a Kanban task. Put a recording decoy `hermes` first on PATH. Run setup, review, restart, upgrade and uninstall for NousSweeper. Require no decoy calls, no personal files read or changed, no shared sockets, tasks, sessions or service restarts, and continued operation of the personal gateway. Repeat without personal Hermes, with a missing managed executable, and with a symlink pointing into personal state. Unsafe configurations must block agent work without fallback; static inspection remains available.

Phase 1 is the foundation; details below are sized so a single developer
can start immediately. Steps are ordered; each ends with its own check.

### 1.1 Repository skeleton and CLI contract

- Python package, `pyproject.toml`, single entry point (`noussweeper`).
- CLI-first: subcommands per capability, stable exit codes, `--json`
  machine-readable output everywhere `--human` output exists.
  - Exit codes (initial contract, documented in `--help`): `0` ok/clean,
    `1` findings present, `2` stale/drift detected, `3` could-not-observe
    (missing repo, auth, network for required source).
- Config: one TOML file, per-repo sections; secrets only by env var or
  OS keychain reference — never committed, never logged.
- Logging: structured, secret-scrubbing filter from day one (scrub
  tokens, credentialed URLs, `Authorization` headers).

*Check:* `noussweeper --help`, `noussweeper observe --help` work;
`observe` on a non-repo path exits `3` with a clear message.

### 1.2 Local Git source (no network, no credentials)

- Wrap `git` (plumbing, read-only commands only: `rev-parse`, `log`,
  `diff`, `status --porcelain` for information, never mutation).
- Normalised observation record per item: repo path, watched ref, head
  SHA, base SHA (if PR-like context supplied), changed files, commits
  since base, `observed_at`, source=`local`.
- Working-tree state reported as observed (dirty/clean, ahead/behind),
  never modified, cleaned, or "helpfully" stashed.

*Check:* run against a fixture repo with known history; JSON output
matches expected SHAs/files exactly; repo `git status` before/after is
identical.

### 1.3 GitHub source via GitHub App (read-only)

- GitHub App, installation-scoped, read-only permissions:
  issues (read), pull requests (read), checks/statuses (read),
  metadata (read). No write permissions requested — absence enforced by
  the App manifest, not just by code discipline.
- Pagination and rate-limit handling; ETag/conditional requests where
  available; every record carries head/base SHA + `observed_at` +
  source=`github`.
- CI evidence: check runs and conclusions per head SHA (a conclusion
  bound to a superseded SHA is reported as such).
- Local-only mode: with no App credentials, GitHub source is disabled
  and the run says so — it never fails wholesale.

*Check:* against a test installation on a fixture repo, observed PR
head/base SHAs and check conclusions match the GitHub UI/API; App
permission audit shows zero write scopes.

### 1.4 Dedup

- Cluster keys, in priority order: same PR head SHA; explicit links
  (issue ↔ PR cross-references); same underlying issue referenced by
  multiple PRs; title/body similarity as a *suggestion* requiring
  operator confirmation, never an automatic merge of distinct heads.
- Output: clusters with member ids, cluster key/reason, and a
  representative item. Distinct head SHAs are never auto-merged without
  an explicit link (roadmap gate).
- Dedup is a view over evidence: member records are never rewritten.

*Check:* labelled fixture corpus (known duplicates, known non-duplicates,
superseded heads) reproduces expected clusters; precision ≥ 90% (provisional target) with
0 false merges of distinct unlinked heads.

### 1.5 Evidence store and reporting

- Append-only local ledger (SQLite is fine) keyed by observation id;
  records are content-addressed where practical (source + revision +
  observed payload hash).
- `noussweeper observe <repo>` → human report + JSON; `noussweeper show
  <observation-id>` re-renders a past observation with its freshness
  recomputed against current revisions.
- Freshness: at render time, compare recorded head/base SHAs with
  current ones; mark `current | stale | superseded | source-unavailable`.

*Check:* re-running on unchanged revisions yields identical JSON
(excluding timestamps); moving a fixture branch head flips affected
records to `superseded` and nothing else changes.

### 1.5a Configurable AI review with cost consent (within Phase 1)

- Real model calls, no stub/placeholder path: a provider-client seam
  calls the operator-configured model for the review role and returns
  structured findings (summary, risks, suggested next actions) attached
  to the observation/evidence record. Failures (provider error, timeout,
  malformed output) degrade to "AI review unavailable" on that record —
  never to a fabricated finding, and never blocking plain observation.
- Configuration (TOML, per repo): `[ai_review] enabled`, `provider`,
  `model`, fallback model (optional), `max_calls_per_run`,
  `max_cost_per_run`, `max_cost_per_day` (ceilings provisional; see
  roadmap note). No silent inheritance from other roles.
- **Cost consent, checked before any spend:** AI review runs only if
  (a) it is enabled and a model is configured, and (b) consent is on
  record — a per-repo config consent and/or an explicit per-run flag
  (e.g. `--consent-ai-review`/env equivalent); interactive CLI runs show
  the estimated scope (items to review, ceiling) before calling. The
  consent basis (config vs per-run) and ceiling snapshot are written to
  the ledger. Withholding consent, missing model, or an exhausted
  ceiling ⇒ zero AI calls, and the report states AI review was skipped
  and why.
- Accounting: every call records provider, model, prompt/skill version,
  input-evidence ids/revisions, token/usage counts, and cost; running
  totals are checked against ceilings *before* each call, not after.
- Read-only boundary: AI review produces findings in the evidence
  record only — no GitHub comments, reviews, labels, or tree writes
  (consistent with the Phase 1 GitHub App being read-only).

*Check:* (i) with consent withheld, a fake-provider test rig records 0
calls and the run still exits normally with "AI review skipped"; (ii)
with consent + tiny ceiling, calls stop at the ceiling and the excess
is reported, not spent; (iii) with consent + adequate ceiling, findings
land on the evidence records with full provider/model/usage/cost
accounting; (iv) provider forced to error ⇒ observation succeeds, AI
section marked unavailable.

### 1.6 Phase 1 test suite and dogfood corpus

- Fixture repos built by script (deterministic histories): clean repo,
  PR with failing CI, superseded PR head, duplicate issue/PR cluster,
  dirty tree, branch moved mid-observation.
- Canary-secret repo: planted fake tokens in files/commits to prove
  scrubbing (none may appear in any output, ledger row, or log).
- Dogfood: run Phase 1 against NousSweeper's own repository (and one
  small real OSS repo) weekly; findings reviewed by the operator;
  corpus labels updated from operator judgement.
- Read-only harness: snapshot `git status`, refs, and (fixture) GitHub
  state before/after every test; any delta fails the test.

*Check:* full Phase 1 suite green with network disabled for local-path
tests; roadmap Phase 1 gates measured and recorded.

### Phase 1 build order

```text
1.1 skeleton/CLI/config/logging ──► 1.2 local Git source
        │                                  │
        │                                  ▼
        └──► 1.3 GitHub App source ──► 1.4 dedup ──► 1.5a AI review (consented)
        │                                            │
        └────────────────────────────────────────────▼──► 1.5 store/report
                                                              │
                                                              ▼
                                                    1.6 tests + dogfood
```

1.2 and 1.3 can be built in either order; 1.4 needs both shapes; 1.5 is
thin once 1.2–1.4 emit the normalised record.

## Phase 2 — Orchestration & Memory: build sketch

Start only when Phase 1 gates pass.

1. **Kanban integration.** Hermes Kanban board per repo (or one board,
   repo-tagged tasks); `observe` gains `--to-kanban` creating deduped
   `triage` tasks idempotently (one task per cluster; re-runs update,
   never duplicate). Dispatcher/heartbeat per upstream Hermes defaults;
   stale-claim reclaim on by default.
2. **Role/model config.** `[roles.observation] model = …`,
   `[roles.triage]`, `[roles.review]`; fallback chains allowed, silent
   inheritance not. Every agent action writes a ledger event:
   `(task, role, model, skill_version, inputs-hash, outputs-hash, when)`.
3. **Memory v1 (baseline first).** SQLite FTS5 over: (a) tracked-text
   snapshot at approved revisions, (b) ledger event summaries.
   Present-vs-past modelled from day one: index entries keyed by
   `(commit/tree-ish, path, content-hash)`; revision traversal enumerates
   intermediate commits, including later-reverted edits. Index lives
   outside the checkout; rebuildable from git + ledger at any time.
4. **QMD trial.** Isolated per-project index outside the checkout;
   allowlisted, secret-screened ingestion only; disable QMD's network
   features. ≥ 30 known-answer questions (identifiers, renamed symbols,
   concepts, cross-file behaviour, prior rejected fixes, agent outcomes)
   scored recall@5 vs `rg` and FTS5 on the same corpus, plus measured
   refresh cost. Pre-register the adoption margin before running.
   Either outcome (adopt/reject) is a successful trial; unmeasured
   adoption is failure. (See `research/repository-memory.md`.)
5. **Opt-in working edits (recording only).** Ledger schema gains
   edit/proposal records so Phase 3 activity is memory-visible; no edit
   execution yet.
6. **Read-only dashboard/TUI, then read-only MCP.** Dashboard reads the
   ledger + Kanban + index; MCP exposes the same queries
   (`observe`, `search`, `tasks`, `evidence`) with **no** mutating
   tools. CLI parity is tested: every dashboard/MCP datum is
   reproducible from CLI JSON.

## Phase 3 — Ghost Mode: build sketch

1. Isolated checkout via `git worktree`/clone into a scratch area keyed
   by task id; base SHA pinned at claim time.
2. Executor lane runs the patch attempt; commands, exit codes, stdout/
   stderr (scrubbed, size-capped) captured into the evidence bundle.
3. Bundle stored in ledger; viewer (CLI first: `ghost show <id>`,
   `ghost discard <id>`) renders patch + tests + provenance, with
   applicability rechecked against current base at render time.
4. Discard removes the isolated checkout and any NousSweeper branches;
   the ledger keeps the attempt record (that's the point of memory).
5. Feature flag per repo, default off; flag-off ⇒ executor code
   unreachable from CLI/dashboard/MCP (tested).

## Phase 4 — Governed Development: build sketch

1. `ghost promote <id>` (explicit, single-patch) → re-read live GitHub →
   create **draft** PR via App (now requesting the minimum PR-write
   scope, separate manifest revision) → PR body built from evidence
   bundle, links to ledger ids.
2. Labels/assignees only from operator config; `noussweeper pr close
   <n>` reverses NousSweeper's touches and records closure.
3. Guardrails in code, not convention: draft=true hardcoded at creation;
   no merge/ready call sites exist in this phase to accidentally invoke
   (automatic merging, if ever enabled, is Phase 6's separate grant —
   see below). Change class is operator-selected per promotion:
   refactoring is optional, not required.

## Phase 5 — Continuous Maintenance: build sketch

1. CI watcher: poll/watch check completions on watched branches;
   failure → Kanban `triage` → Phase 3/4 loop under attempt/spend caps
   and quiet windows; drift park after ≤ 3 requeues.
2. Research (optional): pluggable decider interface
   (`arXiv/Jev | custom | off`); decider emits scored proposals with
   sources into `triage`; operator acceptance is a normal Kanban act.
   No decider ⇒ no research tasks.
3. Skill auditor: inventory skills in use (name, version, last-used,
   grants), diff against policy expectations, file findings as Kanban
   tasks. Enabled only after Phase 4 dogfood gate. Auditor files
   tasks; it never edits skills.

## Phase 6 — Controlled Autonomy: build sketch

1. Grant model in ledger: `(repo, action-class, ceilings, expiry,
   granted-by)`. Policy engine checks grant before every autonomous
   action; no grant ⇒ Phase 4/5 human path.
2. Dispatcher checks revocation each cycle; revoke ⇒ park in-flight,
   stop new claims, record everything.
3. **Optional automatic merging (off by default, separate grant):**
   merging is a distinct action class granted separately, scoped by
   `(repo, change-category, ceilings, expiry, granted-by)` — a general
   autonomy grant never implies it, and the default (absent grant) is
   no merge. The merge executor may merge only when, at merge time and
   re-read live from GitHub: (a) the separate merge grant is unexpired
   and in scope for that repo+category; (b) independent review is on
   record — approval by a reviewer independent of the authoring
   agent/model (human or separately configured review role; self-approval
   rejected in policy evaluation); (c) live head/base/tree SHAs still
   match the reviewed+CI-tested revisions (any drift ⇒ abort, no merge);
   (d) required CI is green on that live head; and (e) branch protection
   is satisfied (required checks/approvals, no blocking requirements —
   determine from live protection/ruleset state, never from cached
   prose). Every check result is written to the ledger before the merge
   call; a failed check leaves the PR untouched for a human. Revoking
   the merge grant is independent of other grants and takes effect on
   the next dispatcher cycle. Tests assert the negative space: with the
   grant off (default), expired, wrong category, self-approved, drifted,
   red/stale CI, or protection unmet, the merge client method is never
   invoked.

## Test scenarios (cross-phase highlights)

Phase 1 scenarios (must pass before Phase 2 starts):

| # | Scenario | Expected |
|---|---|---|
| T1.1 | Observe clean local repo, network off | exit 0/1 per findings; JSON complete; tree/refs unchanged |
| T1.2 | Observe fixture PR (GitHub) with failing CI on head SHA X, head now Y | finding bound to X, marked superseded; exit 2 |
| T1.3 | Duplicate cluster: 3 issues + 2 PRs, one linked issue | one cluster, members intact, distinct unlinked heads not merged |
| T1.4 | Canary tokens in commit messages/files | 0 canaries in stdout, JSON, ledger, logs |
| T1.5 | Branch moves during observation | run reports drift for affected items, never presents stale as current |
| T1.6 | No GitHub credentials | local observation succeeds; output states GitHub source disabled; exit not 3 for local part |
| T1.7 | Re-run unchanged | byte-identical JSON except timestamps; 0 ledger duplicates |
| T1.8 | Dirty working tree | reported as observed; tree untouched |

Later-phase scenarios (written when the phase starts, gates from the
roadmap):

- T2: re-running `observe --to-kanban` 10× creates exactly 1 task per
  cluster; role without model leaves task `blocked` with reason, never
  borrows another role's model. QMD trial questions scored blind against
  baselines.
- T3: Ghost run in operator-dirty repo; discard leaves tree, refs, and
  worktree list exactly as before. Base advances mid-run ⇒ bundle
  flagged stale.
- T4: promote creates draft only; PR body contains bundle links;
  `pr close` removes NousSweeper labels; promoted stale patch refused.
- T5: CI flaps 5× in 10 min ⇒ quiet window + park, ≤ caps; decider off ⇒
  zero research tasks; auditor inventories 100% of active skills.
- T6: grant expired/revoked mid-flight ⇒ work parks, 0 post-revoke
  actions. Auto-merge: default-off and each guard flipped independently
  (no merge grant; wrong repo/category grant; self-approval only; head
  drift after review; CI red/stale on live head; branch protection unmet)
  ⇒ merge client never invoked and PR untouched; only with separate
  grant + independent review + live-revision match + green CI +
  satisfied protection does a (fixture) merge proceed, fully ledgered.
- T1.9 | AI review: consent withheld / ceiling exhausted / provider error | 0 calls when no consent or ceiling hit; observation still succeeds; skip/unavailable stated with reason; with consent+ceiling, findings carry provider/model/usage/cost |

## Dogfood plan

1. **Phase 1:** Observe NousSweeper itself and one small operator-chosen
   OSS repo. Operator labels a dedup/freshness sample; labels become the
   regression corpus.
2. **Phase 2:** Kanban + memory run on these repos read-only; known-answer
   question set built from real operator questions during this period.
3. **Phase 3:** Ghost attempts on NousSweeper issues/test failures;
   operator rates patch usefulness (adopt/discard + reason recorded).
4. **Phase 4 gate:** first real governed PR lands on NousSweeper via a
   Ghost→draft-PR path, human-reviewed and human-merged (refactoring is
   an optional change class, not a required one). Phase 5 does
   not start until this happens.
5. **Phase 5:** Continuous maintenance on NousSweeper itself (its own CI)
   before any other repo. Skill auditor runs on the skills NousSweeper
   used to maintain itself.
6. **Phase 6:** ≥ 30 days Phase 5 on NousSweeper with clean grant
   accounting before any scoped autonomy elsewhere. Merge stays off by
   default at every step; optional automatic merging is enabled, if at
   all, only per-repo/per-category under Phase 6's separate grant and
   checks — first on a designated test repo, never by default.

## Sequencing and risks

- **CLI before dashboard/TUI, always.** If a capability can't be driven
  from the CLI with JSON output, it doesn't go in the TUI.
- **FTS5 baseline before QMD.** The trial compares against a working
  baseline; QMD is an optimisation decision, not a foundation.
- **GitHub App manifest is the read-only enforcement** in Phases 1–3;
  code discipline alone is not a gate.
- **Hermes version pinning:** Kanban semantics evolve; pin the Hermes
  version per NousSweeper release and re-verify claim/lease behaviour on
  upgrade (treat upstream upgrades like a mini Phase 2 gate).
- **Deferred, explicitly:** multi-host federation, GitHub Enterprise,
  continuous post-completion monitoring, in-place comment leases —
  revisit only after single-host dogfood proves the need.
- **Retirement path:** any capability failing its roadmap gate twice is
  removed (code + config + docs), following the ClawSweeper precedent in
  `research/clawsweeper-retirement.md`, rather than kept half-governed.
