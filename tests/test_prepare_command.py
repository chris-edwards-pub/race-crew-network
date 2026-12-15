"""`flask prepare` runs migrations and the admin check in one process."""

from pathlib import Path
from unittest.mock import patch

from app.models import User

ENTRYPOINT = Path(__file__).resolve().parent.parent / "entrypoint.sh"


def test_prepare_migrates_then_creates_admin(app, db, monkeypatch):
    monkeypatch.setenv("INIT_ADMIN_EMAIL", "first@example.com")
    monkeypatch.setenv("INIT_ADMIN_PASSWORD", "s3cret-pass")
    calls = []
    with patch("flask_migrate.upgrade", side_effect=lambda: calls.append("upgrade")):
        result = app.test_cli_runner().invoke(args=["prepare"])
    assert result.exit_code == 0, result.output
    assert calls == ["upgrade"]
    assert "Running database migrations..." in result.output
    assert "Admin account created for first@example.com." in result.output
    admin = User.query.filter_by(email="first@example.com").one()
    assert admin.is_admin


def test_prepare_keeps_existing_admin(app, db, admin_user, monkeypatch):
    monkeypatch.delenv("INIT_ADMIN_EMAIL", raising=False)
    with patch("flask_migrate.upgrade"):
        result = app.test_cli_runner().invoke(args=["prepare"])
    assert result.exit_code == 0, result.output
    assert "Admin account already exists." in result.output
    assert User.query.filter_by(is_admin=True).count() == 1


def test_prepare_stops_if_migration_fails(app, db):
    with patch("flask_migrate.upgrade", side_effect=RuntimeError("bad migration")):
        result = app.test_cli_runner().invoke(args=["prepare"])
    assert result.exit_code != 0
    assert "Initializing admin account" not in result.output


def test_init_admin_still_works(app, db, admin_user):
    result = app.test_cli_runner().invoke(args=["init-admin"])
    assert result.exit_code == 0
    assert "Admin account already exists." in result.output


def test_entrypoint_uses_single_prepare_step():
    script = ENTRYPOINT.read_text()
    assert "flask prepare" in script
    assert "flask db upgrade" not in script
    assert "flask init-admin" not in script
    assert script.index("flask prepare") < script.index("exec gunicorn")
