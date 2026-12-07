"""PAA around plays, step 1 (#45): league points per play, turnovers per play, and whether
attempts + turnovers count the plays.

python -m research.plays.plays   (writes out/summary.json; run the simulation first:
python -c "from research.turnovers.simulate import run; run(plays=True)")
"""

import json
import re
from pathlib import Path

from paa.parse import game as parse_game
from research.turnovers.possessions import counted, events, possessions
from research.turnovers.turnovers import season, summarize

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).parent / "out"
KINDS = ("steal", "dead", "drb", "score", "orb")
PLAYER_TURNOVER = re.compile(r'Turnover by <a href="/players/')
TEAM_TURNOVER = re.compile(r"Turnover by (?:Team|\s*\()")


def read(page):
    html = page.read_text(encoding="utf-8")
    game_id = page.stem.rsplit("_", 1)[1]
    found, _ = events(html)
    plays = possessions(found, plays=True)
    totals = {kind: [0, 0] for kind in KINDS}
    for play in plays:
        if counted(play):
            totals[play[1]][0] += 1
            totals[play[1]][1] += play[4]
    players = parse_game(html, game_id)["players"].values()
    counts = {"plays": len(plays), "play_points": sum(p[4] for p in plays),
              "unknown": sum(p[1] == "unknown" for p in plays),
              "attempts": sum(p["att"] for p in players), "points": sum(p["pts"] for p in players),
              "player_turnovers": len(PLAYER_TURNOVER.findall(html)),
              "team_turnovers": len(TEAM_TURNOVER.findall(html))}
    return game_id, totals, counts


def league(counts):
    """League points per play and per attempt, and how attempts + turnovers compare with the plays."""
    total = {key: sum(c[key] for c in counts) for key in counts[0]}
    used = total["attempts"] + total["player_turnovers"] + total["team_turnovers"]
    return {**total, "points_per_play": round(total["play_points"] / total["plays"], 4),
            "points_per_attempt": round(total["points"] / total["attempts"], 4),
            "points_per_attempt_or_turnover": round(total["points"] / used, 4),
            "attempts_plus_turnovers": used,
            "plays_over_attempts_plus_turnovers": round(total["plays"] / used, 4)}


def main():
    games, counts = {}, {}
    for page in sorted((ROOT / "cache").glob("boxscores_pbp_*.html")):
        game_id, totals, count = read(page)
        games[game_id], counts[game_id] = totals, count
    result = {}
    for label, ids in [("all", list(games))] + [
            (f"{y}-{str(y + 1)[2:]}", [g for g in games if season(g) == y]) for y in sorted({season(g) for g in games})]:
        result[label] = {"league": league([counts[g] for g in ids]),
                         "turnovers": summarize({g: games[g] for g in ids}),
                         "orb_plays": [sum(games[g]["orb"][0] for g in ids), sum(games[g]["orb"][1] for g in ids)]}
    OUT.mkdir(exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(result, indent=1))
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
