"""Season date windows used to decide which report times to ask for.

Windows run from the day before opening night (teams file a report the day
before a game) to the end of the Finals. Dates are US Eastern calendar dates,
inclusive. If a bound is uncertain we make it generous: an extra day only
costs a few requests that come back "not found" and are logged once.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Season:
    label: str        # '2024-25'
    start: date       # first date to request (day before opening night)
    end: date         # last date to request (end of Finals, or a generous bound)


SEASONS: tuple[Season, ...] = (
    Season("2021-22", date(2021, 10, 18), date(2022, 6, 16)),
    Season("2022-23", date(2022, 10, 17), date(2023, 6, 12)),
    Season("2023-24", date(2023, 10, 23), date(2024, 6, 17)),
    Season("2024-25", date(2024, 10, 21), date(2025, 6, 22)),
    # Finals end date not confirmed here; June 30 is a safe upper bound.
    Season("2025-26", date(2025, 10, 20), date(2026, 6, 30)),
    # Opening night 2026-10-20; Finals dates not yet published.
    Season("2026-27", date(2026, 10, 19), date(2027, 6, 30)),
)


def season_for(d: date) -> Season | None:
    """Season whose window contains d, or None in the off-season."""
    for s in SEASONS:
        if s.start <= d <= s.end:
            return s
    return None
