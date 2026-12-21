import pytest
from guard import forbidden


@pytest.mark.parametrize(
    "path",
    [
        ".env",
        "ui/.env.production",
        "api/prod.env",
        "a/.ENV",
        "a/.env.example",
        "x/key.pem",
        "secrets/token",
        "a/.hermes/x",
        "state.sqlite-wal",
        "agent.jsonl",
    ],
)
def test_private_paths(path: str) -> None:
    assert forbidden(path)


@pytest.mark.parametrize("path", [".env.example", "docs/SECURITY-MODEL.md", "src/env.py"])
def test_publishable_paths(path: str) -> None:
    assert not forbidden(path)
