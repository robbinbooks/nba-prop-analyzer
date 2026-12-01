# NBA Prop Analyzer

NBA twin of [robbinbooks/nfl-prop-analyzer](https://github.com/robbinbooks/nfl-prop-analyzer): a static prop board plus Smart Money slate.

## What it does

- Loads tonight’s (and near-term) NBA games and rostered players from ESPN
- Builds prop markets: PTS, REB, AST, 3PM, STL, BLK, PRA, Pts+Reb, Pts+Ast, Reb+Ast
- Starts each line at season average (half-point), then attaches sportsbook lines when keyed
- Shows hit rate, over/under streak, and a 0–100 matchup score
- Smart Money view for game cards, ranks, optional public splits

## Run locally

```bash
python3 scripts/build_board.py
python3 scripts/build_slate.py
cd web && python3 -m http.server 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

Self-checks:

```bash
python3 scripts/attach_lines.py
python3 scripts/dry_run_lines.py   # proves mock/live attach + prints free-tier budget
```

## Secrets

Do not invent or commit keys. Prefer GitHub Actions secrets (same names as NFL) or local gitignored files:

| Secret / file | Purpose | Without it |
| --- | --- | --- |
| `SPORTSGAMEODDS_API_KEY` or `data/sgo_api_key` | Live DraftKings/FanDuel props via SportsGameOdds (`leagueID=NBA`) | Season-average lines + committed `data/fixtures/mock_lines.json` |
| `PLAYBOOK_API_KEY` or `data/playbook_api_key` | Public money splits + injury overlay | ESPN injuries only; Smart Money splits empty |

Bind on this repo (Actions cannot read NFL’s secrets):

1. GitHub → `robbinbooks/nba-prop-analyzer` → **Settings → Secrets and variables → Actions**
2. Add `SPORTSGAMEODDS_API_KEY` with the **same value already used on** `nfl-prop-analyzer` (that board is live DraftKings today)
3. Optional: add `PLAYBOOK_API_KEY` the same way
4. Run **Actions → Daily refresh → Run workflow**, or wait for the 1pm ET schedule

Until the SGO secret is present, Pages stays on mock book tags (CI log: `No SportsGameOdds key` → `attached 48 mock lines`).

## Free-tier budget (SportsGameOdds Amateur)

| Cap | Value |
| --- | --- |
| Objects / rolling 30 days | 2,500 (1 object ≈ 1 event/game returned) |
| Requests / minute | 10 (monthly request count is unlimited) |

Once-daily NBA pull assumptions:

- ~12 NBA events in the slate window → **~12 objects / day** → **~360 / month**
- Workflow is **1pm ET only** (EST/EDT dual cron + gate); push/dispatch reuse an Eastern-day Actions cache of `data/raw/sgo_events.json` so same-day redeploys do not re-hit SGO
- Shared key with NFL (~15 events/day in season) → **~360 + ~450 ≈ 810 objects / month**, well under 2,500

Do **not** restore the old 4× Eastern schedule on a shared free key without raising the object budget.

## Layout

- `web/` — static UI (`index.html`, `app.js`, `smart.js`, `styles.css`, `data/*.json`)
- `scripts/build_board.py` — ESPN slate + gamelogs → `web/data/board.json`
- `scripts/build_slate.py` — Smart Money cards → `web/data/slate.json`
- `scripts/attach_lines.py` — SportsGameOdds (`leagueID=NBA`) or mock fixtures
- `scripts/matchup_engine.py` — market matchup score
- `scripts/playbook.py` — Playbook splits (`league=NBA`)
- `.github/workflows/daily.yml` — once-daily rebuild + GitHub Pages
- `scripts/dry_run_lines.py` — attach-path dry-run + call-budget report

## Notes

- Book priority matches NFL: DraftKings → FanDuel → Novig (Novig dropped automatically if the free key rejects it).
- Matchup weights are unvalidated starting points (same honesty as the NFL board).
- This is a research view, not a sportsbook.
