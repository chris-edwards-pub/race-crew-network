"""Notify Crew via Email must use ticked events from any table on the schedule.

Regression: the schedule has an Upcoming and a Past table, each with its own Notify
button. The JS only looked at ticks in the button's own table, so ticking an upcoming
regatta and pressing the Notify button at the bottom of the page (under Past) showed
"No events selected." The click itself is covered by /browser-test; these tests pin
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


def test_every_notify_button_opens_the_same_modal(logged_in_skipper, skipper_schedule):
    html = logged_in_skipper.get("/").get_data(as_text=True)
    buttons = re.findall(r'onclick="(openNotifyModal\([^)]*\))"', html)
    # One button under Upcoming and one under Past, neither scoped to its table
    assert len(buttons) == 2
    assert set(buttons) == {"openNotifyModal()"}


def test_notify_collects_ticks_from_all_tables(logged_in_skipper, skipper_schedule):
    upcoming, past, _ = skipper_schedule
    html = logged_in_skipper.get("/").get_data(as_text=True)
    fn = _notify_function(html)
    assert 'input[name="selected"]:checked' in fn
    assert "[form=" not in fn, "must not limit the selection to one table's form"
    # Both tables' rows carry a ticked-event checkbox the function will see
    boxes = re.findall(r'<input type="checkbox" name="selected" value="(\d+)"', html)
    assert {str(upcoming.id), str(past.id)} <= set(boxes)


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
