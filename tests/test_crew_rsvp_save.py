"""Crew RSVP modal: pick a status then Save, saved in the background without a reload.

Covers the JSON response the page uses to swap in fresh badges, the Save/Cancel modal
layout, and sending RSVP emails after the response (run_after_response).
"""

import logging
import threading
from datetime import date, timedelta
from unittest.mock import patch

from flask import url_for

from app.background import run_after_response
from app.config import Config
from app.models import RSVP, Regatta, User

JSON = {"Accept": "application/json"}


def _make_regatta(db, skipper, days=7):
    r = Regatta(
        name="Save Test Regatta",
        location="Harbor",
        start_date=date.today() + timedelta(days=days),
        created_by=skipper.id,
    )
    db.session.add(r)
    db.session.commit()
    return r


def _post(client, regatta, crew_id, status, headers=None):
    return client.post(
        f"/regattas/{regatta.id}/crew-rsvp",
        data={"crew_user_id": crew_id, "status": status},
        headers=headers or {},
    )


# ── JSON responses used by the page ──────────────────────────────────


class TestCrewRsvpJson:

    @patch("app.regattas.routes.notify_crew_rsvp_changed")
    def test_save_returns_fresh_badges(
        self, _notify, db, logged_in_skipper, skipper_user, crew_user
    ):
        regatta = _make_regatta(db, skipper_user)
        resp = _post(logged_in_skipper, regatta, crew_user.id, "yes", JSON)

        assert resp.status_code == 200
        data = resp.get_json()
        assert data["ok"] is True
        assert data["regatta_id"] == regatta.id
        html = data["badges_html"]
        assert 'class="crew-badge editable yes"' in html
        assert f'data-crew-id="{crew_user.id}"' in html
        assert 'data-current-status="yes"' in html
        assert "openCrewRsvpModal(this)" in html
        rsvp = RSVP.query.filter_by(regatta_id=regatta.id, user_id=crew_user.id).one()
        assert rsvp.status == "yes"

    @patch("app.regattas.routes.notify_crew_rsvp_changed")
    def test_change_updates_badge_status(
        self, _notify, db, logged_in_skipper, skipper_user, crew_user
    ):
        regatta = _make_regatta(db, skipper_user)
        db.session.add(RSVP(regatta_id=regatta.id, user_id=crew_user.id, status="no"))
        db.session.commit()

        html = _post(
            logged_in_skipper, regatta, crew_user.id, "maybe", JSON
        ).get_json()["badges_html"]
        assert 'data-current-status="maybe"' in html
        assert 'data-current-status="no"' not in html

    @patch("app.regattas.routes.notify_crew_rsvp_changed")
    def test_clear_removes_badge(
        self, _notify, db, logged_in_skipper, skipper_user, crew_user
    ):
        regatta = _make_regatta(db, skipper_user)
        db.session.add(RSVP(regatta_id=regatta.id, user_id=crew_user.id, status="yes"))
        db.session.commit()

        data = _post(logged_in_skipper, regatta, crew_user.id, "", JSON).get_json()
        assert data["ok"] is True
        assert f'data-crew-id="{crew_user.id}"' not in data["badges_html"]
        assert RSVP.query.filter_by(regatta_id=regatta.id).count() == 0

    def test_access_denied_is_json_403(self, db, logged_in_skipper, skipper_user):
        other = User(email="other@test.com", display_name="Other", initials="OT")
        other.set_password("password")
        db.session.add(other)
        db.session.commit()
        regatta = _make_regatta(db, skipper_user)

        resp = _post(logged_in_skipper, regatta, other.id, "yes", JSON)
        assert resp.status_code == 403
        assert resp.get_json() == {"ok": False, "error": "Access denied."}
        assert RSVP.query.filter_by(regatta_id=regatta.id).count() == 0

    def test_invalid_status_is_json_400(
        self, db, logged_in_skipper, skipper_user, crew_user
    ):
        regatta = _make_regatta(db, skipper_user)
        resp = _post(logged_in_skipper, regatta, crew_user.id, "sometimes", JSON)
        assert resp.status_code == 400
        assert resp.get_json()["ok"] is False

    @patch("app.regattas.routes.notify_crew_rsvp_changed")
    def test_plain_form_post_still_redirects(
        self, _notify, db, logged_in_skipper, skipper_user, crew_user
    ):
        """Without JavaScript (or as the fallback) the old full-page flow still works."""
        regatta = _make_regatta(db, skipper_user)
        resp = _post(logged_in_skipper, regatta, crew_user.id, "yes")
        assert resp.status_code == 302
        assert resp.location.endswith("/")


# ── Page markup ──────────────────────────────────────────────────────


