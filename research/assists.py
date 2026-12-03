"""Research for issue #20: how much more efficient are assisted shots than unassisted ones?

Run once from the Action (research.yml); this sandbox can't reach the sites.

1. Fetches the play-by-play page of every saved NBA game (politely, cached in cache/) and writes
   every field-goal attempt to research/out/shots.csv: shooter, made, value, distance, passer.
   Play-by-play only names a passer on makes, so assisted misses can't be counted from it.
2. Tries NBA.com's tracking stats, which count potential assists (passes to a teammate who shoots
   within one dribble), so that assisted attempts, makes and misses included, can be estimated.
   Saved raw in research/out/nba/; a refusal there is logged, not fatal.

    python -m research.assists [--cache cache] [--max-games N]
"""

import argparse
import csv
import json
import re
import sys
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

from paa import fetch
from paa.parse import FIELD_GOAL, PLAYER_HREF, _player_id
from paa.update import DATA, SEASON_END_YEAR, this_season

OUT = Path(__file__).parent / "out"
DISTANCE = re.compile(r"\bfrom (\d+) ft\b")
ASSIST = re.compile(r"\(assist by\b")


def shots(pbp_html, game_id):
    """Every field-goal attempt on the page: (game, side, shooter, made, value, distance, passer)."""
    soup = BeautifulSoup(pbp_html, "html.parser")
    table = soup.find("table", id="pbp")
    if table is None:
        raise ValueError(f"{game_id}: no play-by-play table")
    period = 0
    out = []
    for row in table.find_all("tr"):
        if "thead" in (row.get("class") or []):
            period += row.get("id") is not None
            continue
        cells = row.find_all("td")
        if len(cells) != 6:
            continue
        for index, side in ((1, "away"), (5, "home")):
            cell = cells[index]
            links = cell.find_all("a", href=PLAYER_HREF)
            if not links:
                continue
            first = next((c for c in cell.contents if not (isinstance(c, str) and not c.strip())), None)
            if first is not links[0]:
                continue
            rest = ""
            for sibling in links[0].next_siblings:
                rest += sibling if isinstance(sibling, str) else sibling.get_text()
            rest = " ".join(rest.split())
            shot = FIELD_GOAL.match(rest)
            if not shot:
                continue
            made = shot.group(1) == "makes"
            if "at rim" in rest:
                distance = 0
            else:
                match = DISTANCE.search(rest)
                distance = int(match.group(1)) if match else None
            passer = None
            if ASSIST.search(rest):
                # The passer is the link inside "(assist by ...)"; a block names the blocker instead.
                passer = next((_player_id(l) for l in links[1:]
                               if isinstance(l.previous_sibling, str)
                               and l.previous_sibling.rstrip().endswith("assist by")), None) or "?"
            out.append({"game": game_id, "period": period, "clock": cells[0].get_text(strip=True),
                        "side": side, "shooter": _player_id(links[0]), "made": int(made),
                        "value": int(shot.group(2)), "distance": distance, "passer": passer or "",
                        "text": rest})
    return out


NBA_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/130.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Origin": "https://www.nba.com",
    "Referer": "https://www.nba.com/",
}


def nba_requests(season):
    common = {"Season": season, "SeasonType": "Regular Season", "LeagueID": "00", "PerMode": "Totals"}
    reqs = {
        "team_base": ("leaguedashteamstats", {**common, "MeasureType": "Base", "PaceAdjust": "N",
                                              "PlusMinus": "N", "Rank": "N", "Period": "0",
                                              "LastNGames": "0", "Month": "0", "OpponentTeamID": "0"}),
        "team_passing": ("leaguedashptstats", {**common, "PtMeasureType": "Passing", "PlayerOrTeam": "Team"}),
        "team_catch_shoot": ("leaguedashptstats", {**common, "PtMeasureType": "CatchShoot",
                                                   "PlayerOrTeam": "Team"}),
        "team_pull_up": ("leaguedashptstats", {**common, "PtMeasureType": "PullUpShot", "PlayerOrTeam": "Team"}),
        "team_drives": ("leaguedashptstats", {**common, "PtMeasureType": "Drives", "PlayerOrTeam": "Team"}),
    }
    for label in ("0 Dribbles", "1 Dribble", "2 Dribbles", "3-6 Dribbles", "7+ Dribbles"):
        key = "team_dribbles_" + label.split()[0].replace("+", "plus").replace("-", "to")
        reqs[key] = ("leaguedashteamptshot", {**common, "DribbleRange": label})
    for label in ("Touch < 2 Seconds", "Touch 2-6 Seconds", "Touch 6+ Seconds"):
        key = "team_touch_" + label.split()[1].replace("<", "lt").replace("+", "plus").replace("-", "to")
        reqs[key] = ("leaguedashteamptshot", {**common, "TouchTimeRange": label})
    for label in ("Catch and Shoot", "Pullups", "Less Than 10 ft"):
        key = "team_general_" + label.lower().replace(" ", "_")
        reqs[key] = ("leaguedashteamptshot", {**common, "GeneralRange": label})
    return reqs


def nba_stats(season, log=print):
    folder = OUT / "nba"
    folder.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update(NBA_HEADERS)
    for key, (endpoint, params) in nba_requests(season).items():
        try:
            response = session.get(f"https://stats.nba.com/stats/{endpoint}", params=params, timeout=40)
            response.raise_for_status()
            (folder / f"{key}.json").write_text(response.text, encoding="utf-8")
            log(f"nba {key}: ok")
        except Exception as error:  # noqa: BLE001 - research: log and go on
            log(f"nba {key}: {error}")
        time.sleep(2)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", default="cache")
    parser.add_argument("--max-games", type=int, default=10_000)
    parser.add_argument("--skip-nba", action="store_true")
    args = parser.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    if not args.skip_nba:
        nba_stats(f"{SEASON_END_YEAR - 1}-{str(SEASON_END_YEAR)[2:]}")
    fetcher = fetch.Fetcher(cache_dir=args.cache)
    ids = sorted(p.stem for p in (DATA / "games").glob("*.json") if this_season(p.stem))[:args.max_games]
    rows, failed = [], []
    for n, gid in enumerate(ids, 1):
        try:
            rows += shots(fetcher.get(fetch.pbp_path(gid)), gid)
        except fetch.RateLimited:
            raise
        except Exception as error:  # noqa: BLE001
            failed.append(f"{gid}: {error}")
        if n % 25 == 0:
            print(f"{n}/{len(ids)} games, {len(rows)} shots", flush=True)
    with open(OUT / "shots.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["game"])
        writer.writeheader()
        writer.writerows(rows)
    (OUT / "summary.json").write_text(json.dumps({"games": len(ids), "shots": len(rows), "failed": failed},
                                                 indent=1), encoding="utf-8")
    print(f"{len(ids)} games, {len(rows)} shots, {len(failed)} failed", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
