"""The Lightsail deploy must not paste secrets into shell or JSON text."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from sqlalchemy.engine import make_url

WORKFLOW = (
    Path(__file__).resolve().parent.parent
    / ".github"
    / "workflows"
    / "lightsail-deploy.yml"
)
if not WORKFLOW.exists():  # .github isn't in the Docker image (.dockerignore)
    pytest.skip(
        "workflow not present (running inside the image)", allow_module_level=True
    )
TEXT = WORKFLOW.read_text()

# A secret may only appear as a whole "KEY: ${{ secrets.NAME }}" line (an env: or
# with: entry), never inside run: script text.
_SECRET_LINE = re.compile(r"^\s+[A-Za-z_-]+: \$\{\{ secrets\.[A-Z_]+ \}\}\s*$")

NASTY = "p'a\"s$s\\w`o r@d:/?#%{}"


def _jq_program() -> str:
    match = re.search(r"jq -n '(.*?)' > \"\$CONTAINERS\"", TEXT, re.DOTALL)
    assert match, "deploy step should build the containers JSON with jq -n"
    return match.group(1)


def _build(env: dict) -> dict:
    out = subprocess.run(
        ["jq", "-n", _jq_program()],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(out.stdout)


def test_secrets_only_reach_scripts_through_env():
    offending = [line for line in TEXT.splitlines() if "secrets." in line]
    assert offending, "expected the workflow to use secrets"
    for line in offending:
        assert _SECRET_LINE.match(line), f"secret interpolated into text: {line!r}"


def test_containers_json_is_read_from_a_file():
    assert '--containers "file://$CONTAINERS"' in TEXT


@pytest.mark.skipif(shutil.which("jq") is None, reason="jq not installed")
class TestContainersJson:
    BASE = {
        "PATH": "/usr/bin:/bin:/opt/homebrew/bin:/usr/local/bin",
        "IMAGE": "ghcr.io/example/app:abc123",
        "MYSQL_USER": "racecrew",
        "MYSQL_PASSWORD": "0123abcd",
        "DB_ENDPOINT": "db.example.internal:3306",
        "MYSQL_DATABASE": "racecrew",
        "APP_SECRET_KEY": "k",
        "BUCKET_NAME": "bucket",
        "SES_SNS_TOPIC_ARN": "arn:aws:sns:us-east-1:000000000000:topic",
    }

    def test_nasty_secrets_survive_unchanged(self):
        env = dict(
            self.BASE,
            APP_SECRET_KEY=NASTY,
            ANTHROPIC_API_KEY=NASTY,
            INIT_ADMIN_PASSWORD=NASTY,
        )
        envs = _build(env)["web"]["environment"]
        assert envs["SECRET_KEY"] == NASTY
        assert envs["ANTHROPIC_API_KEY"] == NASTY
        assert envs["INIT_ADMIN_PASSWORD"] == NASTY

    def test_database_url_encodes_credentials(self):
        env = dict(self.BASE, MYSQL_PASSWORD=NASTY)
        url = make_url(_build(env)["web"]["environment"]["DATABASE_URL"])
        assert url.password == NASTY
        assert url.username == "racecrew"
        assert url.host == "db.example.internal"
        assert url.port == 3306
        assert url.database == "racecrew"

    def test_plain_password_url_is_unchanged(self):
        # Production passwords are hex, so the URL is the same as before the change
        url = _build(self.BASE)["web"]["environment"]["DATABASE_URL"]
        assert (
            url == "mysql+pymysql://racecrew:0123abcd@db.example.internal:3306/racecrew"
        )

    def test_all_container_settings_present(self):
        web = _build(self.BASE)["web"]
        assert web["image"] == "ghcr.io/example/app:abc123"
        assert web["ports"] == {"8000": "HTTP"}
        assert set(web["environment"]) == {
            "DATABASE_URL",
            "SECRET_KEY",
            "UPLOAD_FOLDER",
            "BUCKET_NAME",
            "AWS_ACCESS_KEY_ID",
            "AWS_SECRET_ACCESS_KEY",
            "AWS_REGION",
            "INIT_ADMIN_EMAIL",
            "INIT_ADMIN_PASSWORD",
            "ANTHROPIC_API_KEY",
            "SES_ACCESS_KEY_ID",
            "SES_SECRET_ACCESS_KEY",
            "SES_SNS_TOPIC_ARN",
        }
        # Unset secrets become "" (as GitHub passes them), never null
        assert web["environment"]["SES_ACCESS_KEY_ID"] == ""


def test_deploy_response_is_not_printed():
    # The create-deployment response echoes every container env var
    start = TEXT.index("aws lightsail create-container-service-deployment")
    end = TEXT.index("- name: Verify deployment is live")
    assert "> /dev/null" in TEXT[start:end]


def test_url_encoded_password_is_masked():
    assert "::add-mask::$(jq -rn 'env.MYSQL_PASSWORD | @uri')" in TEXT


def test_health_check_tolerates_slow_start():
    # The container runs migrations before gunicorn listens; Lightsail must not
    # give up after only two failed checks
    endpoint = re.search(r"--public-endpoint '(\{.*?\})'", TEXT, re.DOTALL)
    assert endpoint, "deploy step should pass --public-endpoint JSON"
    health = json.loads(endpoint.group(1))["healthCheck"]
    assert health["unhealthyThreshold"] >= 5
    assert health["intervalSeconds"] * health["unhealthyThreshold"] >= 150
    assert health["path"] == "/"
