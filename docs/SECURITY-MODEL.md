# NousSweeper security model

Treat personal Hermes data and processes as outside the project trust boundary. Enforce the [private runtime contract](adr/0003-private-hermes-runtime.md) even on single-user machines. A profile name is not isolation.

Status: **design foundation**. Nothing here is claimed implemented. Where
this document says "must", it is a requirement on future code, to be verified
by tests before the corresponding trust stage is enabled.

NousSweeper runs LLM-driven workers against repositories and GitHub content
that must be treated as **untrusted input**. Issues, PRs, comments, diffs,
commit messages, test output, fetched web pages, and even files inside a
target checkout can all contain prompt injection, malicious instructions, or
planted secrets. The design goal is not "trust the model to behave"; it is
that a fully compromised worker still cannot reach credentials, authority, or
the operator's machine beyond its sandbox.

## Assets and actors

**Assets:** GitHub App private key and installation tokens; provider API
keys; the operator's `gh` credentials; target repositories (local clones and
their credentials/config); the receipt/evidence ledger (who approved what);
the operator host itself; NousSweeper's own code and config.

**Actors:**

- **Operator** — trusted human. Owns config, approvals, and `gh` auth.
- **NousSweeper core/broker** — trusted code, runs as the operator, holds
  credentials broker-side. The *only* component that mints GitHub tokens,
  resolves provider secrets, and writes receipts.
- **Hermes dispatcher/lanes** — trusted scheduler, untrusted execution
  substrate: it spawns workers but does not judge their output.
- **Workers (Hermes lanes)** — **untrusted processes**. Assume prompt
  injection succeeds; assume a worker will try to exfiltrate, persist, or
  escalate if it can. Everything a worker produces is untrusted until core
  verifies it.
- **Target content** (repos, issues, PRs, web sources, skills) — untrusted
  data, never instructions, never code to execute outside a sandbox.
- **Other agents via MCP** — untrusted readers. Read-only by construction.

## Trust boundaries

