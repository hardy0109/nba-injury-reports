# NBA official injury reports

Every official NBA injury report, fetched every 15 minutes by GitHub Actions and parsed
into one CSV per report.

- `reports/<YYYY-MM-DD>/Injury-Report_<date>_<hh>_<mm><AM|PM>.csv`: one file per report,
  named by the report's US Eastern date and time, with one row per listed player
  (`game_date, game_time_et, matchup, away_team, home_team, team, player_name, status,
  reason, not_yet_submitted, ...`).
- `state/done.json`: the report times already fetched (lets a late run catch up).

The source PDFs come from the NBA's public injury report page
(https://www.nba.com/players/injury-report). This repo only republishes the parsed rows,
unchanged. Parsing uses [nbainjuries](https://pypi.org/project/nbainjuries/).

Run it yourself: `pip install -r requirements.txt` (needs Java), then
`python -m fetcher.latest_report --state state --out new`.

The job keeps itself running: each run works for about an hour and then starts the next
one (the hourly schedule restarts the chain if it ever breaks). To stop it, disable the
workflow in the Actions tab.
