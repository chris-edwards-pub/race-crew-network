"""Past events grouped by year: this year shown, older years behind a down arrow.

Opening an older year shows only that year; Upcoming and this year's past collapse.
"""

from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.models import RSVP, Regatta
from app.regattas.past_years import group_past_by_year

TODAY = date.today()
LAST_YEAR = TODAY.year - 1
TWO_YEARS_AGO = TODAY.year - 2


def _event(db, owner, name, start):
    r = Regatta(name=name, location="Harbor", start_date=start, created_by=owner.id)
    db.session.add(r)
    db.session.commit()
    return r


@pytest.fixture()
def history(db, admin_user):
    """One upcoming event, one earlier this year (unless it's Jan 1), and two older years."""
    events = {
        "upcoming": _event(db, admin_user, "Upcoming Cup", TODAY + timedelta(days=10)),
        "last_year": _event(db, admin_user, "Last Year Bowl", date(LAST_YEAR, 6, 15)),
        "two_years": _event(
            db, admin_user, "Old Timers Cup", date(TWO_YEARS_AGO, 8, 3)
        ),
    }
    if TODAY != date(TODAY.year, 1, 1):
        events["this_year"] = _event(
            db, admin_user, "This Year Series", TODAY - timedelta(days=1)
        )
    return events


def _needs_this_year():
    if TODAY == date(TODAY.year, 1, 1):
        pytest.skip("no past events can fall in the current year on Jan 1")


# ── group_past_by_year ───────────────────────────────────────────────


def _r(y, m, d):
    return SimpleNamespace(start_date=date(y, m, d))


class TestGroupPastByYear:
    today = date(2026, 12, 22)
    past = [
        _r(2026, 11, 1),
        _r(2026, 2, 1),
        _r(2025, 9, 1),
        _r(2025, 3, 1),
        _r(2023, 5, 1),
    ]

    def test_splits_current_and_lists_older_years_newest_first(self):
        g = group_past_by_year(self.past, None, self.today)
        assert g.current_year == 2026
        assert g.current == self.past[:2]
        assert g.older_years == [2025, 2023]
        assert g.selected_year is None and g.selected == []

    def test_selected_year_keeps_order(self):
        g = group_past_by_year(self.past, 2025, self.today)
        assert g.selected_year == 2025
        assert g.selected == self.past[2:4]

    @pytest.mark.parametrize("year", [2024, 2026, 1999, None])
    def test_year_without_older_events_is_ignored(self, year):
        g = group_past_by_year(self.past, year, self.today)
        assert g.selected_year is None and g.selected == []

    def test_empty_current_year(self):
        g = group_past_by_year(self.past[2:], 2023, date(2026, 1, 1))
        assert g.current == []
        assert g.older_years == [2025, 2023]
        assert [s[0] for s in g.pdf_sections()] == ["Past 2023"]

    def test_pdf_sections_match_screen(self):
        g = group_past_by_year(self.past, None, self.today)
        assert [(h, len(ev)) for h, ev in g.pdf_sections()] == [("Past 2026", 2)]
        # Viewing an older year shows only that year
        g = group_past_by_year(self.past, 2025, self.today)
        assert [(h, len(ev)) for h, ev in g.pdf_sections()] == [("Past 2025", 2)]

    def test_hide_current_collapses_this_year_and_drops_it_from_pdf(self):
        g = group_past_by_year(self.past, None, self.today, hide_current=True)
        assert g.current_open is False
        assert g.current == self.past[:2], "still known, so its heading can show"
        assert g.pdf_sections() == []
        assert g.view_args == {"hide_past": 1}

    def test_view_args(self):
        assert group_past_by_year(self.past, None, self.today).view_args == {}
        g = group_past_by_year(self.past, None, self.today, hide_upcoming=True)
        assert (g.upcoming_open, g.current_open) == (False, True)
        assert g.view_args == {"hide_upcoming": 1}
        g = group_past_by_year(
            self.past, None, self.today, hide_current=True, hide_upcoming=True
        )
        assert g.view_args == {"hide_upcoming": 1, "hide_past": 1}
        # An open older year closes both
        g = group_past_by_year(self.past, 2025, self.today)
        assert (g.upcoming_open, g.current_open) == (False, False)
        g = group_past_by_year(self.past, 2025, self.today, hide_current=True)
        assert g.current_open is False
        assert g.view_args == {"past_year": 2025}


