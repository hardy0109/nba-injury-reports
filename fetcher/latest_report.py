"""Fetch every official NBA injury report (one every 15 minutes, US Eastern) and keep the parsed rows.

Each run of `python -m fetcher.latest_report --state state --out new`:
  1. fetches every report of the last 24 hours that earlier runs did not save (what they
     saved is listed in state/done.json, committed to this repo), so a late or skipped run
     loses nothing;
  2. for the current 15-minute slot, keeps asking every 60 seconds until that report is out
     (up to WAIT_MINUTES), then leaves it for the next run;
  3. parses each new PDF with nbainjuries (needs Java) and writes one CSV per report.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Iterable

import pandas as pd

from fetcher import nba as ir
from fetcher.injury_clean import clean_report
from fetcher.seasons import season_for

LOOK_BACK_SLOTS = 12          # three hours: the NBA sometimes skips or posts late
WAIT_MINUTES = 10             # how long a run keeps asking for its own slot's report
CATCH_UP_HOURS = 24           # each run looks back this far for reports it doesn't have yet
WEBFETCH_VERSION = "latest-report-v1"


def newest_slots(now_et: datetime, n: int = LOOK_BACK_SLOTS) -> list[datetime]:
    """The last n report times at or before now (newest first)."""
    t = now_et.replace(second=0, microsecond=0)
    t -= timedelta(minutes=t.minute % 15)
    return [t - timedelta(minutes=15 * i) for i in range(n)]


def _write_report(out: Path, ts: datetime, url: str, content: bytes, parser, prev: dict | None) -> dict:
    """Save one PDF and its parsed rows. If the PDF is byte-identical to the previous
    report, its rows are reused (with this report's time) instead of parsing again."""
    name = ir.report_filename(ts)
    pdf = out / name
    pdf.write_bytes(content)
    sha = hashlib.sha256(content).hexdigest()
    fetched = datetime.utcnow().replace(microsecond=0)
    if prev and prev.get("sha256") == sha and Path(prev["csv_path"]).exists():
        rows = pd.read_csv(prev["csv_path"])
        rejected = prev.get("rejected", 0)
    else:
        clean, rejects = clean_report(parser(pdf, ts))
        rows, rejected = pd.DataFrame(clean), len(rejects)
        if not rows.empty:
            season = season_for(ts.date())
            rows.insert(0, "season", season.label if season else "unknown")
    if not rows.empty:
        rows["report_ts_et"] = ts
        rows["source_file"] = f"raw/injury_reports_latest/{name}"
        rows["fetched_at_utc"] = fetched
        rows["parsed_at_utc"] = fetched
        rows["parser_version"] = ir.PARSER_VERSION
    csv = pdf.with_suffix(".csv")
    rows.to_csv(csv, index=False)
    return {"report_ts_et": ts.isoformat(), "url": url, "pdf": name, "csv": csv.name, "csv_path": str(csv),
            "rows": len(rows), "rejected": rejected, "sha256": sha, "fetched_at_utc": fetched.isoformat() + "Z"}


def catch_up(state: Path, out: Path, *, getter: Callable[[str], ir.FetchResult] = ir.http_get,
             parser: Callable[[Path, datetime], pd.DataFrame] = ir.nbainjuries_parse,
             now: Callable[[], datetime] = ir.now_et, sleep: Callable[[float], None] = time.sleep,
             wait_minutes: float = WAIT_MINUTES, day_start_hour: int | None = None, log=print) -> dict:
    """Fetch every report slot since the last one in `state`, waiting for the current one.
    New reports go to `out` (to publish) and to `state` (so the next run knows them)."""
    state.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    done_file = state / "done.json"
    done = json.loads(done_file.read_text()) if done_file.exists() else {}
    start = now()
    current = newest_slots(start, 1)[0]
    if day_start_hour is None:
        day0 = current - timedelta(hours=CATCH_UP_HOURS)
    else:
        day0 = current.replace(hour=day_start_hour, minute=0)
        if day0 > current:
            day0 -= timedelta(days=1)
    slots, t = [], day0
    while t <= current:
        slots.append(t)
        t += timedelta(minutes=15)
    prev = max((done[k] for k in done if done[k].get("csv_path")), key=lambda d: d["report_ts_et"], default=None)
    new, missed = [], []
    for ts in slots:
        key = ts.isoformat()
        if key in done:
            continue
        url = ir.report_url(ts)
        deadline = start + timedelta(minutes=wait_minutes) if ts == current else start
        while True:
            res = getter(url)
            if res.status == 200 and res.content and res.content.startswith(b"%PDF"):
                info = _write_report(out, ts, url, res.content, parser, prev)
                # keep a copy in state for the "unchanged PDF" shortcut next run
                kept = state / info["csv"]
                kept.write_bytes((out / info["csv"]).read_bytes())
                info["csv_path"] = str(kept)
                done[key] = info
                prev = info
                new.append(info)
                log(f"saved {ts:%Y-%m-%d %H:%M} ET: {info['rows']} rows")
                break
            if now() >= deadline:
                if ts < current - timedelta(hours=2):
                    done[key] = {"report_ts_et": key, "missing": True}   # old enough: stop asking
                missed.append(key)
                break
            sleep(60)
    # keep the state small: forget reports older than two days
    cutoff = (current - timedelta(days=2)).isoformat()
    for key in [k for k in done if k < cutoff]:
        old = done.pop(key)
        if old.get("csv_path"):
            Path(old["csv_path"]).unlink(missing_ok=True)
    done_file.write_text(json.dumps(done, indent=1))
    if new:
        (out / "latest.json").write_text(json.dumps(new[-1], indent=1))
    return {"new": [n["report_ts_et"] for n in new], "missed": missed}


def main(argv: Iterable[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m fetcher.latest_report", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--state", type=Path, default=Path("state"))
    ap.add_argument("--out", type=Path, default=Path("new"))
    args = ap.parse_args(list(argv) if argv is not None else None)
    got = catch_up(args.state, args.out)
    print(f"new reports: {len(got['new'])}, not out yet: {got['missed']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
