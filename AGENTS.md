# Working on NousSweeper

Maintain existing projects only. This repository currently contains a design and publication safeguards, not a working maintenance engine.

- Before implementing a phase, read docs/IMPLEMENTATION-PLAN.md and docs/ROADMAP.md. Keep README status tied to demonstrated behavior.
- Before adding agent infrastructure, check research/hermes-reuse.md and verify upstream support. Follow docs/adr/0003-private-hermes-runtime.md. Never use, configure, upgrade or stop a personal Hermes installation for this project.
- For domain changes use GLOSSARY.md. For changes to policy, workers or delivery read docs/PRINCIPLES.md, docs/ARCHITECTURE.md and docs/SECURITY-MODEL.md. Record costly tradeoffs in docs/adr/.
- Never grant a worker publication authority, weaken a guard to pass CI, or run untrusted project commands on the host. Preserve working changes. Require human review for changes to safeguards.
- Keep credentials, local reports, agent traces and indexes out of Git and prompts. Use synthetic fixtures. Do not print secrets on failure.
- Follow CONTRIBUTING.md for validation. Exercise affected failure paths as well as success; report commands, results and any unverified surfaces. Do not push, merge or publish without explicit authorization.
