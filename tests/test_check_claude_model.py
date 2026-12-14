"""Tests for scripts/check_claude_model.py (weekly Claude model availability check)."""

import importlib.util
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import anthropic
import pytest
import requests

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check_claude_model.py"
if not SCRIPT.exists():  # scripts/ isn't in the Docker image (.dockerignore)
    pytest.skip(
        "scripts/ not present (running inside the image)", allow_module_level=True
    )
_spec = importlib.util.spec_from_file_location("check_claude_model", SCRIPT)
ccm = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ccm  # dataclasses look the module up here
_spec.loader.exec_module(ccm)

PAGE = """
| API Model Name | Current State | Deprecated | Tentative Retirement Date |
|:--|:--|:--|:--|
| claude-opus-5-5 | Active | N/A | Not sooner than September 22, 2027 |
| claude-opus-4-5-20251101 | Deprecated | November 23, 2026 | January 22, 2027 |
| claude-sonnet-5-5 | Active | N/A | Not sooner than September 28, 2027 |
| claude-sonnet-4-5-20250929 | Retired | September 30, 2026 | November 30, 2026 |
"""


def _status_error(cls, code):
    response = MagicMock(status_code=code, headers={})
    return cls(message=f"error {code}", response=response, body=None)


def _client(retrieve_side_effect=None):
    client = MagicMock()
    if retrieve_side_effect is not None:
        client.models.retrieve.side_effect = retrieve_side_effect
    else:
        client.models.retrieve.return_value = MagicMock(
            id="claude-sonnet-5-5", display_name="Claude Sonnet 5.5"
        )
    return client


def _page_response(text=PAGE):
    resp = MagicMock(text=text)
    resp.raise_for_status.return_value = None
    return resp


class TestReadConfiguredModel:
    def test_reads_model_from_ai_service(self):
        from app.admin.ai_service import CLAUDE_MODEL

        assert ccm.read_configured_model() == CLAUDE_MODEL

    def test_missing_constant_raises(self, tmp_path):
        f = tmp_path / "x.py"
        f.write_text("OTHER = 'x'\n")
        with pytest.raises(ValueError):
            ccm.read_configured_model(f)


class TestParseDeprecations:
    def test_active(self):
        row = ccm.parse_deprecations(PAGE, "claude-sonnet-5-5")
        assert row.state == "Active"
        assert "September 28, 2027" in row.retirement

    def test_deprecated_via_dated_id(self):
        row = ccm.parse_deprecations(PAGE, "claude-opus-4-5")
        assert row.model_id == "claude-opus-4-5-20251101"
        assert row.state == "Deprecated"
        assert row.retirement == "January 22, 2027"

    def test_retired(self):
        assert ccm.parse_deprecations(PAGE, "claude-sonnet-4-5").state == "Retired"

    def test_prefix_does_not_match_other_model(self):
        # claude-opus-5 must not match claude-opus-5-5
        assert ccm.parse_deprecations(PAGE, "claude-opus-5") is None

    def test_missing(self):
        assert ccm.parse_deprecations(PAGE, "claude-nope-1") is None


class TestRun:
    @patch.object(ccm.requests, "get")
    def test_ok(self, mock_get):
        mock_get.return_value = _page_response()
        result = ccm.run("claude-sonnet-5-5", _client())
        assert result.status == "ok"
        assert result.reasons == []

    @patch.object(ccm.requests, "get")
    def test_not_found_is_problem(self, mock_get):
        mock_get.return_value = _page_response()
        client = _client(_status_error(anthropic.NotFoundError, 404))
        result = ccm.run("claude-sonnet-5-5", client)
        assert result.status == "problem"
        assert result.availability == "not_found"

    @patch.object(ccm.requests, "get")
    def test_deprecated_is_problem_even_if_available(self, mock_get):
        mock_get.return_value = _page_response()
        result = ccm.run("claude-opus-4-5", _client())
        assert result.status == "problem"
        assert "Deprecated" in result.reasons[0]
        assert "Next steps" in ccm.render_report(result)

    @patch.object(ccm.requests, "get")
    def test_page_unreachable_is_warning(self, mock_get):
        mock_get.side_effect = requests.ConnectionError("down")
        result = ccm.run("claude-sonnet-5-5", _client())
        assert result.status == "warning"
        assert "Could not fetch" in result.deprecation_error

    @patch.object(ccm.requests, "get")
    def test_api_connection_error_is_warning(self, mock_get):
        mock_get.return_value = _page_response()
        client = _client(anthropic.APIConnectionError(request=MagicMock()))
        result = ccm.run("claude-sonnet-5-5", client)
        assert result.status == "warning"
        assert result.availability == "error"

    @patch.object(ccm.requests, "get")
    def test_auth_error_is_warning_not_problem(self, mock_get):
        mock_get.return_value = _page_response()
        client = _client(_status_error(anthropic.AuthenticationError, 401))
        assert ccm.run("claude-sonnet-5-5", client).status == "warning"

    @patch.object(ccm.requests, "get")
    def test_model_missing_from_table_is_warning(self, mock_get):
        mock_get.return_value = _page_response("no table here")
        assert ccm.run("claude-sonnet-5-5", _client()).status == "warning"


class TestHashAndOutputs:
    def test_hash_stable_and_changes_with_state(self):
        dep = ccm.Deprecation("m", "Deprecated", "a", "b")
        r1 = ccm.evaluate("m", "available", "", dep, None)
        r2 = ccm.evaluate("m", "available", "", dep, None)
        r3 = ccm.evaluate(
            "m", "available", "", ccm.Deprecation("m", "Retired", "a", "b"), None
        )
        assert r1.hash == r2.hash
        assert r1.hash != r3.hash

    @patch.object(ccm.requests, "get")
    @patch.object(ccm.anthropic, "Anthropic")
    def test_main_writes_github_outputs(
        self, mock_cls, mock_get, tmp_path, monkeypatch
    ):
        mock_cls.return_value = _client()
        mock_get.return_value = _page_response()
        out = tmp_path / "out"
        summary = tmp_path / "summary"
        report = tmp_path / "report.md"
        monkeypatch.setenv("GITHUB_OUTPUT", str(out))
        monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))

        assert (
            ccm.main(["--model", "claude-sonnet-5-5", "--report-file", str(report)])
            == 0
        )
        outputs = out.read_text()
        assert "status=ok" in outputs
        assert "model=claude-sonnet-5-5" in outputs
        assert "hash=" in outputs
        assert "claude-sonnet-5-5" in report.read_text()
        assert summary.read_text() == report.read_text()
