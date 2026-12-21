# Hermes reuse — avoiding duplication/conflicts with the existing install

Scope: official Hermes Agent docs only ([hermes-agent.nousresearch.com](https://hermes-agent.nousresearch.com/docs/),
source mirror `NousResearch/hermes-agent` `apps/docs/content/en/`). No installs performed.
This is a *reuse-vs-separate* decision record for NousSweeper, not an install guide.

## Reuse decision

Reuse upstream scheduling, Kanban, model selection, isolated terminal backends and skill review where their contracts fit. Keep publication credentials, repository evidence, grants and cross-model arbitration outside workers. Do not share a personal executable or installation. The [runtime decision](../docs/adr/0003-private-hermes-runtime.md) governs deployment.

## Primary-source findings

### 1. Install / PM (package manager) — code, entry point, and data are separate axes

Installation page, install-layout table: POSIX source = code `~/.hermes/hermes-agent/`, CLI `~/.local/bin/hermes`
wrapper, data `~/.hermes/`; AppImage = payload under `$XDG_DATA_HOME/hermes/bundles/…` with
`hermes`/`hermes-canary`/`hermes-<sha>` symlinks in `~/.local/bin/`; Docker code `/opt/hermes/`, data mounted `/opt/data/`;
Termux `$PREFIX/lib/hermes-agent/`. "`HERMES_HOME` selects user data. The POSIX script's `--dir` selects its source
checkout independently." Docs: [Installation](https://hermes-agent.nousresearch.com/docs/getting-started/installation),
[Updating](https://hermes-agent.nousresearch.com/docs/getting-started/updating).

Package-management reference: PM (not raw `pip`/`uv`) owns interpreter/deps; a lockfile entry does not prove install
(`hermes pm doctor`); Docker/Nix stage the PM lock; PM runtime generations live under `installs/<KEY>/pm-runtime/generations/`;
"Developer overrides…" and activation prepends PM tools to PATH for the session only, "Do not persist a [system-wide] PATH";
developer workflow example sets `HERMES_HOME="$HOME/hermes-dev-data"` with `HERMES_RUNTIME_DIR="$HERMES_HOME/tools"` so
bootstrap+PM share one writable store, and warns installs must not mutate "shell configuration, `.env`, and bundled skills".
Never edit a Hermes env with raw pip/uv. Docs: [Package Management](https://hermes-agent.nousresearch.com/docs/reference/package-management),
[Manual/Developer Install](https://hermes-agent.nousresearch.com/docs/getting-started/installation#manual--developer-installation).

Check Python requirements against the pinned Hermes release independently of the NousSweeper environment.

### 2. `HERMES_HOME` is the agent boundary; `HOME` is not

Profiles guide: an *agent* (formerly profile) is a separate Hermes home — own `config.yaml`, `.env`, `SOUL.md`,
`memories/`, sessions, skills, cron, state DB — recognised under `~/.hermes/profiles/<name>/` only with an identity file
(`config.yaml`/`.env`/`SOUL.md`/`profile.yaml`/`auth.json`/`state.db`); bare dirs from logging/cron are ignored.
"`coder chat` wrapper sets `HERMES_HOME=~/.hermes/profiles/coder`… 119+ files resolve via `get_hermes_home()`" —
config, sessions, memory, skills, state DB, gateway PID, logs, cron all scope there.
"`HERMES_HOME` is the agent boundary… `HOME` is the OS/user home external CLIs expect" — host agents **share user-level
CLI state by default** (ssh, gitconfig, `~/.config/gh`, cloud auth, Claude Code credential files, which Hermes *prefers*
for Anthropic OAuth). Strict separation needs `terminal.home_mode: profile` in that agent's `config.yaml`
(subprocesses get `HOME={HERMES_HOME}/home`, which you must then populate/link yourself).
Env-var reference: `HERMES_HOME` defaults `~/.hermes` (POSIX) / `%LOCALAPPDATA%\hermes` (Windows) / `/opt/data` (Docker);
literal `~`/`$VAR` expanded; never cwd-relative.
Docs: [Profiles](https://hermes-agent.nousresearch.com/docs/user-guide/profiles),
[Environment Variables](https://hermes-agent.nousresearch.com/docs/reference/environment-variables),
[Profile Commands](https://hermes-agent.nousresearch.com/docs/reference/profile-commands).

**Two writers on one home is forbidden:** both auto-write memory and load each other's writes at session start
(profiles + memory guides). Never point two agent processes at the same `HERMES_HOME`.

### 3. PATH alias / command surface — `hermes profile create` writes `~/.local/bin/<name>`

Every agent auto-gets `~/.local/bin/<name>` ("just `hermes -p <name>` under the hood", works with every subcommand).
`profile create` may route creation through a running gateway (`HERMES_TUI_GATEWAY_URL` decides the machine; failure =
nothing created locally). Creation without `--clone` is blank; `--clone` drops channels, OAuth single-use refresh tokens
in `--clone-all` (first refresher revokes all copies), sessions/state/cron; cloned local-model trees skipped.
Docs: [Profiles §Creating/Command aliases](https://hermes-agent.nousresearch.com/docs/user-guide/profiles).

### 4. Root fallthrough — the ambient-config trap inside one root

Even with per-agent homes, a named agent **falls back to the root `~/.hermes/auth.json`** logins (Anthropic/OpenAI
Codex/xAI/Nous Portal single-use refresh tokens): "A token refresh performed inside any agent is written back to root, so
all agents stay signed in"; an agent `.env` key does **not** shadow a root login. Own login requires
`hermes -p <name> auth add <provider>` (writes agent `auth.json`, root unchanged). Clones inherit the source's
provider/model pin but use the *new* agent's env for URL/credentials. Env-var reference: process env and home `.env`
both read; bridged platform keys: `.env`/managed `.env`/external secret source > explicit `config.yaml` > inherited
process env; `HERMES_CONFIG_BACKEND` read only from launch env/home `.env`/managed `.env`, never `config.yaml`.
Hindsight `local_embedded` clones still share the source daemon/bank until given own `profile`/`bank_id` (issue #81815).

### 5. Gateway — one multiplexing host per root by default; per-agent gateways refused

Multi-profile gateways guide: one gateway process per host serves every agent under that root
(`gateway.multiplex_profiles` default `true`, unset = boot preflight decides; `false` retired/ignored; pin `true` on the
host agent). Named-agent `gateway start/install` is refused toward the host gateway; per-agent service
(`hermes-gateway-<name>`) only for fleet split across UNIX users or a `HERMES_HOME` **outside `profiles/`**, needs
`--force`. A "parked" agent (marker under Hermes root, never in agent home) is served by no host process, reads no
`.env`/`.op.env`/secret sources there, and refuses `hooks test`/`mcp test|add`. Temporary escape: `gateway.standalone: true`.
Inside official Docker, per-agent s6 services at `/run/hermes-service/gateway-<name>/`.
Docs: [Profiles §Running gateways](https://hermes-agent.nousresearch.com/docs/user-guide/profiles),
[Running Many Gateways](https://hermes-agent.nousresearch.com/docs/user-guide/multi-profile-gateways),
[Multiplexing Internals](https://hermes-agent.nousresearch.com/docs/developer-guide/multiplexing-gateway).

### 6. Kanban — shared across agents in a root; board is the hard boundary, tenant is soft

Kanban guide: "durable task board, shared across all your Hermes agents… every task is a row in `~/.hermes/kanban.db`";
default board DB `~/.hermes/kanban.db`, named boards `~/.hermes/kanban/boards/<slug>/kanban.db`, current-board pointer
`~/.hermes/kanban/current`, workspaces/attachments/logs under the board dir. Precedence: `HERMES_KANBAN_DB` >
`HERMES_KANBAN_BOARD` > `~/.hermes/kanban/current` > `default`; dispatcher injects `HERMES_KANBAN_BOARD` into workers so
they physically cannot see other boards. "Mounting one `kanban.db` in several Hermes homes… causes claim races and is
not supported" (multi-home sharing explicitly unsupported). Dashboard on any profile shows the same board.
Per-task `--model/--provider` pin beats the assignee agent's configured model; decomposer uses
`auxiliary.kanban_decomposer`; orchestrator = `kanban.orchestrator_profile` else assignee else active default agent.
Docs: [Kanban](https://hermes-agent.nousresearch.com/docs/user-guide/features/kanban),
[Kanban Multi-Gateway](https://hermes-agent.nousresearch.com/docs/user-guide/features/kanban-multi-gateway),
[Kanban Worker Lanes](https://hermes-agent.nousresearch.com/docs/user-guide/features/kanban-worker-lanes).

### 7. Plugins, hooks, MCP — discovery is per-home, hooks are trusted-by-placement

Plugins guide: user plugins `~/.hermes/plugins/` (i.e. `$HERMES_HOME/plugins/`); gateway does **not** load
project-local `./.hermes/plugins/` (`HERMES_ENABLE_PROJECT_PLUGINS` warns, no effect on gateway sessions);
general user plugins disabled by default until named in `plugins.enabled` (upgrades grandfather pre-existing user
plugins; bundled standalone plugins are *not* grandfathered); gateway hooks `~/.hermes/hooks/<name>/` (`HOOK.yaml` +
`handler.py`) are **not** gated by `plugins.enabled/disabled` — placement is the opt-in. Bundled platform/backend,
memory (`plugins/memory/`, exactly one active via `memory.provider`), context-engine, and model-provider plugins have
separate loaders/collision rules (user model-providers override bundled same-name; bundled memory providers win
collisions). Plugin install auth order: `.env` `GITHUB_TOKEN`/`GH_TOKEN` → `gh` login → ssh-agent; token never written
to plugin `.git/config`. MCP: config-driven `mcp_servers.<name>`; stdio child env = safe baseline + agent's scoped
secret-source names + server `env:` — "no default-agent fallthrough".
Docs: [Plugins](https://hermes-agent.nousresearch.com/docs/user-guide/features/plugins),
[Hooks](https://hermes-agent.nousresearch.com/docs/user-guide/features/hooks),
[MCP](https://hermes-agent.nousresearch.com/docs/user-guide/features/mcp).

### 8. Secrets — `.env` per home; external sources are opt-in and scope-checked

Env-var reference headnote: secrets in home `.env` (process env also read), prefer `config.yaml` for non-secrets;
some documented vars are process-only/internal — don't commit them to `.env` just because documented.
Profiles/multiplexing docs describe secret-source scoping (`.op.env`/1Password-style sources resolved only for the
served agent; a host gateway serving a parked/externally-run agent resolves none of its sources).
Media-attachment denylist covers every home under `profiles/` plus root (`.env`, `auth.json`, `state.db`, sessions,
token stores). Backup/export strips API keys and drops shell-hook approvals/plugin capability grants/command allowlist
on import. Docs: [Environment Variables](https://hermes-agent.nousresearch.com/docs/reference/environment-variables),
[Profiles §distributions](https://hermes-agent.nousresearch.com/docs/user-guide/profiles),
[Multiplexing Internals](https://hermes-agent.nousresearch.com/docs/developer-guide/multiplexing-gateway).

### 9. Skills curator — per-agent, agent-created only, off-switches exist

Curator guide: background pass over **agent-created** skills only (`~/.hermes/skills/.usage.json` provenance;
bundled/hub exempt, hand-written/`created_by: learn` not curated; `curator.prune_builtins` opts bundled into archival
only; hub never). Defaults: 7-day interval (first tick seeds `last_run_at`, defers a full interval), stale 14d →
archive 30d to `~/.hermes/skills/.archive/`, never auto-deletes; LLM consolidation off by default (50–100 aux calls).
Pinned and cron-referenced skills skip auto-transitions; locks are per-agent. Disable per agent: `curator.enabled: false`
in that agent's `config.yaml`. Multiple serve processes for the same agent can race the interval check.
Docs: [Curator](https://hermes-agent.nousresearch.com/docs/user-guide/features/curator).

### 10. Memory — per-home files + state DB; external providers run alongside

Memory guide: `MEMORY.md`/`USER.md` under `$HERMES_HOME/memories/`, frozen snapshot at session start, no auto-compact;
`sessions` FTS in `$HERMES_HOME/state.db`. Per-agent: `hermes -p work` reads `profiles/work/memories/`, never root's.
External providers (Honcho/Mem0/Supermemory/Hindsight…) run *alongside* built-in, selected by `memory.provider`;
`write_approval` stages non-CLI writes. Docs: [Memory](https://hermes-agent.nousresearch.com/docs/user-guide/features/memory),
[Memory Providers](https://hermes-agent.nousresearch.com/docs/user-guide/features/memory-providers).

### 11. Model routing — per-agent config, per-task override, auxiliary routes

Kanban guide §per-task model override + agent configs: orchestrator on frontier model, workers on cheap models is the
intended split; dispatcher injects assignee-scoped `HERMES_HOME` so each worker reads its own `config.yaml`.
Auxiliary paths are separately routable: `auxiliary.kanban_decomposer`, `auxiliary.background_review` (same-model route
inherits parent reasoning effort; *different*-model route honours its own — routing the review off-model changes cost
and prefix-cache behaviour), `auxiliary.profile_describer`. `HERMES_MODEL` env override exists (cron scheduler use;
prefer `config.yaml`).
Docs: [Kanban §Model routing](https://hermes-agent.nousresearch.com/docs/user-guide/features/kanban),
[Memory §background review](https://hermes-agent.nousresearch.com/docs/user-guide/features/memory),
[Configuration](https://hermes-agent.nousresearch.com/docs/user-guide/configuration).

### 12. GitHub tooling — per-agent `GH_CONFIG_DIR`, ambient only for unassigned work

Environment variables: `GH_TOKEN` honoured wherever `GITHUB_TOKEN` read (Skills Hub, git credentials, update checks;
desktop falls back to `gh` CLI login, then anonymous). Kanban GitHub guard: token in the agent's `.env`/secret source,
`GH_CONFIG_DIR` from the agent's own `.env`, "never the ambient login of the process completing the card… unassigned
cards still use the ambient" `~/.config/gh`. `hermes doctor` probes `GITHUB_TOKEN`/`GH_TOKEN` against api.github.com.
Docs: [Environment Variables §GitHub](https://hermes-agent.nousresearch.com/docs/reference/environment-variables),
[Kanban §GitHub guard](https://hermes-agent.nousresearch.com/docs/user-guide/features/kanban),
[Plugins §install auth](https://hermes-agent.nousresearch.com/docs/user-guide/features/plugins).

### 13. Schedules (cron) — per-home jobs, gateway-ticker driven

Cron guide: jobs are agent-scoped (live with the agent home alongside config/memory/sessions), managed via the single
`cronjob_manage` tool; job notes capped (16 KiB/job value, 64 KiB total), outputs under `cron/output/JOB_ID/`
(newest 50 kept by default). Scheduled *Kanban* runs use `hermes kanban schedule` parks, not cron jobs — different
mechanism. A scheduled agent cannot create/edit/remove other jobs unless opted in (`cron.*` config). Cloned agents do
**not** inherit cron (would double-run with same job ids).
Docs: [Cron](https://hermes-agent.nousresearch.com/docs/user-guide/features/cron),
[Profiles §clone](https://hermes-agent.nousresearch.com/docs/user-guide/profiles).

## Gaps / unresolved in upstream docs (verify before relying)

1. **Gateway ports/sockets per root** — multiplexing docs describe one host process per root but the port/PID-file
   derivation for a *second root* (vs second profile) was not pinned down in the pages read; do not assume no conflict.
2. **Model fallback chains** — per-agent/per-task/auxiliary routing documented; a general fallback-provider chain
   (provider failover order) was not evidenced in the pages read. Treat as unconfigured unless found in `config.yaml` schema.
3. **`HERMES_RUNTIME_DIR` / PM store location per project** — PM developer workflow documents the env override pattern,
   but the exact precedence vs default PM store for an existing `~/.local/bin/hermes` install was not fully traced.
4. **Docs churn** — configuration page moved (`/user-guide/configuration` 404s in raw tree at read time); several pages
   are very large and still being revised (profiles now "Agents"). Pin doc revision when citing in later work.
5. **Secret-source (`secrets:`/`.op.env`) resolution order** across root/agent/process env is described in prose, not a
   single precedence table — empirically test before trusting isolation (see T6 below).

## Coexistence tests

Run only against disposable synthetic homes in an isolated test environment, never the operator's personal installation. Use the managed binary by absolute path.

- **T1 Home scoping:** with contract env, `hermes profile list`/`config path`-equivalent shows the new root; `~/.hermes`
  mtimes/hashes unchanged after a trivial session.
- **T2 No alias/PATH mutation:** `~/.local/bin/` listing and shell rc files unchanged; wrapper never writes them.
- **T3 Kanban isolation:** create a throwaway task in new home; assert absent from `~/.hermes/kanban.db` and vice versa;
  `HERMES_KANBAN_DB` pin wins over a stray `current` pointer.
- **T4 Gateway non-interference:** no new unit/process/socket; existing gateway (if running) still serves only its own
  root's agents; new root absent from its roster.
- **T5 Two-writer guard:** second concurrent process on new home is refused/locked by wrapper; memory files show single writer.
- **T6 Secret scope:** sentinel token placed in *existing* `~/.hermes/.env` and in wrapper's parent env must not appear
  in new agent's tool subprocess env, MCP child env, or logs; root `auth.json` lookup must miss in new root.
- **T7 Ambient HOME:** with `terminal.home_mode: profile`, tool subprocess `HOME` = new root's `home/`; `gh auth status`
  must not find any credentials inside the worker.
- **T8 Plugin hygiene:** `plugins list` in new home shows nothing enabled; dropping a canary plugin into *existing*
  `~/.hermes/plugins/` does not load in new home (and vice versa); hooks dir empty.
- **T9 Curator off:** `curator status` in new home reports disabled; existing home's `.usage.json` untouched.
- **T10 Model pin:** new agent reports its configured model/provider with no network catalog query on create; aux routes recorded.
- **T11 Cron empty:** new home has no jobs file/entries; existing home's cron untouched.
- **T12 PM non-mutation:** `hermes pm doctor` (read scope: new-root env only) before/after identical; no raw pip/uv used.

## Bottom line

Upstream Hermes already provides the isolation primitive — `HERMES_HOME` as a root, with profiles/Kanban/cron/memory/
plugins scoped beneath it — but *inside one root* there are deliberate fallthroughs (root `auth.json`, shared default
Kanban DB, shared user-HOME CLI state, gateway multiplexing) that make a mere profile unsafe for coexistence.
Use a separate runtime and data root, no host aliases, no personal gateway and no inherited credentials. A separate home alone is not an OS sandbox.
