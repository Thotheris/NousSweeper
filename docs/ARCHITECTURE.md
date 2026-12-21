# NousSweeper architecture

**Deployment invariant:** reuse upstream functionality, never the operator's installation. All Hermes references below mean the [isolated NousSweeper runtime](adr/0003-private-hermes-runtime.md). See the [upstream capability inventory](../research/hermes-reuse.md) before designing adapters.

Status: **design foundation**. Nothing here is claimed implemented or
working. This document fixes the intended shape so later code can be judged
against it.

NousSweeper is a standalone, self-hosted Python program that uses Hermes as
its task/worker runtime to help maintain **existing** repositories. It is not
a greenfield issue-to-merge generator. Two integrations are first-class: the
**GitHub App** (the only autonomous write identity) and **local Git**. Work
proceeds in trust stages:

1. **Observation (default, read-only)** — inspect issues, PRs, commits, CI;
   produce evidence and reports. No writes to the target repo or GitHub.
2. **Ghost (informed opt-in)** — propose patches and run tests in an isolated
   scratch/worktree lane. The operator sees exactly what would change. Still
   no push, comment, or merge.
3. **Scoped autonomy (explicit, per-scope grant)** — the GitHub App may
   perform the specific writes a policy receipt authorises, for a specific
   repository, revision, and time window. Anything outside the grant is
   denied by construction, not by prompt instruction.

The security rules behind these stages live in
[SECURITY-MODEL.md](SECURITY-MODEL.md). This document should not be read as
softening them.

## Principles

- **Kanban tracks work; NousSweeper decides permission.** Hermes Kanban owns
  task lifecycle (`triage|todo|ready|running|blocked|review|done|archived`).
  It never grants authority. A separate policy component evaluates evidence
  and emits receipts (below). A worker finishing a card is not approval.
- **Evidence is revision-bound.** Every report, patch, and check result names
  the exact commit/tree-ish, GitHub item revision, provider/model, and skill
  versions it was produced against. If the revision moves, the evidence is
  history, not permission for the new revision.
- **State is durable facts, not prose.** Task state is the Kanban row plus its
  events; permission state is the receipt ledger; source truth is Git plus
  live GitHub re-reads. Agent text, labels, and search results never decide
  state.
- **Search is a rebuildable view.** Repository memory (QMD trial, below) is
  derived data. Git owns committed source; the receipt/evidence ledger owns
  history. Deleting the search index must lose no evidence.
- **Fail closed.** Missing, stale, unreadable, or ambiguous evidence means
  "do not act", never "act anyway". See *Failure behaviour*.
- **Boring core, replaceable edges.** One Python process model, SQLite
  everywhere, stdlib-first. Providers, surfaces, and the search backend sit
  behind small interfaces so they can be swapped without touching policy.

## Stack

| Layer | Choice | Role |
|---|---|---|
| Language/runtime | Python (self-hosted, single user/operator) | One deployable; no hosted control plane |
| CLI framework | **Typer** | Command definitions, typed options, shell completion |
| Terminal rendering | **Rich** | Tables, panels, progress, diffs in the CLI |
| Config/data modelling | **Pydantic** | Validated config, receipts, provider strategies, API/MCP schemas |
| Task/worker runtime | Hermes (Kanban + worker lanes) | Scheduling, claims, heartbeats, isolated lanes |
| State | SQLite (several separate databases, below) | Durable, inspectable, backup = file copy |
| Dashboard (later) | FastAPI | Read-mostly web UI over the same state/policy |
| TUI (later) | Textual | Interactive terminal view over the same state/policy |
| Agent-facing API (later) | MCP server, **read-only** | Lets other agents query state/evidence; grants no writes |
| GitHub writes | GitHub App (brokered, short-lived tokens) | Only autonomous write identity |
| GitHub reads (interactive) | `gh` CLI with the operator's own auth | Human-initiated reads only; never given to workers |
| Local VCS | Git (plumbing-level, via subprocess in workers/broker as appropriate) | Source truth, worktrees, revision binding |
| Repo memory trial | QMD sidecar *or* Python-native FTS5 (undecided, below) | Derived search only |

