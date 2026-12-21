# NousSweeper roadmap

NousSweeper is a standalone, self-hosted Python, Hermes-powered maintenance
agent for existing repositories. GitHub (via a GitHub App) and local Git are
first-class sources. It earns broader authority only by producing checkable
evidence first.

This roadmap is a plan, not a claim that any capability described here is
implemented, working, or proven. No phase unlocks the next by assertion:
each phase has measurable exit gates, and a failed gate keeps the previous,
safer behaviour in force.

## Principles

1. **Read-only first.** Observation never writes to a repository, issue, PR,
   or CI system.
2. **Evidence before authority.** A search hit, Kanban state, label, or prose
   claim never proves a test passed or grants permission. Authority comes
   from re-read live state plus a recorded, scoped operator decision.
3. **Local Git is first-class, GitHub is not the only truth.** A full
   Observation run works on a local clone with no network.
4. **Isolated, reversible edits.** When edits arrive (Phase 3+), they happen
   in an isolated checkout/worktree, produce a patch and test evidence, and
   never silently land in the operator's working tree.
5. **CLI first, then dashboard/TUI.** The CLI is the contract: scriptable,
   exit-coded, machine-readable where it matters. A dashboard/TUI is a
   read-only view over the same data, built only after the CLI proves the
   model. No capability exists only in the TUI.
6. **Merge is off by default, and separately granted.** Phases 1–5 never
   merge. Phase 6 may support optional automatic merging only under a
   separate grant (per repo and per change category), off by default,
   requiring independent review (never self-approval by the authoring
   agent/model), a live-revision recheck, green CI on that live head, and
   satisfied branch protection. There is no blanket “no merge path” claim
   after Phase 5; instead, merge is gated by that separate grant and
   those checks.
7. **No secrets in evidence.** Tokens, raw transcripts, and credentialed
   URLs are excluded from logs, the index, and reports by construction.
8. **Delete deadweight.** Retired paths are removed, not shimmed — the
   ClawSweeper repair-retirement lesson (`research/clawsweeper-retirement.md`):
   an executor that no longer has a governed admission path should not
   linger as reachable code.

## Phase map

```text
1 Observation ──► 2 Orchestration & Memory ──► 3 Ghost Mode
                                                       │
4 Governed Development ◄───────────────────────────────┘
        │
5 Continuous Maintenance ──► 6 Controlled Autonomy (optional auto-merge,
                             off by default, separately granted)
```

Phases are sequential gates, not a timetable. Small Phase-2 items (e.g. the
QMD trial) may be *evaluated* during Phase 1, but nothing depends on their
outcome until their phase gate.

> **All numeric targets in this roadmap are provisional only.** Percentages,
> counts, durations, caps, and sample sizes are planning targets to be
> baselined and recalibrated against dogfood measurements; they are not
> contractual guarantees or fixed pass/fail thresholds until re-confirmed
> for a specific release.

---

## Phase 1 — Observation (read-only)

First gate: [audit Hermes reuse and prove coexistence](IMPLEMENTATION-PLAN.md) with an independently installed Hermes before allowing inference. Repeat the isolation tests on every runtime upgrade.

**Goal.** Produce trustworthy, reproducible evidence about a repository
without changing anything: local and GitHub issues, PRs, and CI.

**Scope**

- Read-only local Git: revisions, changed files, commit history for a
  watched ref.
- Read-only GitHub via GitHub App (installation-scoped, least-privilege
  permissions): issues, PRs (including draft state and head/base SHAs),
  review state, and CI check runs/conclusions.
- Deduplication: cluster issues/PRs that describe the same underlying work
  (same head SHA, linked issues, duplicate signals) so the operator sees
  one item, not five.
- Usage/evidence summary: what was observed, when, at which revisions;
  staleness and drift made explicit (a review of a superseded head is
  labelled superseded, never silently current).
- CLI-first: `observe` produces a human report and a machine-readable
  (JSON) record; stable exit codes distinguish "clean", "findings",
  "stale/drifted", and "could not observe".
- **Real, configurable AI review (with cost consent):** when the operator
  configures it, a real model call (not a placeholder/stub) reviews the
  observed issues/PRs/CI evidence and attaches findings to the evidence
  record. Configuration is per role/model with explicit consent before
  any spend: the operator sets enablement, model, and per-run/per-repo
  call and cost ceilings, and consent is checked (config and/or an
  explicit per-run flag) before the first call. No consent, no configured
  model, or exhausted ceiling ⇒ AI review is skipped and reported as
  such; observation still completes. Every AI review records provider,
  model, skill/prompt version, usage, and cost. AI review is read-only:
  it posts no comments and writes nothing to GitHub or the tree.