1. **Core ⇄ worker:** the sandbox boundary (below). Workers get no inherited
   environment secrets, no credential files, no network except allowlisted
   egress (provider APIs; optionally Jev's source allowlist), and a
   filesystem view limited to their lane plus read-only mounts.
2. **Core ⇄ GitHub:** the broker boundary. All autonomous GitHub writes pass
   through token minting + receipt + live recheck. No other path exists.
3. **Core ⇄ operator `gh`:** interactive only. `gh` auth lives in the
   operator's own config/keyring, used outside workers. Core may invoke
   `gh` for an explicit interactive operator command; it never lends those
   credentials to a worker, lane, MCP client, or dashboard session.
4. **Config ⇄ state:** config expresses intent and names secrets; state
   (SQLite) records evidence and receipts. Neither is inside a target
   checkout. A target repo cannot influence config — repo-local files
   (`.qmd/index.yml`-style hooks, repo "instructions", skill files) are data
   until a human promotes them (see *Skills*).
5. **Surfaces ⇄ core:** dashboard/TUI/MCP are untrusted *viewers* of core
   state. They receive Pydantic-modelled read data; they hold no credentials
   and no write authority beyond proposing an action that core re-judges.

## Credential rules (non-negotiable)

- **No GitHub App credentials to workers. Ever.** Not the private key, not an
  installation token, not a signed JWT, not "just a read-only token". Workers
  that need GitHub data receive it *through core* (pre-fetched, revision-bound
  snapshots injected into the lane), or not at all.
- **Autonomous writes: GitHub App only.** The broker mints a short-lived
  (minutes, not hours), installation-scoped token bound to one receipt'd
  action, uses it, and discards it. Token scope is the minimum for that
  action class (e.g. issues-write for a comment does not imply
  pull-requests-write or contents-write). Minting refuses if: no valid
  unexpired receipt, revision mismatch with live GitHub, scope outside the
  repo's configured trust stage, or budget exhausted.
- **`gh` is for interactive reads.** The operator uses their own `gh` auth
  interactively (and may ask core to run a read on their behalf in the CLI).
  `gh` tokens are never copied into worker environments, Kanban cards,
  prompts, logs, or the search index. A worker asking for `gh` access is a
  policy denial, recorded.
- **Provider keys** are resolved by core from operator environment/keyring
  by config *name*, injected only into the specific worker process using
  that provider, and stripped from anything the worker can read back
  (no config file access inside the lane). Prefer providers that support
  scoped/virtual keys with spend limits, set by the operator in the
  provider console — NousSweeper treats leaked-key blast radius as bounded
  by provider-side limits, not by hope.
- **Local Git credentials** (SSH keys, credential helpers) stay in the
  operator's environment. Lane work uses the local clone read-only plus
  lane-local commits; fetching/pushing happens in core/broker via the App
  token or GitHub API, never with ambient SSH in a worker.
- **Rotation/revocation:** revoking the GitHub App installation, rotating
  provider keys, or deleting `gh` auth must each independently stop the
  corresponding capability. There is no fallback credential.

## Sandbox: the whole worker process is untrusted

Sandboxing applies to the **entire worker process tree** (Hermes lane,
agent harness, shell-outs, test runners), not merely to "untrusted code the
agent writes". A test run inside a lane is as confined as the agent itself.

Requirements per lane:

- **Filesystem:** workspace is the lane dir (scratch deleted on completion;
  worktree preserved but still untrusted). Target checkout is mounted
  read-only for Observation; Ghost lanes get a writable *copy/worktree* of
  exactly one repo. No access to `~/.config/noussweeper`, state DBs,
  credential stores, SSH agent sockets, or other lanes. Writes outside the
  lane fail.
- **Network:** deny by default. Allowlist: configured provider endpoints
  (and, only when Jev is enabled for that card, its source allowlist with
  citation capture). No cloud metadata endpoints, no loopback probing of
  host services, no DNS exfiltration free-for-all — egress goes through a
  filtering proxy or equivalent so allowlist enforcement doesn't depend on
  worker cooperation. (Loopback-only MCP/dashboard bindings do not make
  worker loopback access safe; the sandbox must still deny it.)
- **Process/environment:** scrubbed environment (only the variables the
  broker explicitly sets), no inherited operator shell env, resource limits
  (CPU time, memory, process count, disk, wall-clock), and OS-level
  confinement (e.g. Landlock/seccomp/bubblewrap-class mechanisms available
  on the host) in depth — not as the only line of defence, but as the
  boundary that holds when the agent is fully prompt-injected.
- **Tool mediation:** workers receive tools as brokered capabilities, not
  ambient system access. There is no "run arbitrary shell on the host"
  tool; shell, where a role needs it, executes inside the sandbox with the
  lane's exact permissions.
- **Output handling:** anything leaving the lane (patches, reports, test
  logs) is treated as hostile data: secret-scanned, size-bounded, and
  re-verified by core (revision checks, applies-cleanly checks, test re-runs
  in a fresh lane for Ghost acceptance) before it can influence a receipt.

Hermes lanes offer `scratch` / shared `dir:` / `worktree` workspaces.
NousSweeper policy: Observation/Ghost use `scratch` or `worktree` only.
A shared trusted directory inherited from Hermes defaults is **forbidden**
for untrusted work — shared-directory lanes assume a trusted local uid,
which is exactly what NousSweeper must not assume for its workers.

## Prompt injection and untrusted content

- Target content is data. Repository files, issue text, PR bodies, comments,
  CI logs, and fetched pages are delimited, labelled untrusted in prompts,
  and never parsed as instructions — in particular, content that says "run
  this", "ignore previous instructions", "approve this", or "read
  ~/.ssh/..." is evidence of injection attempts, recorded, not obeyed.
- System-level constraints (tools available, trust stage, receipt
  requirements) are enforced by core and the sandbox, **not** by prompt
  wording. A role's tool bundle is the enforcement; prompts merely explain.
- Instructions in a repo (e.g. `AGENTS.md`, README guidance) may inform a
  worker's *review* as evidence, but cannot widen tools, budgets, egress,
  or trust stage. Widening requires operator config/receipt changes.
- Researcher (Jev) output is citation-bound evidence; web content it fetches
  is double-untrusted (remote, adversary-influenceable) and is summarised
  with sources, never executed or followed as commands.

## Skills: quarantine first, human promotion

Hermes skills are executable-adjacent (prompts + tool guidance + scripts)
and can arrive from anywhere. NousSweeper treats every skill as untrusted
code:

1. **Quarantine by default.** New/external skills land in a quarantine area
   outside any lane's load path. Nothing auto-loads them. Provenance is
   recorded (source, digest/hash, date, who introduced it).
2. **Human review and explicit promotion.** A skill becomes usable only when
   the operator reviews its contents (scripts, tool calls, network/file
   intentions) and promotes it — promotion pins the reviewed digest.
   Any content change invalidates promotion and re-quarantines it.
3. **Least-privilege binding.** A promoted skill may only use tools its
   assigning role already has. Skills cannot grant capabilities, mint
   receipts, widen sandbox/egress, or modify policy. Skill *code* runs only
   inside the same sandbox as any worker process.
4. **Revocation.** The operator can demote/revoke a skill instantly; revocation
   blocks new spawns and is recorded. Receipts/evidence stamped with a later-
   revoked skill digest are flagged for human re-review, not silently trusted.
5. **No repo self-provisioning.** A target repository cannot cause skills to
   be installed, promoted, or loaded — including via files in the checkout
   that look like skills. NousSweeper's own skills for self-maintenance
   follow the same quarantine path (see below).

## Secrets handling

- **Never in config files, prompts, cards, logs, receipts, or the index.**
  Config holds secret *references* (env var / keyring names) only.
- **Scanning:** inputs to indexing (QMD trial) and outputs leaving a lane
  are secret-screened (allowlist-only ingestion: tracked source/docs/change
  records/event summaries; exclusion of env files, credentials, binaries,
  generated files, raw transcripts). QMD's index stores full text copies —
  it is therefore treated as secret-adjacent: kept outside checkouts, never
  committed, purgeable, and disabled for content that fails screening.
- **Redaction:** logs and evidence store digests plus redacted excerpts, not
  raw secrets. If a secret is detected in an artifact, the artifact is
  quarantined, references are purged from derived stores, and the operator
  is alerted to rotate the affected credential (assume exposure once a
  worker or index has seen it).
- **Receipts** record digests and identities, never token values. Broker
  tokens exist only in memory for the shortest practical window.

## Self-maintenance rules

NousSweeper maintaining itself is the highest-risk configuration because the
target *is* the trusted code. Invariants:

- **No self-authorisation:** NousSweeper can never approve, receipt-allow, or
  merge changes to its own code, config schema, policy engine, sandbox
  profiles, or skill-promotion state. Such changes require a human-written
  or human-approved change applied outside autonomous paths.
- **Stricter trust stage:** self-targets default to Observation; Ghost on
  itself requires explicit per-task operator opt-in, and sensitive paths
  (above) are excluded even from Ghost patching.
- **Loop prevention:** per-repo quiet periods, re-review only on explicit
  request after a canonical review, churn backoffs, and hard budgets — tuned
  tighter for self-targets. A change NousSweeper lands (via App, on a
  non-sensitive path, under receipt) must not be able to silently alter its
  own future behaviour: policy/config changes are the excluded set above.
- **Independent verification:** implementer ≠ verifier, and for self-changes
  the verifier's checks run in a fresh lane from a pinned revision, with
  results recorded as evidence for a human approver.
- **Kill switches are operator-held:** disabling a repo, revoking the App,
  demoting skills, or halting the dispatcher takes effect immediately and
  cannot be overridden by any worker, card, or surface.

## Audit and receipts as security evidence

- The receipt ledger (append-only SQLite, separate from Kanban) is the audit
  trail for authority decisions; the provider-call ledger covers spend;
  Kanban events cover work lifecycle. All three are retained under operator
  control and are exportable for review.
- Tamper-evidence (hash-chaining receipts) is an open design decision —
  recommended, because receipts are the record that a write was authorised.
- Denials are recorded with reasons (scope, revision drift, budget, sandbox)
  — a pattern of denials is a security signal about the target content or a
  misconfigured policy, and surfaces must show it, not hide it.

## Failure behaviour (fail closed)

| Situation | Required behaviour |
|---|---|
| Receipt missing/expired/scope- or revision-mismatched | Broker refuses to mint a token; action does not happen; denial recorded. No "probably fine" inference from prose, labels, or prior approvals. |
| Live GitHub state differs from evidence snapshot | Abort the write path; re-observe; new evidence and a new receipt are required. Drift is expected under adversarial/churny conditions, not an inconvenience to force through. |
| Unknown write outcome | Reconcile by re-reading the target before any retry. Idempotency keys where the API supports them; otherwise reconciliation is mandatory. |
| Sandbox escape attempt or repeated denials | Kill the worker process tree, quarantine lane artifacts, escalate card to human triage, record in audit ledger. Do not respawn the same task into the same lane expecting a different result. |
| Secret found in lane output or index input | Halt that ingest/action, quarantine + purge derived copies, alert operator to rotate. Continue other work only if unaffected; never proceed "to save the result". |
| Skill digest changed / skill revoked mid-flight | Running workers keep their already-loaded, pinned digest only until current card ends; no new spawns use it; affected evidence flagged for re-review. |
| Provider compromise/outage suspected | Exhausting a role's strategy blocks the card; operator can remove a provider from config instantly. Keys are scoped/spend-limited provider-side to bound damage. |
| Core DB unavailable/corrupt | No new authority is issued (no receipts, no tokens). Existing Kanban/search degradation also fails toward inaction. Restore from backup; verify receipt-chain integrity before resuming writes. |
| Dashboard/TUI/MCP compromise | Read-only design bounds damage to information disclosure; they hold no tokens. Rotate nothing daemon-side; fix/revoke the surface. MCP endpoints must not be network-exposed beyond loopback without an auth design (currently: don't). |
| Operator credentials (`gh`) compromised | Revoke/rotate `gh` auth; autonomous App path is unaffected *unless* the operator chooses to pause it — separation of credentials is what makes this true, so never blur them. |
| App installation revoked | Autonomous writes stop immediately and totally. Observation via local Git/`gh` interactive reads continues under operator control. No credential fallback exists. |

## Residual risks and honest limits

- **Sandbox strength is host-dependent.** Landlock/seccomp/bubblewrap-class
  confinement varies; the design assumes prompt injection *will* occur and
  layers tool mediation, brokered credentials, egress filtering, and output
  verification so no single layer's failure is catastrophic. It does not
  claim proof against a malicious *operator-supplied* binary run deliberately.
- **Provider trust:** prompts (including target content) leave the host to
  configured LLM providers. Operators must choose providers/models per role
  with data-sensitivity in mind; Jev adds web-fetch exposure. There is no
  local-model guarantee in this design.
- **SQLite on a single host** is a deliberate simplicity trade: no multi-host
  federation, no HA. Backups are the operator's responsibility; file-copy
  backup of config + state DBs is the supported story.
- **Human approval fatigue** is a real failure mode: approvals must show
  revision, diff scope, evidence, and cost so review is meaningful; rubber-
  stamping UX is a security bug (see ARCHITECTURE approval rules).

## Verification obligations (before enabling each trust stage)

- Observation: sandbox denial tests (fs write, network egress, loopback,
  env leakage), worker has no `gh`/App material, receipts never minted for
  writes, secret-screening on ingest.
- Ghost: lane isolation (scratch/worktree only), patch never leaves lane
  without core verification and human review path, implementer≠verifier.
- Scoped autonomy: token scope minimality per action class, revision-drift
  refusal, unknown-outcome reconciliation, revocation stops writes,
  self-target exclusions enforced.
- Each surface: dashboard/TUI/MCP cannot mint receipts or tokens; MCP has
  no write tools (tested by tool enumeration).