Typer + Rich + Pydantic are the surface contract from day one: even before
the dashboard/TUI/MCP exist, CLI commands are thin Typer wrappers over
Pydantic-typed service functions, so later surfaces reuse the same models
instead of re-inventing them.

## Configuration vs state (deliberately separate)

**Central user config** is a single operator-owned file (TOML), located
outside any target checkout — default `~/.config/noussweeper/config.toml`,
overridable by `NOUSSWEEPER_CONFIG`. It contains *intent*, not history and
not secrets:

- target repositories and their trust stage (Observation / Ghost / scoped
  autonomy), quiet periods, budgets, rate limits;
- per-role provider/model strategies (below);
- sandbox policy (filesystem/network allowlists), skill quarantine settings;
- surface settings (dashboard bind address, MCP enablement);
- *references* to secrets by name (environment-variable names or keyring
  entry names) — never secret values.

Config is parsed and validated with Pydantic at startup. An invalid config
is fatal before any worker spawns: no partial application, no silent
defaults for safety-relevant fields. Safety fields (trust stage, sandbox,
approval requirements) have **no permissive defaults** — omitting them means
the restrictive behaviour.

**SQLite state** is separate from config and split by ownership, because the
stores have different lifecycles, retention, and trust:

| Store | Owner | Contents | Retention |
|---|---|---|---|
| NousSweeper state DB | NousSweeper | Policy receipts (append-only), evidence records, approvals, provider-call ledger, audit events | Operator-controlled; receipts/approvals are the long-lived record |
| Hermes Kanban DBs | Hermes | One DB per board: cards, claims, heartbeats, task events | Per Hermes lifecycle; lanes deletable on completion |
| Search index DB (trial) | QMD or native FTS5 | **Derived only**: indexed text/chunks/vectors | Rebuildable; purgeable at will; never evidence |

Consequences:

- Backing up or deleting config never destroys evidence; deleting a Kanban
  board never deletes receipts; deleting the search index loses nothing.
- No store is ever committed to a target repo. DBs live under the operator's
  data dir (e.g. `~/.local/share/noussweeper/`), outside checkouts.
- SQLite is accessed through small repository modules; there is exactly one
  writer path per store (the broker/policy service for receipts, Hermes for
  Kanban). Surfaces and workers never open the receipt DB for writing.
- Schema migrations are versioned and forward-only, run at startup under an
  exclusive lock, and refuse to proceed on a DB written by a newer version.

## Components

```text
                    operator
                       │
        ┌──────────────┴───────────────┐        (surfaces, phased)
        │  CLI (Typer/Rich)            │  → later: FastAPI dashboard
        │  Textual TUI (later)         │  → later: read-only MCP
        └──────────────┬───────────────┘
                       │ Pydantic service calls (same core API)
        ┌──────────────▼───────────────┐
        │  NousSweeper core            │
        │  ┌─────────────┐ ┌─────────┐ │   ┌──────────────────────┐
        │  │ Policy &    │ │ Receipt │ │   │ Hermes               │
        │  │ receipts    │ │ ledger  │ │──▶│ Kanban (per-board DB)│
        │  └─────┬───────┘ └─────────┘ │   │  dispatcher + lanes  │
        │        │ evidence + grants   │   └──────────┬───────────┘
        │  ┌─────▼───────────────────┐ │              │ spawn (sandboxed)
        │  │ Evidence store (SQLite) │ │   ┌──────────▼───────────┐
        │  └─────────────────────────┘ │   │ Worker processes     │
        │  ┌─────────────────────────┐ │   │ (untrusted; no App   │
        │  │ Provider strategies     │◀┼───│  credentials, no gh) │
        │  │ (per-role, multi-       │ │   └──────────────────────┘
        │  │  provider)              │ │
        │  └─────────────────────────┘ │   ┌──────────────────────┐
        │  ┌─────────────────────────┐ │   │ GitHub App broker    │
        │  │ Repo memory (trial)     │ │   │ mints short-lived,   │
        │  │ QMD sidecar or FTS5     │ │   │ scoped tokens; only  │
        │  └─────────────────────────┘ │   │ autonomous writer    │
        └──────────────────────────────┘   └──────────────────────┘
                       ▲                              ▲
             local Git (checkouts/worktrees)   live GitHub re-reads
```

