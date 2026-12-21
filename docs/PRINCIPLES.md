# Engineering principles

These are acceptance criteria for future features, not claims about an existing engine. The [ClawSweeper retirement](../research/clawsweeper-retirement.md) documents a scope cut, not a proven single cause.

| Invariant | Required failure case |
|---|---|
| Bound every loop | Exhaust time, attempts, concurrency or spend; pause with progress intact. Retries cannot reset the budget. |
| Separate judgment from authority | A worker recommends its own patch for publication. Without independent evidence and a grant, nothing happens. |
| Require inspectable evidence | Missing or malformed results require fresh verification, not interpretation of prose. |
| Bind decisions to revisions | Change a reviewed input before delivery. Prior approval cannot apply to the new input. |
| Recover without duplicate effects | Lose a response after publication. Reconcile against the target before retrying. |
| Keep capabilities independent | Disable research, semantic search or publishing. Read-only review still works. |
| Give workers least privilege | An untrusted task cannot access publisher credentials, unrelated projects or the operator home. Missing containment blocks it. |
| Audit learning | A newly created or edited skill cannot run in normal workers without explicit approval of that version. |
| Preserve operator control | Stop or revoke a grant mid-run. Block new actions and record any already in flight. |
| Justify complexity | Before adding an orchestrator, backend or model pass, demonstrate an unmet need and a measurable benefit against the simpler path. |
