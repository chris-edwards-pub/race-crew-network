"""SECRET_KEY must be real outside tests/debug, and session cookies are locked down."""

import importlib

import pytest
from flask import Flask

import app.config as config_module
from app import _check_secret_key
from tests.conftest import TEST_CONFIG


def _bare_app(**config) -> Flask:
    flask_app = Flask(__name__)
    flask_app.config.update(config)
    return flask_app


class TestSecretKeyCheck:
    @pytest.mark.parametrize(
        "key", ["", None, "dev-secret-change-me", "change-me-to-a-random-string"]
    )
    def test_placeholder_refused_in_production(self, key):
        flask_app = _bare_app(SECRET_KEY=key, TESTING=False, DEBUG=False)
        with pytest.raises(RuntimeError, match="SECRET_KEY"):
            _check_secret_key(flask_app)

    def test_real_key_kept(self):
        flask_app = _bare_app(SECRET_KEY="a" * 64, TESTING=False)
        _check_secret_key(flask_app)
        assert flask_app.config["SECRET_KEY"] == "a" * 64

    @pytest.mark.parametrize("mode", [{"TESTING": True}, {"DEBUG": True}])
    def test_placeholder_replaced_with_random_key_in_tests_and_debug(self, mode):
        flask_app = _bare_app(SECRET_KEY="dev-secret-change-me", **mode)
        _check_secret_key(flask_app)
        key = flask_app.config["SECRET_KEY"]
        assert key not in config_module.PLACEHOLDER_SECRET_KEYS
        assert len(key) == 64

    def test_create_app_refuses_to_start_without_key(self, monkeypatch):
        from app import create_app

        monkeypatch.setattr(config_module.Config, "SECRET_KEY", "")
        cfg = {k: v for k, v in TEST_CONFIG.items() if k != "TESTING"}
        monkeypatch.delenv("FLASK_DEBUG", raising=False)
        with pytest.raises(RuntimeError, match="SECRET_KEY"):
            create_app(test_config=cfg)


class TestCookieConfig:
    @pytest.fixture
    def fresh_config(self, monkeypatch):
        """Reload app.config so env vars are read again; restore it afterwards."""

        def load(**env):
            for name, value in env.items():
                if value is None:
                    monkeypatch.delenv(name, raising=False)
                else:
                    monkeypatch.setenv(name, value)
            return importlib.reload(config_module).Config

        yield load
        monkeypatch.undo()
        importlib.reload(config_module)

    def test_defaults_are_secure(self, fresh_config):
        cfg = fresh_config(SESSION_COOKIE_SECURE=None, SECRET_KEY=None)
        assert cfg.SESSION_COOKIE_SECURE is True
        assert cfg.SESSION_COOKIE_HTTPONLY is True
        assert cfg.SESSION_COOKIE_SAMESITE == "Lax"
        assert cfg.REMEMBER_COOKIE_SECURE is True
        assert cfg.REMEMBER_COOKIE_HTTPONLY is True
        assert cfg.SECRET_KEY == ""  # no hard-coded fallback any more

    @pytest.mark.parametrize("value", ["false", "0", "no", "off", "FALSE"])
    def test_local_http_can_turn_secure_off(self, fresh_config, value):
        cfg = fresh_config(SESSION_COOKIE_SECURE=value)
        assert cfg.SESSION_COOKIE_SECURE is False
        assert cfg.REMEMBER_COOKIE_SECURE is False

    @pytest.mark.parametrize("value", ["true", "1", "yes", ""])
    def test_secure_on_values(self, fresh_config, value):
        assert fresh_config(SESSION_COOKIE_SECURE=value).SESSION_COOKIE_SECURE is True


class TestSessionCookieHeader:
    def test_login_sets_hardened_session_cookie(self, app, client, admin_user):
        app.config["SESSION_COOKIE_SECURE"] = True
        resp = client.post(
            "/login",
            data={"email": "admin@test.com", "password": "password"},
        )
        cookies = [
            h for h in resp.headers.getlist("Set-Cookie") if h.startswith("session=")
        ]
        assert cookies, "login should set a session cookie"
        cookie = cookies[0]
        assert "Secure" in cookie
        assert "HttpOnly" in cookie
        assert "SameSite=Lax" in cookie
