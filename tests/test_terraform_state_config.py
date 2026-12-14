"""Terraform state (which holds secrets) must stay encrypted and locked."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
VERSIONS_TF = ROOT / "terraform" / "versions.tf"
WORKFLOW = ROOT / ".github" / "workflows" / "terraform.yml"
if not VERSIONS_TF.exists():  # terraform/ isn't in the Docker image (.dockerignore)
    pytest.skip(
        "terraform/ not present (running inside the image)", allow_module_level=True
    )


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))


def _backend() -> str:
    match = re.search(r'backend "s3" \{(.*?)\n  \}', VERSIONS_TF.read_text(), re.S)
    assert match, 'versions.tf should declare a backend "s3" block'
    return match.group(1)


def test_state_is_encrypted():
    assert re.search(r"^\s*encrypt\s*=\s*true\s*$", _backend(), re.M)


def test_state_is_locked_with_s3_lockfile():
    assert re.search(r"^\s*use_lockfile\s*=\s*true\s*$", _backend(), re.M)


def test_required_version_supports_lockfile():
    match = re.search(r'required_version = ">= ([\d.]+)"', VERSIONS_TF.read_text())
    assert match
    assert _version(match.group(1)) >= (1, 10)


def test_ci_terraform_supports_lockfile():
    match = re.search(r'terraform_version: "([\d.]+)"', WORKFLOW.read_text())
    assert match, "terraform.yml should pin terraform_version"
    assert _version(match.group(1)) >= (1, 10)
