"""The SES IAM user can read what the admin Email Statistics page needs.

Regression: the user could only send email, so the page showed "Unable to fetch SES
quota" and "Grant ce:GetCostAndUsage permission" in production.
"""

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
MAIN_TF = ROOT / "terraform" / "main.tf"
if not MAIN_TF.exists():  # terraform/ isn't in the Docker image (.dockerignore)
    pytest.skip(
        "terraform/ not present (running inside the image)", allow_module_level=True
    )

STATS_CALLS = ROOT / "app" / "admin" / "email_stats.py"


def _policy_block(name: str) -> str:
    match = re.search(
        rf'resource "aws_iam_user_policy" "{name}" \{{(.*?)\n\}}',
        MAIN_TF.read_text(),
        re.S,
    )
    assert match, f'main.tf should declare aws_iam_user_policy "{name}"'
    return match.group(1)


def _actions(block: str) -> set[str]:
    return {
        action
        for group in re.findall(r"Action\s*=\s*(\[[^\]]*\])", block)
        for action in json.loads(group)
    }


def test_stats_policy_attached_to_ses_user():
    block = _policy_block("email_stats_read")
    assert re.search(r"user\s*=\s*aws_iam_user\.ses_sender\.name", block)


def test_stats_policy_grants_what_the_page_calls():
    actions = _actions(_policy_block("email_stats_read"))
    assert actions == {
        "ses:GetSendQuota",
        "ses:GetSendStatistics",
        "ce:GetCostAndUsage",
    }
    calls = STATS_CALLS.read_text()
    for call in ("get_send_quota", "get_send_statistics", "get_cost_and_usage"):
        assert f".{call}(" in calls, f"email_stats.py no longer calls {call}"


def test_stats_policy_is_read_only():
    actions = _actions(_policy_block("email_stats_read"))
    assert all(a.split(":")[1].startswith("Get") for a in actions)


def test_send_policy_unchanged():
    actions = _actions(_policy_block("ses_send"))
    assert actions == {"ses:SendRawEmail", "ses:SendEmail"}
