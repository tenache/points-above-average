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


def ends(found, plays):
    """Why plays end without an attempt or a turnover (wK on #46): each play's attempts and turnovers,
    counted as PAA counts them (a field goal, the first free throw of a trip of 2 or 3), from the
    events tagged with their play."""
    where = []
    plays = possessions(found, plays=True, where=where)
    used = [0] * len(plays)
    lone = [0] * len(plays)
    for (_, _, _, kind, detail), index in where:
        if index is None:
            continue
        if kind in ("fg", "to") or (kind == "ft" and detail[1] == 1 and detail[2] >= 2 and detail[3] in ("", "clear path")):
            used[index] += 1
        if kind == "ft" and detail[2] == 1 and detail[3] == "" and detail[0]:
            lone[index] += 1
    out = {"plays_with_2_or_more": sum(n >= 2 for n in used), "turnovers_without_the_ball":
           sum(1 for (_, _, _, kind, _), index in where if kind == "to" and index is None)}
    for i, play in enumerate(plays):
        if used[i]:
            continue
        following = plays[i + 1] if i + 1 < len(plays) and plays[i + 1][2] == play[2] else None
        reason = ("period ends" if following is None or following[3] <= 2
                  else "lost track" if play[1] == "unknown" or following[1] == "unknown"
                  else "made lone free throw" if lone[i] else "other")
        out[reason] = out.get(reason, 0) + 1
    return out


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
    no_attempt = ends(found, plays)
    counts = {"plays": len(plays), "play_points": sum(p[4] for p in plays),
              "unknown": sum(p[1] == "unknown" for p in plays),
              "attempts": sum(p["att"] for p in players), "points": sum(p["pts"] for p in players),
              "player_turnovers": len(PLAYER_TURNOVER.findall(html)),
              "team_turnovers": len(TEAM_TURNOVER.findall(html)),
              "reader_turnovers": sum(e[3] == "to" for e in found),
              **{f"no_attempt: {k}": v for k, v in no_attempt.items() if not k.startswith(("plays_with", "turnovers_"))},
              "plays_with_2_or_more": no_attempt["plays_with_2_or_more"],
              "turnovers_without_the_ball": no_attempt["turnovers_without_the_ball"]}
    return game_id, totals, counts


def league(counts):
    """League points per play and per attempt, and how attempts + turnovers compare with the plays."""
    total = {key: sum(c.get(key, 0) for c in counts) for key in set().union(*counts)}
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
