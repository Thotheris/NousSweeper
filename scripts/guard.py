"""Reject private paths even if force-added or removed in a later commit."""

import re
import shutil
import subprocess
import sys
from pathlib import Path

PRIVATE = re.compile(
    r"(?:^|/)(?:\.env[^/]*|[^/]+\.env(?:\.[^/]*)?|credentials[^/]*|secrets?[^/]*|"
    r"id_(?:rsa|ed25519)[^/]*|\.(?:aws|ssh|hermes|qmd|noussweeper|netrc|npmrc)|"
    r"[^/]*\.(?:key|p12|pfx|pem|jks|log|jsonl|db|sqlite3?)(?:-[^/]*)?)(?:/|$)",
    re.I,
)


def forbidden(name: str) -> bool:
    return name != ".env.example" and PRIVATE.search(name) is not None


def main() -> int:
    staged = sys.argv[1:] == ["--staged"]
    if staged:
        args = ["diff", "--cached", "--diff-filter=ACMRT"]
    else:
        args = ["log", "--all", "-m", "--format=", "--diff-filter=ACMRT"]
    names = subprocess.check_output(["git", *args, "--no-renames", "--name-only", "-z"])
    if any(forbidden(n.decode(errors="replace")) for n in names.split(b"\0")):
        sys.exit("Private path detected. Inspect staged files or outgoing history locally.")
    local = Path(".git/tools/gitleaks").resolve()
    scanner = str(local) if local.is_file() else shutil.which("gitleaks")
    if not scanner:
        sys.exit("Install Gitleaks 8.30.1 before committing or pushing.")
    mode = "--staged" if staged else "--log-opts=--all"
    return subprocess.run([scanner, "git", "--redact", "--no-banner", mode], check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