### Policy and receipts (the authority plane)

Every consequential action requires a **policy receipt**: an append-only,
Pydantic-modelled record in NousSweeper's state DB containing, at minimum:

- action class (e.g. `observe`, `ghost-patch`, `comment`, `push`, `merge` —
  most classes simply do not exist in early trust stages);
- target repository, item, and **exact revision** (head SHA, base SHA,
  GitHub revision/etag where applicable);
- evidence digests the decision relied on (review record, check results);
- scope constraints: paths allowed, operations allowed, expiry time,
  budget spent so far;
- decision (`allow`/`deny`), deciding policy version, and — for anything
  beyond Observation — the human approver identity and approval digest;
- provider/model and skill versions involved, for later audit.

Receipts are bound to revisions: if the target moves, the receipt no longer
authorises anything (the broker re-checks at execution time; see
SECURITY-MODEL). Receipts are **independent of Kanban**: Hermes tasks carry a
receipt *reference* when one exists, but completing, blocking, or archiving a
card neither creates nor invalidates a receipt. This separation is what lets
Kanban be replaced or reset without losing the authority history, and lets
policy be tightened without rewriting task history.

Approval UX: approvals are granted in the CLI (later surfaces may mirror
read state, but approval capture stays a deliberate operator action — see
*Surfaces*). An approval names a receipt draft; it cannot be blanket
"approve everything from this repo".

### Hermes Kanban (the work plane)

Hermes provides boards, cards, the dispatcher (promotion when parents are
done, atomic claim, stale-claim reclaim via heartbeat), and worker lanes
(`scratch`, shared `dir:`, `worktree`). NousSweeper uses it strictly as:

- lifecycle truth for *work*: who owns a task, what is next, why it blocked;
- a spawn mechanism for sandboxed worker processes in a chosen lane.

NousSweeper does **not** use Kanban completion as evidence of correctness or
permission. For PR-shaped cards, Hermes' completion contract (re-reading PR
head/base and required checks at completion time) is treated as a useful
*signal* to record as evidence — NousSweeper still performs its own
completion-time recheck before any receipt-dependent action. Kanban states,
events (`promoted/claimed/heartbeat/completed/blocked/review_requested/…`),
and the NousSweeper receipt of the same task are joined by ID in reporting,
never merged into one another.

Ghost work uses `scratch` or `worktree` lanes only — never a shared trusted
directory — and the lane workspace is destroyed or preserved-but-untrusted
per lane type. Observation cards run with no write access to any checkout.

### Workers and providers (per-role, multi-provider)

Workers are Hermes-spawned processes running agent roles. Each **role** has
its own provider strategy in central config — an ordered, Pydantic-validated
list of attempts, for example:

```toml
[roles.reviewer]
strategy = [
  { provider = "anthropic", model = "...", max_tokens = 200_000, timeout_s = 600 },
  { provider = "openai",    model = "...", max_tokens = 128_000, timeout_s = 600 },
]
budget_usd_per_task = 2.00
tools = ["read", "grep", "git_log"]        # Observation: no write tools

[roles.implementer]   # Ghost stage only
strategy = [ ... ]
tools = ["read", "grep", "patch_in_lane", "run_tests_in_lane"]
```

- **Roles are least-privilege tool bundles**, not prompts with good advice.
  Observation roles get read/search tools only. No role available to a worker
  includes GitHub write tools or `gh`.
- **Strategies are per-role and multi-provider**: fallback moves to the next
  provider/model *within the same role's tool bundle and budget*, and every
  attempt (provider, model, tokens, cost, outcome) is recorded in the
  provider-call ledger. Exhausting the list blocks the card
  (`needs_input`/`capability`) — it never widens tools or budget silently.
- Provider credentials are referenced by config name and resolved by the
  broker/core at spawn time into the worker's environment *only* for the
  chosen provider. See SECURITY-MODEL for what is deliberately withheld.
- Model/skill versions used are stamped into evidence and receipts, so a
  result can be reproduced or invalidated when versions change.

Indicative roles (final list is a config/code decision, but the shape is
fixed): `triage`, `observer` (read-only review), `researcher` (optional
"Jev", below), `implementer` (Ghost only), `verifier` (runs checks in-lane,
records results; cannot approve its own work — implementer and verifier are
always different cards/workers).

