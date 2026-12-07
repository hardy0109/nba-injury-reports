"""Turn one parsed injury report (a DataFrame from nbainjuries) into clean rows.

Pure functions, no I/O, so they are easy to test. Rows that fail a check are
returned as rejects with the reason, never silently dropped.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any

import pandas as pd

EXPECTED_COLUMNS = [
    "Game Date", "Game Time", "Matchup", "Team", "Player Name", "Current Status", "Reason",
]
VALID_STATUSES = {"Available", "Probable", "Questionable", "Doubtful", "Out"}
MATCHUP_RE = re.compile(r"^([A-Z]{2,3})@([A-Z]{2,3})$")
WS_RE = re.compile(r"\s+")


def _text(value: Any) -> str | None:
    """Collapse whitespace; treat NaN/None/empty as missing."""
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    s = WS_RE.sub(" ", str(value)).strip()
    return s or None


def _parse_game_date(value: str | None):
    if value is None:
        return None
    for fmt in ("%m/%d/%Y", "%m/%d/%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def clean_report(df: pd.DataFrame) -> tuple[list[dict], list[dict]]:
    """Split a parsed report into (clean rows, rejects).

    Clean row keys: game_date, game_time_et, matchup, away_team, home_team, team,
    player_name, status, reason, not_yet_submitted.
    Reject keys: raw_row_json, problem.
    """
    missing = [c for c in EXPECTED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"parsed report is missing columns: {missing}")

    clean: list[dict] = []
    rejects: list[dict] = []
    for raw in df[EXPECTED_COLUMNS].to_dict(orient="records"):
        row = {k: _text(v) for k, v in raw.items()}
        problems: list[str] = []

        game_date = _parse_game_date(row["Game Date"])
        if game_date is None:
            problems.append("bad game date")

        matchup = (row["Matchup"] or "").replace(" ", "")
        m = MATCHUP_RE.match(matchup)
        if not m:
            problems.append("bad matchup")

        if not row["Team"]:
            problems.append("missing team")

        reason = row["Reason"]
        not_submitted = (
            row["Player Name"] is None
            and reason is not None
            and reason.casefold() == "not yet submitted"
        )

        status = row["Current Status"]
        if not not_submitted:
            if not row["Player Name"]:
                problems.append("missing player")
            if status is None:
                problems.append("missing status")
            else:
                status = status.title()
                if status not in VALID_STATUSES:
                    problems.append(f"unknown status '{row['Current Status']}'")

        if problems:
            rejects.append({
                "raw_row_json": json.dumps(row, default=str, ensure_ascii=False),
                "problem": "; ".join(problems),
            })
            continue

        clean.append({
            "game_date": game_date,
            "game_time_et": row["Game Time"],
            "matchup": matchup,
            "away_team": m.group(1),
            "home_team": m.group(2),
            "team": row["Team"],
            "player_name": None if not_submitted else row["Player Name"],
            "status": None if not_submitted else status,
            "reason": reason,
            "not_yet_submitted": not_submitted,
        })
    return clean, rejects
