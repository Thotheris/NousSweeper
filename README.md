# NousSweeper

Self-hosted maintenance and repository intelligence for **existing** local Git and GitHub projects, powered by [Hermes Agent](https://github.com/NousResearch/hermes-agent).

**Design stage.** This repository contains the project plan, research and working publication safeguards. There is no runnable sweeper yet. No Hermes installation or credentials are needed to contribute.

## What we're building

Start with a private, read-only review. Find duplicate work, inspect changes and CI, and show the evidence behind each recommendation. Search the project's code, history and agent activity independently of automation. The planned runtime is [separate from personal Hermes](docs/adr/0003-private-hermes-runtime.md).

Ghost Mode will rehearse patches and tests in isolation after explicit inference consent. Making changes, publishing and merging will require separate permissions. Automatic merging and research are off by default. The system will not scaffold new applications.

## Start here

- [Six phases and exit criteria](docs/ROADMAP.md) · [Implementation plan](docs/IMPLEMENTATION-PLAN.md)
- [Principles](docs/PRINCIPLES.md) · [Architecture](docs/ARCHITECTURE.md) · [Security model](docs/SECURITY-MODEL.md) · [Glossary](GLOSSARY.md)
- Decisions: [authority](docs/adr/0001-separate-authority.md), [memory](docs/adr/0002-rebuildable-memory.md), [runtime isolation](docs/adr/0003-private-hermes-runtime.md)
- Research: [Hermes reuse](research/hermes-reuse.md), [ClawSweeper retirement](research/clawsweeper-retirement.md), [review lifecycle](research/maintenance-lifecycle.md), [QMD](research/repository-memory.md)

See [contributing](CONTRIBUTING.md) and [security reporting](SECURITY.md). Independent project inspired by [ClawSweeper](https://github.com/openclaw/clawsweeper). [MIT](LICENSE).
