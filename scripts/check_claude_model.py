"""Check that the Claude model used by the app is still available and not deprecated.

Run weekly by `.github/workflows/claude-model-check.yml`. It:
  1. reads ``CLAUDE_MODEL`` from ``app/admin/ai_service.py`` (without importing the app),
  2. asks the Models API whether that model is still served (``models.retrieve``),
  3. looks the model up on Anthropic's model-deprecations page.

Verdicts:
  ok       – model is served and listed as Active
  problem  – model is gone (404) or listed as Deprecated/Retired → open a GitHub issue
  warning  – couldn't tell (API/network error, page unreachable, model not in the table)

Writes a Markdown report to ``--report-file`` and ``status``/``hash`` to ``$GITHUB_OUTPUT``.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import anthropic
import requests

REPO_ROOT = Path(__file__).resolve().parent.parent
AI_SERVICE_PATH = REPO_ROOT / "app" / "admin" / "ai_service.py"
DEPRECATIONS_URL = (
    "https://platform.claude.com/docs/en/about-claude/model-deprecations.md"
)
DEPRECATIONS_PAGE = (
    "https://platform.claude.com/docs/en/about-claude/model-deprecations"
)
PROBLEM_STATES = {"deprecated", "retired"}

_ROW_RE = re.compile(
    r"^\|\s*`?(claude-[a-z0-9.-]+)`?\s*\|([^|]*)\|([^|]*)\|([^|]*)\|", re.MULTILINE
)


@dataclass
class Deprecation:
    model_id: str
    state: str
    deprecated: str
    retirement: str


@dataclass
class Result:
    model: str
    status: str  # ok | problem | warning
    availability: str  # available | not_found | error
    availability_detail: str
    deprecation: Deprecation | None
    deprecation_error: str | None
    reasons: list[str]

    @property
    def hash(self) -> str:
        dep = self.deprecation
        parts = [self.model, self.availability]
        if dep:
            parts += [dep.state, dep.deprecated, dep.retirement]
        return hashlib.sha256("|".join(parts).encode()).hexdigest()[:12]


def read_configured_model(path: Path = AI_SERVICE_PATH) -> str:
    """Return the string assigned to CLAUDE_MODEL in ai_service.py."""
    tree = ast.parse(path.read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "CLAUDE_MODEL":
                    if isinstance(node.value, ast.Constant) and isinstance(
                        node.value.value, str
                    ):
                        return node.value.value
    raise ValueError(f"CLAUDE_MODEL string constant not found in {path}")


def check_availability(client: anthropic.Anthropic, model: str) -> tuple[str, str]:
    """Return (availability, detail) using the Models API."""
    try:
        info = client.models.retrieve(model)
    except anthropic.NotFoundError:
        return "not_found", "Models API returned 404 — the model is no longer served."
    except anthropic.APIStatusError as e:
        return "error", f"Models API error {e.status_code}: {e.message}"
    except anthropic.APIConnectionError as e:
        return "error", f"Could not reach the Models API: {e}"
    return "available", f"Served as `{info.id}` ({info.display_name})."


def parse_deprecations(markdown: str, model: str) -> Deprecation | None:
    """Find the model's row in the deprecations table (exact ID, else dated `<model>-YYYYMMDD`)."""
    rows = [
        Deprecation(
            m.group(1), m.group(2).strip(), m.group(3).strip(), m.group(4).strip()
        )
        for m in _ROW_RE.finditer(markdown)
    ]
    for row in rows:
        if row.model_id == model:
            return row
    dated = re.compile(rf"^{re.escape(model)}-\d{{8}}$")
    for row in rows:
        if dated.match(row.model_id):
            return row
    return None


def fetch_deprecation(model: str) -> tuple[Deprecation | None, str | None]:
    """Return (row, error). Row is None with an error message if it couldn't be determined."""
    try:
        resp = requests.get(DEPRECATIONS_URL, timeout=20)
        resp.raise_for_status()
    except requests.RequestException as e:
        return None, f"Could not fetch the deprecations page: {e}"
    row = parse_deprecations(resp.text, model)
    if row is None:
        return None, f"`{model}` was not found in the deprecations table."
    return row, None


def evaluate(
    model: str,
    availability: str,
    availability_detail: str,
    deprecation: Deprecation | None,
    deprecation_error: str | None,
) -> Result:
    reasons: list[str] = []
    if availability == "not_found":
        reasons.append(f"`{model}` is no longer available from the Anthropic API.")
    if deprecation and deprecation.state.lower() in PROBLEM_STATES:
        reasons.append(
            f"`{model}` is **{deprecation.state}** (deprecated: {deprecation.deprecated}, "
            f"retirement: {deprecation.retirement})."
        )

    if reasons:
        status = "problem"
    elif (
        availability == "available"
        and deprecation
        and deprecation.state.lower() == "active"
    ):
        status = "ok"
    else:
        status = "warning"
    return Result(
        model,
        status,
        availability,
        availability_detail,
        deprecation,
        deprecation_error,
        reasons,
    )


def render_report(result: Result) -> str:
    dep = result.deprecation
    lines = [
        f"## Claude model check: `{result.model}` — {result.status.upper()}",
        "",
        f"- **API availability:** {result.availability} — {result.availability_detail}",
    ]
    if dep:
        lines.append(
            f"- **Deprecation status:** {dep.state} (deprecated: {dep.deprecated}; "
            f"retirement: {dep.retirement}) — row `{dep.model_id}`"
        )
    else:
        lines.append(f"- **Deprecation status:** unknown — {result.deprecation_error}")
    lines.append(f"- Source: [{DEPRECATIONS_PAGE}]({DEPRECATIONS_PAGE})")

    if result.reasons:
        lines += ["", "### Why this needs action", ""] + [
            f"- {r}" for r in result.reasons
        ]
        lines += [
            "",
            "### Next steps",
            "",
            "1. Pick a replacement model (see the deprecations page and the models overview).",
            "2. Update `CLAUDE_MODEL`, `CLAUDE_OUTPUT_CONFIG` and the per-token pricing constants "
            "in `app/admin/ai_service.py`; check the new model's migration notes for breaking API changes.",
            "3. Run `pytest`, then ship on a `fix/` branch with `/release`.",
            "4. This issue closes automatically on the next run once the model is Active and available.",
        ]
    return "\n".join(lines) + "\n"


def write_outputs(result: Result, report: str, report_file: str | None) -> None:
    if report_file:
        Path(report_file).write_text(report)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as f:
            f.write(report)
    gh_output = os.environ.get("GITHUB_OUTPUT")
    if gh_output:
        with open(gh_output, "a") as f:
            f.write(
                f"status={result.status}\nhash={result.hash}\nmodel={result.model}\n"
            )


def run(model: str, client: anthropic.Anthropic) -> Result:
    availability, detail = check_availability(client, model)
    deprecation, dep_error = fetch_deprecation(model)
    return evaluate(model, availability, detail, deprecation, dep_error)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--model", help="Model ID to check (default: CLAUDE_MODEL from ai_service.py)"
    )
    parser.add_argument("--report-file", help="Write the Markdown report here")
    args = parser.parse_args(argv)

    model = args.model or read_configured_model()
    result = run(model, anthropic.Anthropic(timeout=30.0))
    report = render_report(result)
    write_outputs(result, report, args.report_file)

    print(report)
    if result.status == "warning":
        print(f"::warning::Claude model check for {model} was inconclusive")
    elif result.status == "problem":
        print(
            f"::error::Claude model {model} needs replacing: {' '.join(result.reasons)}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
