"""The production image keeps code read-only and doesn't bake in local uploads."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if not (ROOT / "Dockerfile").exists():  # not copied into the image (.dockerignore)
    pytest.skip(
        "Dockerfile not present (running inside the image)", allow_module_level=True
    )
DOCKERFILE = (ROOT / "Dockerfile").read_text()
DOCKERIGNORE = (ROOT / ".dockerignore").read_text().splitlines()


def _instructions() -> list[tuple[str, str]]:
    """(INSTRUCTION, args) pairs, with backslash continuations joined."""
    joined = DOCKERFILE.replace("\\\n", " ")
    result = []
    for line in joined.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        keyword, _, args = line.partition(" ")
        result.append((keyword.upper(), args.strip()))
    return result


def test_app_user_exists_for_later_non_root_switch():
    runs = " ".join(args for keyword, args in _instructions() if keyword == "RUN")
    assert "useradd --system --uid 10001" in runs


def test_only_uploads_is_handed_to_the_app_user():
    runs = " ".join(args for keyword, args in _instructions() if keyword == "RUN")
    assert "chown app:app /app/uploads" in runs
    assert "chown -R app" not in runs  # code must stay root-owned
    assert "chmod -R a+rX,go-w /app" in runs  # readable, not writable


def test_local_uploads_are_not_copied_into_the_image():
    assert "uploads" in [line.strip() for line in DOCKERIGNORE]
