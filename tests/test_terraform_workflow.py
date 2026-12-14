"""The Terraform workflow runs with least privilege and never runs fork code."""

import re
from pathlib import Path

import pytest

WORKFLOW = (
    Path(__file__).resolve().parent.parent / ".github" / "workflows" / "terraform.yml"
)
if not WORKFLOW.exists():  # .github isn't in the Docker image (.dockerignore)
    pytest.skip(
        "workflow not present (running inside the image)", allow_module_level=True
    )
TEXT = WORKFLOW.read_text()


def _steps() -> dict[str, str]:
    """Map each step name to its block of YAML text."""
    parts = re.split(r"\n      - name: ", TEXT)
    return {part.splitlines()[0].strip(): part for part in parts[1:]}


def test_token_is_read_only():
    assert re.search(r"^permissions:\n  contents: read\n", TEXT, re.M)


def test_pr_runs_cannot_cancel_a_pending_master_apply():
    match = re.search(r"^concurrency:\n  group: (.+)\n", TEXT, re.M)
    assert match
    group = match.group(1)
    assert "pull_request.number" in group  # PRs queue separately...
    assert "'master'" in group  # ...from master plan/apply runs


def test_fork_pull_requests_are_skipped():
    assert "github.event.pull_request.head.repo.full_name == github.repository" in TEXT


def test_secrets_only_in_steps_that_talk_to_aws():
    before_steps = TEXT[: TEXT.index("    steps:")]
    assert "secrets." not in before_steps, "no secrets at workflow or job level"
    with_secrets = {name for name, block in _steps().items() if "secrets." in block}
    assert with_secrets == {"Terraform Init", "Terraform Plan", "Terraform Apply"}


def test_db_password_only_for_plan():
    steps = _steps()
    assert "MYSQL_PASSWORD" in steps["Terraform Plan"]
    assert "MYSQL_PASSWORD" not in steps["Terraform Apply"]


def test_apply_only_on_master():
    apply = _steps()["Terraform Apply"]
    assert "github.ref == 'refs/heads/master'" in apply
    assert "github.event_name == 'push'" in apply


def test_checkout_does_not_persist_token():
    assert "persist-credentials: false" in _steps()["Checkout"]
