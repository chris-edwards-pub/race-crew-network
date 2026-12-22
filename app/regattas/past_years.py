"""Group past events by year: this year's are always shown, older years one at a time."""

from dataclasses import dataclass, field
from datetime import date

from app.models import Regatta


@dataclass
class PastGroups:
    current_year: int
    current: list[Regatta] = field(default_factory=list)
    # Older years that have events, newest first
    older_years: list[int] = field(default_factory=list)
    # The older year being viewed (None when none is, or the requested one has no events)
    selected_year: int | None = None
    selected: list[Regatta] = field(default_factory=list)
    # Upcoming and this year's past start open and toggle independently
    # (?hide_upcoming=1, ?hide_past=1); opening an older year closes both
    upcoming_open: bool = True
    current_open: bool = True

    def pdf_sections(self) -> list[tuple[str, list[Regatta]]]:
        """(heading, events) for the PDF: whatever the screen shows.

        Viewing an older year shows only that year; otherwise this year's past events,
        unless they're collapsed.
        """
        if self.selected:
            return [(f"Past {self.selected_year}", self.selected)]
        if self.current_open and self.current:
            return [(f"Past {self.current_year}", self.current)]
        return []

    @property
    def view_args(self) -> dict:
        """Query args that reproduce this view (for the PDF link and filter form)."""
        if self.selected_year:
            return {"past_year": self.selected_year}
        args = {}
        if not self.upcoming_open:
            args["hide_upcoming"] = 1
        if not self.current_open:
            args["hide_past"] = 1
        return args


def group_past_by_year(
    past: list[Regatta],
    selected_year: int | None,
    today: date,
    hide_current: bool = False,
    hide_upcoming: bool = False,
) -> PastGroups:
    """Split already-filtered past events into this year, older years and the viewed year.

    ``past`` keeps its order (newest first) within each group. ``selected_year`` is
    ignored unless it is an older year that has events. ``hide_current`` and
    ``hide_upcoming`` collapse this year's past events and Upcoming; viewing an older
    year collapses both.
    """
    groups = PastGroups(current_year=today.year)
    groups.current = [r for r in past if r.start_date.year == today.year]
    groups.older_years = sorted(
        {r.start_date.year for r in past if r.start_date.year < today.year},
        reverse=True,
    )
    if selected_year in groups.older_years:
        groups.selected_year = selected_year
        groups.selected = [r for r in past if r.start_date.year == selected_year]
    viewing_older = groups.selected_year is not None
    groups.current_open = not hide_current and not viewing_older
    groups.upcoming_open = not hide_upcoming and not viewing_older
    return groups
