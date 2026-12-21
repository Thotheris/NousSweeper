# Contributing

Use Python 3.12+, uv and [Gitleaks 8.30.1](https://github.com/gitleaks/gitleaks/releases/tag/v8.30.1) on PATH. Review the hooks before enabling them in a trusted clone. No service credentials are needed.

```sh
uv sync --locked
git config --local core.hooksPath .githooks
uv run ruff check
uv run ruff format --check
uv run ty check scripts
uv run pytest -q
python3 scripts/guard.py --staged
python3 scripts/guard.py
```

The pre-commit hook checks the index, including force-added paths. Pre-push checks all local refs, including files deleted in later commits. Keep outgoing commits on local branches. Hooks are local and bypassable; CI checks fetched history **after** upload. Never rely on CI to prevent disclosure. See [security](SECURITY.md).

Open a focused PR against main. Explain the behavior, evidence, cost and security implications. Keep review and publishing separate; use disposable fixtures, not real user data. Discuss changes to project scope or safety rules first.