**Explicitly out of scope:** any write to GitHub or the working tree,
Kanban task creation, code edits, comments, labels, auto-repair.

**Measurable exit gates** (measured on the dogfood corpus in
`docs/IMPLEMENTATION-PLAN.md`):

| Gate | Target |
|---|---|
| Read-only guarantee | 0 writes observed in test harness (no mutations to repo tree, index, remotes, or GitHub) across the full Observation test suite |
| Offline path | A complete local-only run succeeds with network disabled and no GitHub credentials configured |
| Dedup precision | ≥ 90% of operator-judged duplicate clusters correct on the labelled corpus; 0 clusters merge items with different head SHAs unless explicitly linked |
| Evidence completeness | 100% of findings carry: source (local/GitHub), revision/SHA, timestamp, and freshness status |
| Drift honesty | 100% of findings whose head/base moved after observation are marked stale/superseded, 0 presented as current |
| Reproducibility | Re-running on the same revisions yields byte-identical JSON evidence (excluding timestamps) |
| Performance | Observation of the dogfood repo (≤ 10k commits, ≤ 200 open items) completes in ≤ 60s incremental, ≤ 5 min cold, on the reference machine |
| AI-review cost consent | 0 AI calls are made without configured model + recorded cost consent within ceiling; 100% of AI reviews record provider/model/version/usage/cost; with consent withheld or ceiling exhausted, observation completes with AI review reported as skipped |

**Failure behaviour.** If a gate fails, Phase 1 stays read-only and the
failing capability is fixed or dropped — it does not block *reading*
evidence, but it blocks promotion to Phase 2.

---

## Phase 2 — Orchestration & Memory

**Goal.** Turn observations into tracked, resumable work with a searchable
memory — without yet letting the agent edit code for the operator.

**Scope**

- **Hermes Kanban as lifecycle truth for work** (`triage|todo|ready|
  running|blocked|review|done|archived`): NousSweeper creates/updates
  Kanban tasks from deduped observations; lanes execute, never own state.
  Kanban tracks *work*; it does not grant *permission* (see
  `research/maintenance-lifecycle.md`).
- **Multi-model per role strategies:** observation summarisation, triage,
  review, and (later) patch generation may each use a different model,
  configured per role with fallbacks. Model choice is recorded per task;
  a role with no configured model does no work rather than silently
  inheriting another role's.
- **QMD trial (bounded):** evaluate `tobi/qmd` as one candidate index
  against SQLite FTS5 + `rg` baselines on ≥ 30 known-answer questions,
  per `research/repository-memory.md`. Isolated per-project index outside
  the checkout; allowlisted, secret-screened content only. Adopt only if
  measured gain justifies the extra runtime; otherwise stay on FTS5.
- **Searchable memory of committed revisions and agent activity:**
  git owns committed source; a local, retention-controlled, append-only
  ledger owns agent actions, attempts, model/skill versions, proposals,
  approvals, and verification results. Search is a rebuildable view of
  both — never the source of truth, and its freshness (present vs. past,
  intermediate commits later reverted) is modelled explicitly.
- **Opt-in working edits:** only when the operator enables them per repo,
  and only in an isolated checkout (Phase 3 builds the full Ghost
  machinery; Phase 2 permits the ledger/index to *record* edits made
  there, not to introduce them).
- **Read-only dashboard + MCP:** after the CLI, a read-only dashboard
  (TUI) and a read-only MCP surface expose the same observations, tasks,
  and memory queries. Both are views: no state change is available
  through them in this phase.

**Measurable exit gates**

| Gate | Target |
|---|---|
| Kanban integrity | 0 tasks in `done` without a linked evidence record; 0 duplicate Kanban tasks per deduped observation across re-runs |
| Role/model accounting | 100% of agent actions record role, model id, and skill/prompt version; 0 actions by a role with no configured model |
| Memory recall | On the ≥ 30-question known-answer set, chosen index beats the `rg`/FTS5 baseline on recall@5 by a pre-registered margin, or QMD is rejected and the baseline retained (either outcome passes; an unmeasured adoption fails) |
| History correctness | 100% of sampled queries for "what changed / who / when" resolve to a commit/tree-ish + actor + timestamp, including edits later reverted |
| Secret hygiene | 0 secrets (canary tokens planted in test repos) appear in index, ledger, or dashboard output |
| Read-only surfaces | Dashboard and MCP expose 0 mutating operations before Phase 3; verified by API-surface test |

---

