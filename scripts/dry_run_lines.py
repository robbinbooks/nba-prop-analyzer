#!/usr/bin/env python3
"""Prove the lines attach path without inventing API keys.

Prints:
  - whether SPORTSGAMEODDS_API_KEY / data/sgo_api_key is present (never the value)
  - free-tier call budget math for a once-daily NBA pull
  - mock attach result when no key is configured
  - live attach summary when a key is present (same code path as CI)

Exit 0 on a successful dry-run. Live fetch failures fall back to mock and still exit 0
unless the self-test fails.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from attach_lines import (  # noqa: E402
    BOOKS,
    OU_STATS,
    _self_test,
    attach,
    load_key,
    today,
)


def budget_math() -> dict:
    # Amateur free plan: 2,500 objects / rolling 30 days, 10 req/min.
    # /events returns one object per event (game), not per market.
    typical_nba_events_per_pull = 12  # tonight + near-term window, typical
    requests_per_pull = 1  # limit=20 covers a normal slate; rare nights need 2
    pulls_per_day = 1
    days = 30
    objects_nba = typical_nba_events_per_pull * pulls_per_day * days
    objects_shared_with_nfl = objects_nba + 15 * 1 * days  # NFL ~1 slate/day in season
    return {
        "plan": "SportsGameOdds Amateur (free)",
        "monthly_object_cap": 2500,
        "rpm_cap": 10,
        "nba_assumptions": {
            "events_per_pull": typical_nba_events_per_pull,
            "requests_per_pull": requests_per_pull,
            "pulls_per_day": pulls_per_day,
            "objects_per_month": objects_nba,
        },
        "shared_key_with_nfl_estimate": {
            "objects_per_month": objects_shared_with_nfl,
            "headroom_vs_2500": 2500 - objects_shared_with_nfl,
            "safe": objects_shared_with_nfl < 2500,
        },
        "notes": [
            "CI caches data/raw/sgo_events.json per Eastern calendar day.",
            "Same-day push/dispatch restores that cache and skips a new SGO pull.",
            "Workflow schedule is once daily at 1pm ET (EST/EDT dual cron + gate).",
            "Bind the same GitHub Actions secret name NFL uses: SPORTSGAMEODDS_API_KEY.",
        ],
    }


def sample_payload() -> dict:
    board_path = ROOT / "web" / "data" / "board.json"
    board_players: dict[str, dict] = {}
    if board_path.exists():
        try:
            board = json.loads(board_path.read_text())
            for player in board.get("players") or []:
                board_players[str(player.get("id") or "")] = player
        except json.JSONDecodeError:
            board_players = {}

    fixture = ROOT / "data" / "fixtures" / "mock_lines.json"
    players = []
    if fixture.exists():
        data = json.loads(fixture.read_text())
        by_player: dict[str, dict] = {}
        for row in data.get("lines") or []:
            pid = str(row.get("playerId") or "")
            market = row.get("market")
            if not pid or not market:
                continue
            known = board_players.get(pid) or {}
            player = by_player.setdefault(
                pid,
                {
                    "id": pid,
                    "name": known.get("name") or row.get("name") or pid,
                    "team": known.get("team") or row.get("team") or "MIN",
                    "markets": {},
                },
            )
            player["markets"][market] = {
                "line": float(row.get("line") or 0.5),
                "seasonAvg": float(row.get("line") or 0.5),
            }
        players = list(by_player.values())
    if not players:
        players = [{
            "id": "4594327",
            "name": "Anthony Edwards",
            "team": "MIN",
            "markets": {
                "pts": {"line": 25.5, "seasonAvg": 25.0},
                "reb": {"line": 5.5, "seasonAvg": 5.0},
                "ast": {"line": 4.5, "seasonAvg": 4.0},
                "pra": {"line": 35.5, "seasonAvg": 35.0},
            },
        }]
    return {
        "slateStart": today(),
        "slateEnd": today(),
        "source": "dry-run",
        "players": players,
    }


def main() -> None:
    _self_test()
    key_present = bool(load_key())
    payload = sample_payload()
    before_markets = sum(len(player["markets"]) for player in payload["players"])
    attach(payload)
    lines = payload.get("lines") or {}
    sportsbook_tags = sum(
        1
        for player in payload["players"]
        for market in player["markets"].values()
        if market.get("sportsbook")
    )
    by_market: dict[str, int] = {}
    samples: list[dict] = []
    for player in payload["players"]:
        for market_id, market in player["markets"].items():
            book = market.get("sportsbook")
            if not book:
                continue
            by_market[market_id] = by_market.get(market_id, 0) + 1
            if len(samples) < 8:
                samples.append({
                    "player": player["name"],
                    "market": market_id,
                    "line": market.get("line"),
                    "book": book.get("label") or book.get("book"),
                    "odds": book.get("odds"),
                })

    report = {
        "easternDate": today(),
        "keyPresent": key_present,
        "keySourcesChecked": ["SPORTSGAMEODDS_API_KEY", "data/sgo_api_key"],
        "booksPriority": [label for _id, label in BOOKS],
        "marketsMapped": sorted(set(OU_STATS.values())),
        "inputMarkets": before_markets,
        "linesMeta": lines,
        "sportsbookTags": sportsbook_tags,
        "tagsByMarket": by_market,
        "samples": samples,
        "budget": budget_math(),
        "secretsToBindOnRepo": [
            {
                "name": "SPORTSGAMEODDS_API_KEY",
                "where": "GitHub → nba-prop-analyzer → Settings → Secrets and variables → Actions",
                "alsoOk": "Environment secret on github-pages (workflow already reads secrets.*)",
                "sameAs": "robbinbooks/nfl-prop-analyzer (live DraftKings today)",
                "withoutIt": "season-average lines + committed mock fixtures",
            },
            {
                "name": "PLAYBOOK_API_KEY",
                "where": "same Actions secrets page",
                "optional": True,
                "withoutIt": "Smart Money splits empty; ESPN injuries still used",
            },
        ],
        "ok": True,
    }
    print(json.dumps(report, indent=2))
    if not key_present:
        print(
            "\nDRY-RUN: no key configured. Mock/season-average path works. "
            "Bind SPORTSGAMEODDS_API_KEY on this repo (copy from NFL) then re-run "
            "workflow_dispatch or wait for the daily 1pm ET job for live lines.",
            file=sys.stderr,
        )


if __name__ == "__main__":
    main()