#### Optional researcher: Jev

"Jev" is an **optional, off-by-default researcher role** for questions that
need sources beyond the checkout (upstream docs, related PRs/issues, API
references). Properties:

- Disabled unless the operator enables it in config *and* the task's trust
  stage permits it; never part of the default Observation path.
- Read-only and citation-bound: outputs are claims with source URLs/revisions
  attached, recorded as evidence. Uncited assertions are discarded by the
  verifier role, not forwarded.
- Runs under the same sandbox, egress allowlist, and budget rules as every
  worker; fetched content is untrusted input (prompt-injection surface), and
  web-sourced text never becomes instructions or tool calls directly.
- Has no write tools, no GitHub credentials, and cannot create tasks — it
  answers to a parent card that NousSweeper created.

### Repository memory: bounded QMD trial

Full findings: [`research/repository-memory.md`](../research/repository-memory.md).
Summary of the decision this architecture encodes:

- **Evidence independence first.** Git owns committed source; the
  receipt/evidence ledger owns agent actions, attempts, model/skill
  versions, proposals, approvals, check results, and external-write receipts.
  Search is a rebuildable view of both. A search result never grants
  permission and never proves a test passed.
- **Bounded trial, isolated.** If QMD is tried, it runs as a sidecar against
  an isolated per-project index **outside** the checkout, over an approved,
  secret-screened snapshot (allowlisted source/docs/change-records/event
  summaries; no env files, credentials, binaries, generated files, or raw
  transcripts). Repository-supplied hooks/processors and remote embeddings
  are disabled. Model downloads require explicit operator consent (~2 GB for
  QMD's default models).
- **Present ≠ past.** QMD stores a current snapshot only (superseded content
  is deleted on update; no commit/author/provenance). Historical questions —
  "what did this say, who changed it, what did the agent do" — are answered
  from Git revision traversal plus NousSweeper's append-only log, linked by
  stable IDs (repo, revision, path, task, evidence digest). The current view
  and historical entries are kept distinct.
- **Compare like with like.** Adopt QMD only if, on ≥30 known-answer
  questions over the same corpus (identifiers, renamed symbols, concepts,
  cross-file behaviour, prior rejected fixes, agent outcomes), the gain over
  `rg` + Python-native SQLite FTS5 (code-aware chunking, symbol/path/line
  provenance) justifies a second runtime (Node/Bun, ~2 GB models, two-step
  `update`+`embed` refresh, full-text copies in the index) at measured cost.
  The read-only search interface is tested independently of the backing
  choice, so swapping backends later is mechanical.
- **Fail the trial** if queries silently return stale code, excluded content,
  or another project's data. The last fully indexed revision is always
  exposed; stale results are labelled stale, never presented as current.

### Self-maintenance

NousSweeper may maintain **its own** repository, but only as an ordinary
target under stricter rules (details in SECURITY-MODEL): its own
config/code/policy are never modified by autonomous action, Ghost work on
itself requires human approval before the proposal is even generated for
sensitive paths, and loop-prevention budgets/quiet periods apply with
tighter limits. Self-reference must never become self-authorisation.

## Surfaces (phased, one core API)

Surfaces are ordered by trust, not by fashion. Each phase ships only when
the previous one is proven, and **no surface adds a write path that the CLI
policy flow doesn't already have**:

1. **CLI (Typer + Rich) — first and canonical.** All configuration, task
   creation, approvals, and broker actions are CLI operations. If the CLI
   can't do it, it isn't supported. Rich renders receipts, evidence, diffs,
   and cost/budget tables; Typer commands map 1:1 to Pydantic service calls.
2. **FastAPI dashboard — later, read-mostly.** A local web UI for browsing
   boards, receipts, evidence, and costs; it proposes actions through the
   same core API (which re-runs policy), and approval capture remains an
   explicit, authenticated operator action. Bound to loopback by default.
3. **Textual TUI — later.** Terminal-native board/evidence browser for the
   same read models. A convenience view, not a second control plane.
4. **MCP server — later, strictly read-only.** Exposes query tools over
   tasks, receipts, evidence, and search (e.g. "what did we observe on PR
   #n at revision X", "why was this denied"). No tool may create tasks,
   approve, patch, or write to GitHub. MCP consumers are other agents; their
   outputs still flow back through CLI/core policy to become action.

This ordering keeps the trusted surface small while Hermes/logs are being
proven, and guarantees dashboard/TUI/MCP bugs can at worst display wrong
information — they cannot mint authority.

## Identity and write path (summary)

- **Interactive reads:** the operator's own `gh` auth, used by the operator
  (or by core on the operator's explicit interactive command). Workers never
  receive `gh`, its tokens, or its config.
- **Autonomous writes:** only the GitHub App, through the broker. The broker
  mints short-lived, installation-scoped tokens for a specific receipt'd
  action, after re-checking live GitHub state against the receipt revision.
  Workers never hold App credentials, private keys, or installation tokens.
- **Local Git:** workers may read Git and (in Ghost lanes) create commits
  inside the isolated lane worktree. Pushing is a broker action under
  receipt, never a worker capability.

See SECURITY-MODEL for credential lifecycle, token scoping, and revocation.

## Failure behaviour

Fail-closed is the default; the specific behaviour per failure class:

| Failure | Behaviour |
|---|---|
| Target revision drifted since review/receipt | Receipt is void for the new revision. Retain old evidence as history; require fresh evidence + new receipt before acting. Never "rebase the approval". |
| Live GitHub re-read disagrees with stored snapshot | Trust the live read for decisions; mark stored evidence stale; re-observe. Never act on the snapshot. |
| Write outcome unknown (timeout, lost response) | Reconcile with the target (re-read GitHub/Git) before any retry. Blind retry is forbidden — it can double-comment, double-push, or close-and-reopen. |
| Provider/model failure or strategy exhaustion | Advance within the role's ordered strategy if budget remains; otherwise block the card (`capability`/`needs_input`), record every attempt. No tool/budget widening, no silent model substitution outside the configured list. |
| Worker crash / heartbeat loss | Hermes reclaims the claim; the card returns per Hermes rules. Partial lane artifacts are quarantined as untrusted evidence, not applied. A crashed worker's claims are re-verified, not believed. |
| Sandbox denial (fs/network/syscall) | Denial is final for that action. Record it in the audit ledger; repeated denials escalate the card to human triage. Workers cannot retry around the sandbox. |
| Secret detected in input, output, or index candidate | Stop the affected ingest/action, redact from logs/evidence digests, quarantine the artifact, alert the operator. Never commit, index, or transmit it. (See SECURITY-MODEL.) |
| DB locked / corrupt / schema too new | Core refuses to start or pauses writes; no in-memory fallback state. Operator restores from backup. Kanban/search outages degrade to "no new work", never to unauthorised work. |
| Search index stale or backend down | Label results with the last fully indexed revision or return "unavailable". Stale search never blocks Observation safety decisions, which use Git + live reads. |
| Dashboard/TUI/MCP down or buggy | No effect on core correctness. MCP is read-only and dashboard/TUI hold no authority, so their failure cannot create or lose permissions. |
| Budget/rate limit exhausted, quiet period active | Park the work with a recorded reason (the ClawSweeper lesson: parked means parked — released only by changed revision, explicit operator request, or policy epoch change, never by timer replay or budget reset alone). |
| Approval missing, expired, or for a different scope | Deny. The broker refuses token minting. Expiry is absolute; scope mismatch is not reinterpreted generously. |

Deferred by design (per lifecycle research): no continuous post-completion
monitoring (completion-time recheck only), no multi-host/board federation,
no GitHub Enterprise specifics, no repair/autofix/automerge until the
evidence plane is proven in Observation. These are scope decisions, not
oversights.

## Open decisions

Recorded here so they are decided deliberately, not by accident:

- QMD sidecar vs Python-native FTS5 (trial criteria above).
- Final role list and default provider strategies/costs on target hardware.
- Whether receipts are merely append-only rows or hash-chained (tamper
  evidence) — cheap to add now, expensive later.
- Dashboard auth model beyond loopback (only if non-local binding is ever
  requested; default answer is "don't").
- Jev's source allowlist and citation-verification strictness.