## Phase 3 — Ghost Mode (opt-in, isolated patches)

**Goal.** The agent may propose edits — invisibly to the operator's working
tree and to GitHub — as isolated patches with test evidence, for the
operator to inspect and discard.

**Scope**

- Opt-in per repository, off by default. Enabled Ghost work runs in an
  isolated checkout (never the operator's tree), against a recorded base
  revision.
- Output is a patch + evidence bundle: base/head SHAs, files changed,
  commands run, test results, model/skill versions, cost. Nothing is
  pushed, committed to the operator's branch, or posted anywhere.
- Completion-time recheck: if base or head moved since the patch was
  generated, applicability is re-verified before the bundle is presented;
  a stale patch is labelled stale, never presented as applyable.
- One-shot, no continuous post-completion monitoring in this phase.

**Measurable exit gates**

| Gate | Target |
|---|---|
| Isolation | 0 writes to the operator's working tree, index, or branches across Ghost tests; all effects confined to the isolated checkout + evidence bundle |
| Reproducibility of evidence | 100% of bundles contain base SHA, patch hash, commands, exit codes, and test output; a bundle without them is rejected by the viewer |
| Stale honesty | 100% of patches generated against a superseded base are flagged stale on presentation |
| Operator control | Discarding a Ghost result leaves 0 residue (no branches, worktrees, or Kanban side-effects beyond the recorded attempt) |
| Opt-in enforcement | With Ghost disabled, 0 patch-generation code paths are reachable through CLI, dashboard, or MCP |

---

## Phase 4 — Governed Development (opt-in draft PRs; refactoring optional)

**Goal.** Operators may promote a Ghost patch into a *draft* PR for human
review — the first GitHub write NousSweeper ever makes, and a narrow one.

**Scope**

- Promotion is an explicit operator action, scoped to one patch, one repo,
  one base. Draft PRs only; no auto-created "ready" PRs.
- Change class is operator-selected per promotion: refactoring
  (behaviour-preserving renames, dead-code removal, structure) is one
  optional entry class, not a requirement. Behaviour-changing proposals
  are equally eligible when their governing issue/PR context is linked
  in the bundle; neither class is mandatory.
- The PR body carries the evidence bundle (base/head, tests, model/skill
  versions); description text is generated from evidence, not free prose
  claims of success.
- No automerge, no auto-close, no review approval in this phase. Merge
  remains off through Phase 5; any automatic merging exists only in
  Phase 6, under its separate grant and checks.

**Measurable exit gates**

| Gate | Target |
|---|---|
| Draft-only | 100% of created PRs are drafts at creation; 0 ready-for-review transitions performed by NousSweeper |
| Evidence carriage | 100% of PR bodies link a complete, verifiable evidence bundle; 0 PRs created from stale/superseded patches |
| Scope discipline | 0 PRs touch files outside the patch's declared scope; base-branch drift rechecked immediately before creation |
| Reversibility | Closing a NousSweeper draft PR via the CLI removes its labels/assignees and records the closure; 0 further automated contact with that PR |
| Dogfood bar | ≥ 1 real PR on NousSweeper itself (or a designated test repo) — refactoring (optional) or another governed change — reviewed and merged *by a human* through this path |

---

## Phase 5 — Continuous Maintenance

**Goal.** Standing, bounded upkeep: repair CI failures, and optionally
research what is coming — under operator-set ceilings, with humans still
in every consequential loop.

**Scope**

- **CI repair (opt-in):** when CI on a watched branch fails, NousSweeper
  may run the Phase 3/4 loop (isolated patch → evidence → optional draft
  PR). Bounded by per-repo attempt caps, quiet windows, and a parked
  state for loops (repeated drift/incompatibility parks the item for
  human release — no timed auto-retry).
- **Optional research:** arXiv / Jev (or a custom decider the operator
  supplies) may route relevant new work into Kanban `triage`. Research
  output is a *proposal with sources*, never an automatic change; the
  decider is pluggable, and "no decider configured" means research is off.
- **Skill auditor (after dogfood):** once NousSweeper has dogfooded on
  itself (Phase 4 gate), an auditor reviews the skills/prompts NousSweeper
  actually uses — drift, dead skills, over-broad permissions — and files
  findings as Kanban tasks. It audits skills; it does not rewrite them
  autonomously.

**Measurable exit gates**

| Gate | Target |
|---|---|
| Repair usefulness | On the CI-repair test corpus, ≥ 70% of attempted repairs produce a patch that passes the failing checks in isolation; 0 repairs merged or marked ready by NousSweeper |
| Loop safety | 0 items retry in a tight loop: drift park after ≤ 3 requeues, quiet-window respected in 100% of sampled noisy-PR cases |
| Cost ceiling | 100% of runs respect configured per-repo/per-day attempt and spend caps; cap exhaustion parks work, never silently extends |
| Research precision | Operator-rated relevance ≥ 70% on sampled research-routed tasks over the first 50; decider-off ⇒ 0 research tasks created |
| Auditor coverage | 100% of active skills inventoried with version + last-used; 0 skill changes applied without a human-reviewed Kanban task |

---

## Phase 6 — Controlled Autonomy (optional automatic merging, off by default)

**Goal.** Within tightly scoped, operator-granted bounds, NousSweeper acts
without per-action approval. Optional automatic merging is supported only
here, is **off by default**, and requires its own separate grant plus
independent review, live-revision, CI, and branch-protection checks
(below). A general autonomy grant never implies merge authority.

**Scope**

- Autonomy is granted per repository, per action class, with explicit
  ceilings (attempts, spend, blast radius: paths, PR size, risk class).
  Anything outside the grant falls back to Phase 4/5 human-reviewed flow.
- **Automatic merging (optional, separate grant):** merging requires a
  distinct grant scoped by repository *and* change category (e.g.
  dependency-only, docs-only, CI-repair-only), separate from any general
  autonomy grant, and off unless explicitly enabled. Even with that
  grant, a merge may occur only when all of the following hold at merge
  time: (a) independent review — approval by a reviewer independent of
  the authoring agent/model (a human, or a separately configured review
  model/role; self-approval never counts); (b) live-revision recheck —
  live head/base/tree still match the reviewed and CI-tested revisions;
  (c) CI green on that live head; and (d) branch protection satisfied
  (required checks, required approvals, no unresolved blocking
  requirements). Any drift, failed/stale check, missing approval, or
  unmet protection rule ⇒ no merge; the PR is left for a human.
- Grant changes are themselves audited ledger events; revoking a grant
  stops new work immediately (in-flight work completes or is parked, never
  silently extended).
- The merge grant is revocable independently of other grants; revoking
  it stops new automatic merges immediately while leaving separately
  granted non-merge autonomy (if any) untouched. No per-role strategy or
  decider output can substitute for the separate merge grant and checks.

**Measurable exit gates**

| Gate | Target |
|---|---|
| Auto-merge gating | 100% of automatic merges trace to a separate, unexpired merge grant for that repo+category, an independent-review record, a live-revision match, green CI on the live head, and satisfied branch protection at merge time; 0 automatic merges without all of these; 0 automatic merges while the merge grant is off/absent (the default) |
| Grant compliance | 100% of autonomous actions trace to an unexpired, in-scope grant in the ledger; 0 actions outside scope |
| Kill switch | Operator revoke halts new autonomous actions within one dispatcher cycle (≤ 60s default) with 0 in-flight actions lost without a parked record |
| Incident accounting | Every autonomous action is reconstructable from the ledger: who/what/when/model/evidence/outcome; 100% sampled completeness |
| Sustained dogfood | ≥ 30 days of Phase 5 operation on the dogfood repo with 0 grant violations and 0 merges attempted without a merge grant before Phase 6 is considered enabled for any repo |

---

## Cross-phase commitments

- **CLI first, dashboard/TUI second.** Every phase ships its capability as
  CLI with stable exit codes and JSON output before any TUI surface. The
  dashboard/TUI (Phase 2) and any later UI are read-only views until a
  phase explicitly grants writes, and even then the CLI remains sufficient
  to do everything.
- **Tests travel with each phase.** A phase is not "done" when code exists;
  it is done when its exit gates are measured on the dogfood corpus.
- **Dogfood is the promotion exam.** NousSweeper maintains itself (Phase 4
  gate onward) before it is trusted on the operator's other repositories.
- **Retirement is a feature.** Capabilities that fail their gates are
  removed cleanly, following the ClawSweeper precedent, rather than left
  half-governed.

## Non-goals (all phases)

- Automatic merging outside Phase 6's separate per-repo/per-category
  grant and its independent-review/live-revision/CI/branch-protection
  checks; merging is off by default everywhere.
- Writing to repositories that have not opted in at the required phase.
- Acting on search results, Kanban prose, or model claims as if they were
  evidence or permission.
- Multi-host Kanban federation and GitHub Enterprise support, until
  lease/identity semantics are proven on a single host (deferred, not
  forgotten).
- Storing secrets, raw transcripts, or credentialed content in the index,
  ledger, or any report.
