"""Notify Crew via Email: one button, under Upcoming, using the events ticked there.

Regression: the schedule used to have a Notify button under both Upcoming and Past, and
the bottom (Past) one only looked at its own table, so ticking an upcoming regatta and
pressing it showed "No events selected." Notify now appears only under Upcoming and
reads that table's ticks. The click itself is covered by /browser-test; these tests pin
the page wiring and the route.
"""

import re
from datetime import date, timedelta
from unittest.mock import patch

import pytest

from app.models import Regatta, User


@pytest.fixture()
def skipper_schedule(db, skipper_user):
    """An upcoming and a past regatta owned by the skipper, plus one crew member."""
    crew = User(email="crew-n@test.com", display_name="Crew N", initials="CN")
    crew.set_password("password")
    db.session.add(crew)
    db.session.flush()
    skipper_user.crew_members.append(crew)
    upcoming = Regatta(
        name="Upcoming Cup",
        boat_class="J/24",
        location="YC",
        start_date=date.today() + timedelta(days=14),
        created_by=skipper_user.id,
    )
    past = Regatta(
        name="Past Series",
        boat_class="J/24",
        location="YC",
        start_date=date.today() - timedelta(days=14),
        created_by=skipper_user.id,
    )
    db.session.add_all([upcoming, past])
    db.session.commit()
    return upcoming, past, crew


def _notify_function(html: str) -> str:
    match = re.search(r"function openNotifyModal\((.*?)\n\}", html, re.DOTALL)
    assert match, "page should define openNotifyModal"
    return match.group(0)


def test_notify_button_only_under_upcoming(logged_in_skipper, skipper_schedule):
    html = logged_in_skipper.get("/").get_data(as_text=True)
    buttons = re.findall(r'onclick="(openNotifyModal\([^)]*\))"', html)
    assert buttons == ["openNotifyModal()"]
    # It sits with the Upcoming table, before any Past section
    assert html.index('openNotifyModal()"') < html.index('id="past-')


def test_no_notify_button_when_viewing_an_older_year(
    db, logged_in_skipper, skipper_user, skipper_schedule
):
    old = Regatta(
        name="Old Cup",
        location="YC",
        start_date=date(date.today().year - 2, 6, 1),
        created_by=skipper_user.id,
    )
    db.session.add(old)
    db.session.commit()
    html = logged_in_skipper.get(f"/?past_year={old.start_date.year}").get_data(
        as_text=True
    )
    assert "Old Cup" in html
    assert 'onclick="openNotifyModal()"' not in html


def test_notify_uses_upcoming_ticks(logged_in_skipper, skipper_schedule):
    upcoming, _, _ = skipper_schedule
    html = logged_in_skipper.get("/").get_data(as_text=True)
    fn = _notify_function(html)
    assert 'input[name="selected"][form="upcoming-form"]:checked' in fn
    assert (
        f'<input type="checkbox" name="selected" value="{upcoming.id}" '
        'form="upcoming-form">' in html
    )


@patch("app.regattas.routes.notify_crew", return_value=1)
def test_route_accepts_upcoming_and_past_events_together(
    mock_notify, logged_in_skipper, skipper_schedule
):
    upcoming, past, crew = skipper_schedule
    resp = logged_in_skipper.post(
        "/regattas/notify-crew",
        data={
            "selected[]": [str(upcoming.id), str(past.id)],
            "crew[]": [str(crew.id)],
        },
        follow_redirects=True,
    )
    # (the page's own JS contains the "No events selected." alert text, so check
    # for the success flash instead)
    assert b"Notified 1 crew member(s) about 2 event(s)." in resp.data
    sent_regattas = mock_notify.call_args.args[0]
    assert {r.id for r in sent_regattas} == {upcoming.id, past.id}
