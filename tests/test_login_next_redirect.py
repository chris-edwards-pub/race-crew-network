"""Login ?next= must only redirect to same-site relative paths (no open redirect)."""

import pytest

from app.security import is_safe_redirect_target


@pytest.mark.parametrize(
    "target,ok",
    [
        ("/profile", True),
        ("/regattas/1/edit?x=1", True),
        ("https://evil.com", False),
        ("http://evil.com/path", False),
        ("//evil.com", False),
        ("/\\evil.com", False),
        ("\\\\evil.com", False),
        ("/\t/evil.com", False),
        ("/\n/evil.com", False),
        ("javascript:alert(1)", False),
        ("", False),
        (None, False),
    ],
)
def test_is_safe_redirect_target(target, ok):
    assert is_safe_redirect_target(target) is ok


@pytest.mark.parametrize("target", ["https://evil.com", "//evil.com", "/\\evil.com"])
def test_login_ignores_external_next(app, client, admin_user, target):
    resp = client.post(
        "/login",
        query_string={"next": target},
        data={"email": "admin@test.com", "password": "password"},
    )
    assert resp.status_code == 302
    assert "evil.com" not in resp.headers["Location"]
    assert resp.headers["Location"].endswith("/")


def test_login_follows_relative_next(app, client, admin_user):
    resp = client.post(
        "/login",
        query_string={"next": "/profile"},
        data={"email": "admin@test.com", "password": "password"},
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")


def test_login_without_next_goes_home(app, client, admin_user):
    resp = client.post(
        "/login", data={"email": "admin@test.com", "password": "password"}
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")


def test_login_form_carries_next(app, client, admin_user):
    """A browser posts to the form's action, so the form must keep ?next= on it."""
    html = client.get("/login?next=/profile").get_data(as_text=True)
    assert 'action="/login?next=/profile"' in html


def test_login_form_without_next_has_plain_action(app, client):
    html = client.get("/login").get_data(as_text=True)
    assert 'action="/login"' in html


def test_protected_page_round_trip(app, client, admin_user):
    """Logged-out visit to /profile -> login form -> back on /profile, as in a browser."""
    resp = client.get("/profile")
    assert resp.status_code == 302
    login_url = resp.headers["Location"]
    html = client.get(login_url).get_data(as_text=True)
    action = html.split('<form method="POST" action="', 1)[1].split('"', 1)[0]
    resp = client.post(
        action.replace("&amp;", "&"),
        data={"email": "admin@test.com", "password": "password"},
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")