# ── Schedule page ────────────────────────────────────────────────────


# Closed sections show an up chevron (^); the open section shows a down chevron (V)
CLOSED, OPEN = "section-arrow-closed", "section-arrow-open"


def _heading(html: str, anchor: str) -> str:
    """The <h5> section heading with the given id."""
    return html.split(f'id="{anchor}"')[1].split("</h5>")[0]


class TestSchedulePage:

    def test_older_years_closed(self, logged_in_client, history):
        html = logged_in_client.get("/").get_data(as_text=True)
        assert "Upcoming Cup" in html
        for year in (LAST_YEAR, TWO_YEARS_AGO):
            heading = _heading(html, f"past-{year}")
            assert f'href="/?past_year={year}#past-{year}"' in heading
            assert f">Past {year}" in heading and CLOSED in heading
            assert 'aria-expanded="false"' in heading
        assert "Last Year Bowl" not in html
        assert "Old Timers Cup" not in html
        assert 'name="past_year"' not in html and 'name="hide_past"' not in html

    def test_this_years_past_events_shown(self, logged_in_client, history):
        _needs_this_year()
        html = logged_in_client.get("/").get_data(as_text=True)
        heading = _heading(html, f"past-{TODAY.year}")
        assert OPEN in heading and 'aria-expanded="true"' in heading
        assert f'href="/?hide_past=1#past-{TODAY.year}"' in heading, "V collapses it"
        assert "This Year Series" in html

    def test_upcoming_open_by_default_with_arrow(self, logged_in_client, history):
        html = logged_in_client.get("/").get_data(as_text=True)
        heading = _heading(html, "upcoming")
        assert OPEN in heading and 'aria-expanded="true"' in heading
        assert 'href="/?hide_upcoming=1#upcoming"' in heading, "V collapses it"
        assert "Upcoming Cup" in html

    def test_collapsing_upcoming_keeps_this_year(self, logged_in_client, history):
        _needs_this_year()
        html = logged_in_client.get("/?hide_upcoming=1").get_data(as_text=True)
        assert "Upcoming Cup" not in html
        assert 'onclick="openNotifyModal()"' not in html, "Notify lives under Upcoming"
        assert "This Year Series" in html
        upcoming = _heading(html, "upcoming")
        assert CLOSED in upcoming and 'href="/#upcoming"' in upcoming
        current = _heading(html, f"past-{TODAY.year}")
        assert OPEN in current
        assert f'href="/?hide_upcoming=1&amp;hide_past=1#past-{TODAY.year}"' in current
        assert '<input type="hidden" name="hide_upcoming" value="1">' in html
        assert "hide_upcoming=1" in html.split("Print PDF")[0]

    def test_both_collapsed(self, logged_in_client, history):
        _needs_this_year()
        html = logged_in_client.get("/?hide_upcoming=1&hide_past=1").get_data(
            as_text=True
        )
        assert "Upcoming Cup" not in html and "This Year Series" not in html
        assert CLOSED in _heading(html, "upcoming")
        assert CLOSED in _heading(html, f"past-{TODAY.year}")

    def test_collapsing_this_year_keeps_upcoming(self, logged_in_client, history):
        _needs_this_year()
        html = logged_in_client.get("/?hide_past=1").get_data(as_text=True)
        assert "This Year Series" not in html
        assert "Upcoming Cup" in html
        heading = _heading(html, f"past-{TODAY.year}")
        assert CLOSED in heading and f'href="/#past-{TODAY.year}"' in heading
        assert OPEN in _heading(html, "upcoming")
        assert '<input type="hidden" name="hide_past" value="1">' in html
        assert "hide_past=1" in html.split("Print PDF")[0]
        # Older years still open one at a time
        assert f'href="/?past_year={LAST_YEAR}#past-{LAST_YEAR}"' in html

    def test_down_arrow_shows_only_that_year(self, logged_in_client, history):
        html = logged_in_client.get(f"/?past_year={LAST_YEAR}").get_data(as_text=True)
        assert "Last Year Bowl" in html
        assert "Old Timers Cup" not in html
        heading = _heading(html, f"past-{LAST_YEAR}")
        assert OPEN in heading and 'aria-expanded="true"' in heading
        assert f'href="/#past-{LAST_YEAR}"' in heading, "up arrow closes it"
        assert CLOSED in _heading(html, f"past-{TWO_YEARS_AGO}")
        # Its own table, so bulk delete / checkboxes don't clash with other tables
        assert f'id="past-{LAST_YEAR}-form"' in html

    def test_viewing_a_year_collapses_upcoming_and_this_year(
        self, logged_in_client, history
    ):
        _needs_this_year()
        html = logged_in_client.get(f"/?past_year={LAST_YEAR}").get_data(as_text=True)
        assert "Upcoming Cup" not in html
        assert "This Year Series" not in html
        # Each closed heading reopens just its own section (and closes the older year)
        upcoming = _heading(html, "upcoming")
        assert CLOSED in upcoming and 'href="/?hide_past=1#upcoming"' in upcoming
        current = _heading(html, f"past-{TODAY.year}")
        assert CLOSED in current
        assert f'href="/?hide_upcoming=1#past-{TODAY.year}"' in current

    def test_links_keep_filters_and_form_keeps_year(
        self, db, logged_in_client, admin_user, history
    ):
        db.session.add(
            RSVP(
                regatta_id=history["last_year"].id, user_id=admin_user.id, status="yes"
            )
        )
        db.session.commit()
        html = logged_in_client.get(
            f"/?skipper={admin_user.id}&rsvp=yes&past_year={LAST_YEAR}"
        ).get_data(as_text=True)
        assert (
            f'href="/?skipper={admin_user.id}&amp;rsvp=yes#past-{LAST_YEAR}"'
            in _heading(html, f"past-{LAST_YEAR}")
        ), "the up arrow keeps the filters"
        assert f'<input type="hidden" name="past_year" value="{LAST_YEAR}">' in html
        assert f"past_year={LAST_YEAR}" in html.split("Print PDF")[0]

    def test_year_hidden_when_filter_leaves_it_empty(
        self, db, logged_in_client, admin_user, history
    ):
        db.session.add(
            RSVP(
                regatta_id=history["last_year"].id, user_id=admin_user.id, status="yes"
            )
        )
        db.session.commit()
        html = logged_in_client.get("/?rsvp=yes").get_data(as_text=True)
        assert f'id="past-{LAST_YEAR}"' in html
        assert f'id="past-{TWO_YEARS_AGO}"' not in html

    def test_unknown_year_expands_nothing(self, logged_in_client, history):
        html = logged_in_client.get("/?past_year=1999").get_data(as_text=True)
        assert "Last Year Bowl" not in html
        assert "Upcoming Cup" in html
        for year in (LAST_YEAR, TWO_YEARS_AGO):
            assert CLOSED in _heading(html, f"past-{year}")
        assert 'name="past_year"' not in html


