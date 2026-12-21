# Why ClawSweeper retired repair / autofix / automerge / issue implementation

**Short answer.** On **2026-10-11** the maintainers stopped admitting new repair
work in `openclaw/clawsweeper` and deleted the executors the same day. The
owner approved removing these capabilities rather than leaving disabled paths.
The PRs document that decision, but not what prompted it
([#1925](https://github.com/openclaw/clawsweeper/pull/1925),
[#1929](https://github.com/openclaw/clawsweeper/pull/1929)). Exact-head review,
apply, and the exact-review queue were deliberately kept. All repair-family
commands now get one reply: `` `@clawsweeper <name>` is retired; ClawSweeper now
only reviews. ``
([source](https://github.com/openclaw/clawsweeper/blob/main/src/repair/comment-router-core.ts)).

## Timeline (all merged, author obviyus unless noted)

| Date (UTC) | PR | What it did |
|---|---|---|
| 2026-07-18 | [#667](https://github.com/openclaw/clawsweeper/pull/667) | *Context, not a cause:* binds automerge execution to the planned head after drift was found (see below). |
| 2026-10-11 09:19 | [#1920](https://github.com/openclaw/clawsweeper/pull/1920) | Retires completed manual proof tooling “selected in the owner-approved deslop census” (−12,137 lines net). |
| 2026-10-11 10:38 | [#1925](https://github.com/openclaw/clawsweeper/pull/1925) | **Admission stop.** Deletes repair admission/execution workflows (cluster intake/worker, issue-implementation intake+backfill, self-heal, automerge-e2e); retired commands get a deduplicated reply, no label/dispatch/merge. Publisher retained for in-flight drain. 52 files, +207 / −5,199. |
| 2026-10-11 11:00 | [#1928](https://github.com/openclaw/clawsweeper/pull/1928) | Retires the post-review live-proof stack that repaired/attached proof after review. |
| 2026-10-11 15:47 | [#1929](https://github.com/openclaw/clawsweeper/pull/1929) | **Executor deletion.** Deletes repair publishers, executors, issue-implementation intake (`issue-implementation-intake.ts`, −1,732 lines alone), prompts, docs, tests. API-reported scale: **359 files, 1,594 additions, 100,712 deletions** (includes tests/docs/prompts) — see [API](https://api.github.com/repos/openclaw/clawsweeper/pulls/1929). Gated on a drain check: no in-progress repair workers/publishers at 2026-10-11T12:18Z. |
| 2026-10-11 16:18 | [#1930](https://github.com/openclaw/clawsweeper/pull/1930) | Removes repair-only dashboard UI, automerge telemetry and `/api/automerge-metrics` (now 404). |
| 2026-10-15 03:37–04:39 | [#2020](https://github.com/openclaw/clawsweeper/pull/2020), [#2023](https://github.com/openclaw/clawsweeper/pull/2023) | Cleanup of leftovers: retired automerge marker helpers; labels/schema field no longer change live review behaviour (below). |
| 2026-10-29 / 2026-11-26 | [#2094](https://github.com/openclaw/clawsweeper/pull/2094), [#2233](https://github.com/openclaw/clawsweeper/pull/2233) | Follow-ups: `stop` no longer drops protection when its label write fails; ready reviews no longer report “needs human” for lacking retired repair labels. |

Current state is documented in the repo
[`README.md`](https://github.com/openclaw/clawsweeper/blob/main/README.md):
“Repair, autofix, automerge, issue implementation, fix-ci, and address-review
commands are retired.” Canonical commands are now only `review`, `re-review`,
`explain`, `stop`.

## Per-command differences

Pre-retirement semantics are from the [README before #1925](https://github.com/openclaw/clawsweeper/blob/d803cacea/README.md);
post-retirement handling is uniform at the router, but the
*cleanup* differed per lane.

| Command | Before | Retirement difference |
|---|---|---|
| `fix` / repair (generic) | Routed opted-in PRs into a bounded Codex review/fix loop; deterministic executor owned pushes/labels/merge gates. | Admission stopped in #1925; executors+publisher deleted in #1929. |
| `fix ci`, `address review`, `rebase` | Dispatched the repair worker **only** for ClawSweeper PRs or PRs already opted into `clawsweeper:autofix`/`clawsweeper:automerge` — they could not opt a PR in themselves. | Same retired reply; no separate opt-in path survives. Internal `fix-ci`/`address-review` action markers still exist in admission code but now only route to the retired/`clawsweeper_auto_repair` classification, not execution ([source](https://github.com/openclaw/clawsweeper/blob/main/src/repair/comment-router/admission.ts)). |
| `autofix` | Labels the PR, adopts its branch job, dispatches exact-head review, enters review/fix loop **without merging**; clean review + green checks removes the label and leaves the PR open. | #1925/#1929 as above, plus #2023: the label no longer exempts items from maintainer-request/quiet-window/once-per-PR review rules. |
| `automerge` | As autofix, plus merge only after exact-head review, required checks, mergeability, security and policy gates; draft PRs were fix-only until ready. | Additionally: #2023 stops selecting `status: 🚀 automerge armed` (catalog kept so sync replaces it) and removes the required `mergeRiskOptions[].automergeInstruction` schema field (old records still load, field dropped on read); #1930 deletes automerge telemetry/`/api/automerge-metrics`. |
| `implement issue` / issue implementation | Maintainer (`admin`/`maintain`/`write`) could create an issue-to-PR job; with `CLAWSWEEPER_AUTO_IMPLEMENT_ISSUES=1`, eligible reviewed issues auto-dispatched Codex to open one guarded PR (`clawsweeper:autogenerated`, then `clawsweeper:autofix` loop; **generated PRs never automerged**). | Intake/backfill workflows deleted already in #1925 (earliest of the family); intake/dispatch/outcome code deleted in #1929. `autoImplementationCandidate` schema cleanup was explicitly deferred as “a later owner decision” in #1929 and #1930. |
| Other October removals | Cluster repair, gitcrawl repair, self-heal/proof commands. | Named alongside the above in #1925/#1929; not migrated into the kept review lane. |

At the router the treatment is uniform: any intent other than
`re_review`/`stop`/`explain`/`help` is marked `retired`, and the reply is the
“now only reviews” line above
([source](https://github.com/openclaw/clawsweeper/blob/main/src/repair/comment-router.ts)).

## What remained (in ClawSweeper, and elsewhere)

- **Kept:** `review`/`re-review`/`explain`/`stop`, exact-review queue, apply
  (guarded closes still exist), review publication, historical records and
  typed decision readers. #1929: “Review, apply, exact-review queue and its
  publication/maintenance paths remain supported.”
- **Labels remain but changed meaning:** `clawsweeper:autofix`/`automerge` stay
  on items and “still protect an item from close proposals”, but “no longer
  change review admission” (README; #2023, which counted 27 open labelled items
  on 2026-10-15 — 20 autofix, 7 automerge). `stop` still adds
  `clawsweeper:human-review` before removing repair-loop labels.
- **Historical documentation:** the [README](https://github.com/openclaw/clawsweeper/blob/main/README.md) still mentions an issue-implementation backfill workflow. [#1925](https://github.com/openclaw/clawsweeper/pull/1925/files) removed that workflow; this reference is not evidence of a working alternative.

## Why — maintainer rationale vs. inference

Direct statements:

- #1925: “The owner is retiring issue implementation, cluster repair, autofix,
  automerge, self-heal, and command-triggered repair/proof automation. This
  first change removes their execution/admission workflows and automatic
  implementation dispatches, not the shared review/apply control plane.”
- #1929: “Retire the owner-approved autofix, automerge, issue fixer, gitcrawl
  and cluster-repair execution paths after the admission stop in #1925. Delete
  the repair result publisher, executor implementations, obsolete
  configuration, tests and operational documentation rather than leaving
  disabled parallel paths.”
- The contemporaneous [#1920](https://github.com/openclaw/clawsweeper/pull/1920)
  describes *manual proof tooling* as “selected in the owner-approved deslop
  census”. That provides context for a broader cleanup, not a specific reason
  for removing repair.

Context, **not** proof of cause: three months earlier,
[#667](https://github.com/openclaw/clawsweeper/pull/667) (merged 2026-07-18)
fixed automerge planned-head drift — “Automerge planning produced a
deterministic result without recording the exact pull-request head it reviewed.
Execution then read the live head and could continue against a newer
contributor revision, crossing the planning/execution trust boundary.” It
shows the repair/automerge trust-boundary surface was actively being hardened
in July; nothing in #667, #1925 or #1929 cites it, or any incident, cost,
safety event, or usage metric, as the reason for retirement.

## Explicit unknowns

- The underlying owner decision record; the PRs do not link to it.
- The trigger for 2026-10-11 specifically, and any usage/cost/safety data
  behind the decision — none is stated in the PR bodies, reviews or comments
  checked.
- Whether any lane was re-implemented outside `openclaw/clawsweeper` under
  another name (no successor is named in the deciding PRs).
- Exact production rollout timing. The timeline records GitHub merges, not
  independently verified deployments.
