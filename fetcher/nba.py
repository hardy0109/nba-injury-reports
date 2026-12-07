"""The NBA's official injury report PDFs: where they are, how to download one, how to parse it.

Taken from the private project's ingest/injury_reports.py (only the parts the fetch job needs).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

ET = ZoneInfo("America/New_York")
URL_STEM = "https://ak-static.cms.nba.com/referee/injury/Injury-Report_{}.pdf"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
PARSER_VERSION = "nbainjuries-1.1.1/clean-v1"

# URL format changes (US Eastern), mirroring nbainjuries._util.
LEGACY_LAST = datetime(2025, 12, 19, 15, 30)    # last hourly slot of the first legacy run
LEGACY2_FIRST = datetime(2025, 12, 19, 16, 45)  # hourly again until the 15-minute switch
NEW_FORMAT_FIRST = datetime(2025, 12, 22, 9, 0)  # 15-minute reports from here on

def report_filename(ts: datetime) -> str:
    """File name the NBA uses for the report at ts (also the name we save it under)."""
    if ts >= NEW_FORMAT_FIRST:
        stamp = ts.strftime("%Y-%m-%d_%I_%M%p")
    elif ts <= LEGACY_LAST or ts >= LEGACY2_FIRST:
        stamp = ts.replace(minute=0).strftime("%Y-%m-%d_%I%p")
    else:
        raise ValueError(f"no report slot at {ts}")
    return f"Injury-Report_{stamp}.pdf"


def report_url(ts: datetime) -> str:
    return URL_STEM.format(report_filename(ts)[len("Injury-Report_"):-len(".pdf")])


def now_et() -> datetime:
    return datetime.now(ET).replace(tzinfo=None)


@dataclass
class FetchResult:
    status: int | None       # HTTP status, or None if the request failed
    content: bytes | None
    error: str | None = None


def http_get(url: str, timeout: float = 30.0) -> FetchResult:
    import requests

    try:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout)
    except requests.RequestException as e:
        return FetchResult(None, None, f"{type(e).__name__}: {e}")
    if resp.status_code == 200:
        return FetchResult(200, resp.content)
    return FetchResult(resp.status_code, None, f"HTTP {resp.status_code}")


def nbainjuries_parse(pdf_path: Path, ts: datetime) -> pd.DataFrame:
    """Parse a saved PDF with nbainjuries (local mode: reads the file, no download)."""
    from nbainjuries import injury  # imported lazily: needs Java at runtime

    return injury.get_reportdata(ts, local=True, localdir=str(pdf_path.parent), return_df=True)