# ── Public schedule ──────────────────────────────────────────────────


class TestPublicSchedule:

    @pytest.fixture(autouse=True)
    def _publish(self, db, admin_user):
        admin_user.schedule_published = True
        admin_user.schedule_slug = "admin-sched"
        db.session.commit()

    def test_collapsed_then_view(self, client, history):
        html = client.get("/schedule/admin-sched").get_data(as_text=True)
        assert "Last Year Bowl" not in html
        assert (
            f'href="/schedule/admin-sched?past_year={LAST_YEAR}#past-{LAST_YEAR}"'
            in html
        )

        html = client.get(f"/schedule/admin-sched?past_year={LAST_YEAR}").get_data(
            as_text=True
        )
        assert "Last Year Bowl" in html
        assert "Old Timers Cup" not in html
        assert "Upcoming Cup" not in html
        heading = _heading(html, f"past-{LAST_YEAR}")
        assert OPEN in heading
        assert f'href="/schedule/admin-sched#past-{LAST_YEAR}"' in heading
        assert CLOSED in _heading(html, "upcoming")
        assert f"/schedule/admin-sched/schedule.pdf?past_year={LAST_YEAR}" in html


# ── PDFs match the screen ────────────────────────────────────────────


def _pdf_html(client, url) -> str:
    with patch("app.regattas.routes.HTML") as mock_html:
        mock_html.return_value.write_pdf.return_value = b"%PDF-fake"
        assert client.get(url).status_code == 200
        return mock_html.call_args.kwargs["string"]