class TestSchedulePageMarkup:

    def test_badges_wrapped_for_swapping_in_both_views(
        self, db, logged_in_skipper, skipper_user, crew_user
    ):
        regatta = _make_regatta(db, skipper_user)
        db.session.add(RSVP(regatta_id=regatta.id, user_id=crew_user.id, status="yes"))
        db.session.commit()

        html = logged_in_skipper.get("/").get_data(as_text=True)
        wrapper = f'<span class="rsvp-badges" data-regatta-id="{regatta.id}">'
        # Desktop table and mobile cards
        assert html.count(wrapper) == 2
        for part in html.split(wrapper)[1:]:
            badges = part.split("</span>")[0]
            assert f'data-crew-id="{crew_user.id}"' in badges
            assert 'data-current-status="yes"' in badges

    def test_modal_has_two_per_row_and_save_cancel(
        self, db, logged_in_skipper, skipper_user
    ):
        _make_regatta(db, skipper_user)
        html = logged_in_skipper.get("/").get_data(as_text=True)
        modal = html.split('id="crewRsvpModal"')[1].split("crewRsvpToast")[0]

        buttons = modal.split('id="crewRsvpButtons"')[1].split("crewRsvpError")[0]
        for status in ("yes", "maybe", "no", ""):
            assert f'data-status="{status}"' in buttons
        assert buttons.count('<div class="col-6"><button') == 4
        # "Remove" (not "Clear") takes the crew member off the event
        assert "pickCrewRsvp('')\">Remove</button>" in buttons
        assert ">Clear<" not in buttons
        # Picking only selects; it never submits
        assert "pickCrewRsvp(" in buttons
        assert "submitCrewRsvp" not in buttons

        assert 'data-bs-dismiss="modal">Cancel</button>' in modal
        save = modal.split('id="crewRsvpSave"')[1].split(">")[0]
        assert 'onclick="submitCrewRsvp()"' in save
        assert "disabled" in save
        assert 'id="crewRsvpSpinner"' in modal

    def test_save_posts_in_background_with_fallback(
        self, db, logged_in_skipper, skipper_user
    ):
        _make_regatta(db, skipper_user)
        html = logged_in_skipper.get("/").get_data(as_text=True)
        submit = html.split("function submitCrewRsvp()")[1].split("function ")[0]
        assert "fetch(form.action" in submit
        assert "'Accept': 'application/json'" in submit
        assert "setCrewRsvpSaving(true)" in submit
        assert "replaceRsvpBadges(" in submit
        assert "showCrewRsvpToast(" in submit
        # Anything that isn't our JSON (e.g. login page) falls back to a normal post
        assert "saveScrollAndSubmit(form)" in submit

    def test_save_waits_for_a_change(self, db, logged_in_skipper, skipper_user):
        _make_regatta(db, skipper_user)
        html = logged_in_skipper.get("/").get_data(as_text=True)
        update = html.split("function updateCrewRsvpSave()")[1].split("function ")[0]
        assert "crewRsvp.selected !== crewRsvp.original" in update
        assert "crewRsvp.saving" in update


# ── Emails after the response ────────────────────────────────────────


class TestEmailsAfterResponse:

    def test_crew_rsvp_email_deferred(
        self, db, logged_in_skipper, skipper_user, crew_user
    ):
        regatta = _make_regatta(db, skipper_user)
        deferred = []
        with (
            patch(
                "app.regattas.routes.run_after_response",
                side_effect=lambda func, desc: deferred.append(func),
            ),
            patch("app.regattas.routes.notify_crew_rsvp_changed") as notify,
        ):
            resp = _post(logged_in_skipper, regatta, crew_user.id, "yes", JSON)
            assert resp.status_code == 200
            notify.assert_not_called()  # the response didn't wait for the email

            assert len(deferred) == 1
            deferred[0]()
            crew, reg, status, skipper = notify.call_args[0]
            assert (crew.id, reg.id, status, skipper.id) == (
                crew_user.id,
                regatta.id,
                "yes",
                skipper_user.id,
            )

    def test_self_rsvp_email_deferred(self, db, client, skipper_user, crew_user):
        regatta = _make_regatta(db, skipper_user)
        client.post("/login", data={"email": "crew@test.com", "password": "password"})
        deferred = []
        with (
            patch(
                "app.regattas.routes.run_after_response",
                side_effect=lambda func, desc: deferred.append(func),
            ),
            patch("app.regattas.routes.notify_rsvp_to_skipper") as notify,
        ):
            resp = client.post(f"/regattas/{regatta.id}/rsvp", data={"status": "yes"})
            assert resp.status_code == 302
            notify.assert_not_called()

            deferred[0]()
            rsvp = notify.call_args[0][0]
            assert (rsvp.user_id, rsvp.regatta_id, rsvp.status) == (
                crew_user.id,
                regatta.id,
                "yes",
            )

    def test_background_tasks_on_by_default(self):
        assert Config.BACKGROUND_TASKS is True


class TestRunAfterResponse:

    def test_runs_inline_when_disabled(self, app):
        app.config["BACKGROUND_TASKS"] = False
        ran = []
        with app.test_request_context("/"):
            assert run_after_response(lambda: ran.append(1), "inline") is None
        assert ran == [1]

    def test_runs_in_thread_with_request_context(self, app):
        app.config["BACKGROUND_TASKS"] = True
        seen = {}

        def task():
            seen["thread"] = threading.current_thread()
            # Needs the copied request context to build external links in emails
            seen["url"] = url_for("regattas.index", _external=True)

        with app.test_request_context("/"):
            thread = run_after_response(task, "thread")
        assert thread is not None
        thread.join(timeout=5)
        assert seen["thread"] is thread
        assert seen["url"].startswith("http")

    def test_failure_is_logged_not_raised(self, app, caplog):
        app.config["BACKGROUND_TASKS"] = False

        def boom():
            raise RuntimeError("SES down")

        with app.test_request_context("/"), caplog.at_level(logging.ERROR):
            run_after_response(boom, "crew RSVP email for regatta 7")
        assert "Background task failed: crew RSVP email for regatta 7" in caplog.text
