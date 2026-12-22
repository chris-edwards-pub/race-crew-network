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

    def pdf_sections(self) -> list[tuple[str, list[Regatta]]]:
        """(heading, events) for the PDF: whatever the screen shows.

        Viewing an older year shows only that year; otherwise this year's past events.
        """
        if self.selected:
            return [(f"Past {self.selected_year}", self.selected)]
        if self.current:
            return [(f"Past {self.current_year}", self.current)]
        return []


def group_past_by_year(
    past: list[Regatta], selected_year: int | None, today: date
) -> PastGroups:
    """Split already-filtered past events into this year, older years and the viewed year.

    ``past`` keeps its order (newest first) within each group. ``selected_year`` is
    ignored unless it is an older year that has events.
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
    return groups