class TestPdf:

    def test_pdf_without_year_has_no_older_events(self, logged_in_client, history):
        html = _pdf_html(logged_in_client, "/schedule.pdf")
        assert "Last Year Bowl" not in html
        assert "Old Timers Cup" not in html
        assert "Upcoming Cup" in html

    def test_pdf_with_year_shows_only_that_year(self, logged_in_client, history):
        html = _pdf_html(logged_in_client, f"/schedule.pdf?past_year={LAST_YEAR}")
        assert f"<h2>Past {LAST_YEAR}</h2>" in html
        assert "Last Year Bowl" in html
        assert "Old Timers Cup" not in html
        assert "Upcoming Cup" not in html and "<h2>Upcoming</h2>" not in html
        assert "This Year Series" not in html

    def test_pdf_leaves_out_collapsed_upcoming(self, logged_in_client, history):
        html = _pdf_html(logged_in_client, "/schedule.pdf?hide_upcoming=1")
        assert "Upcoming Cup" not in html and "<h2>Upcoming</h2>" not in html

    def test_pdf_leaves_out_collapsed_this_year(self, logged_in_client, history):
        _needs_this_year()
        html = _pdf_html(logged_in_client, "/schedule.pdf?hide_past=1")
        assert "This Year Series" not in html
        assert f"<h2>Past {TODAY.year}</h2>" not in html
        assert "Upcoming Cup" in html

    def test_public_page_collapses_this_year(self, client, db, admin_user, history):
        _needs_this_year()
        admin_user.schedule_published = True
        admin_user.schedule_slug = "admin-sched"
        db.session.commit()
        html = client.get("/schedule/admin-sched").get_data(as_text=True)
        assert 'href="/schedule/admin-sched?hide_past=1#past-' in html
        html = client.get("/schedule/admin-sched?hide_past=1").get_data(as_text=True)
        assert "This Year Series" not in html
        assert "/schedule/admin-sched/schedule.pdf?hide_past=1" in html
        pdf = _pdf_html(client, "/schedule/admin-sched/schedule.pdf?hide_past=1")
        assert "This Year Series" not in pdf

    def test_pdf_includes_this_years_past(self, logged_in_client, history):
        _needs_this_year()
        html = _pdf_html(logged_in_client, "/schedule.pdf")
        assert f"<h2>Past {TODAY.year}</h2>" in html
        assert "This Year Series" in html

    def test_public_pdf_includes_viewed_year(self, client, db, admin_user, history):
        admin_user.schedule_published = True
        admin_user.schedule_slug = "admin-sched"
        db.session.commit()
        html = _pdf_html(
            client, f"/schedule/admin-sched/schedule.pdf?past_year={LAST_YEAR}"
        )
        assert "Last Year Bowl" in html
        assert "Old Timers Cup" not in html
        assert "Upcoming Cup" not in html
