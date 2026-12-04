"""Guard the local Docker setup against DATABASE_URL / MYSQL_PASSWORD drift."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXPECTED_URL = (
    "DATABASE_URL: "
    '"mysql+pymysql://${MYSQL_USER}:${MYSQL_PASSWORD}@db:3306/${MYSQL_DATABASE}"'
)


def _web_service_block() -> str:
    compose = (ROOT / "docker-compose.yml").read_text()
    return compose.split("\n  web:\n", 1)[1].split("\n  db:\n", 1)[0]


def test_compose_builds_database_url_from_mysql_vars():
    assert EXPECTED_URL in _web_service_block()


def test_env_example_does_not_set_database_url():
    lines = (ROOT / ".env.example").read_text().splitlines()
    assert not any(line.startswith("DATABASE_URL=") for line in lines)


def test_env_example_defines_mysql_vars_used_by_compose():
    lines = (ROOT / ".env.example").read_text().splitlines()
    for var in ("MYSQL_USER", "MYSQL_PASSWORD", "MYSQL_DATABASE"):
        assert any(line.startswith(f"{var}=") for line in lines), var
