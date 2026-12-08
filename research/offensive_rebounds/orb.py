"""Offensive rebounds, step 3 of #45 (#48): what the play an offensive rebound wins is worth, player
against team offensive rebounds, and what crediting the rebounder one play would do to the page.

python -m research.offensive_rebounds.orb   (writes out/summary.json; run the simulation first:
python -c "from research.turnovers.simulate import run; run(plays=True)")
"""

import json
import random
import re
from collections import defaultdict
from pathlib import Path

from paa import stats, update
from research.turnovers.possessions import counted, events, possessions
from research.turnovers.turnovers import season

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).parent / "out"
KINDS = ("steal", "dead", "drb", "score", "orb")
PLAYER_ORB = re.compile(r'Offensive rebound by <a href="/players/\w/(\w+)\.html"')
TEAM_ORB = re.compile(r"Offensive rebound by Team")


def read(html):
    """One page: {kind: [plays, points]} over counted plays, the offensive rebounds by who got them and
    what the reader made of them, and each player's offensive rebounds."""
    found, _ = events(html)
    where = []
    plays = possessions(found, plays=True, where=where)
    totals = {kind: [0, 0] for kind in KINDS}
    for play in plays:
        if counted(play):
            totals[play[1]][0] += 1
            totals[play[1]][1] += play[4]
    orbs = defaultdict(int)
    for (_, _, _, kind, player), index in where:
        if kind != "orb":
            continue
        who = "player" if player else "team"
        what = "none" if index is None else plays[index][1]  # "orb", or "unknown" when the reader lost track
        orbs[f"{who}: {what}"] += 1
    orbs["orb plays"] = sum(p[1] == "orb" for p in plays)
    orbs["page: player"] = len(PLAYER_ORB.findall(html))
    orbs["page: team"] = len(TEAM_ORB.findall(html))
    by_player = defaultdict(int)
    for pid in PLAYER_ORB.findall(html):
        by_player[pid] += 1
    return totals, dict(orbs), dict(by_player)


def measures(totals):
    n = {k: sum(t[k][0] for t in totals) for k in KINDS}
    pts = {k: sum(t[k][1] for t in totals) for k in KINDS}
    base = (pts["drb"] + pts["score"]) / (n["drb"] + n["score"])
    return {"ppp_orb": pts["orb"] / n["orb"], "baseline": base, "extra_orb": pts["orb"] / n["orb"] - base}


def summarize(games, reps=1000, seed=48):
    totals = list(games.values())
    point = measures(totals)
    rng = random.Random(seed)
    draws = [measures([rng.choice(totals) for _ in totals]) for _ in range(reps)]
    out = {"games": len(totals), "orb_plays": sum(t["orb"][0] for t in totals)}
    for key, value in point.items():
        values = sorted(d[key] for d in draws)
        out[key] = [round(value, 4), round(values[int(0.025 * reps)], 4), round(values[int(0.975 * reps) - 1], 4)]
    return out


def effect(games, orbs, names):
    """PAA today against PAA with the rebounder credited one play: L = (points − 0.18 × steals) /
    (plays − players' offensive rebounds), and each offensive rebound earns L. Qualified players."""
    lines = [(pid, p) for g in games for pid, p in g["players"].items()]
    net = sum(p["pts"] - stats.steal_cost(p) for _, p in lines)
    plays = sum(stats.plays(p) for _, p in lines)
    total_orb = sum(orbs.values())
    new_league = net / (plays - total_orb)
    league, rows = stats.season(games, names, shares=update.assist_split(games, log=lambda *_: None)["zones"])
    out = []
    for r in rows:
        if not r["qualified"]:
            continue
        orb = orbs.get(r["id"], 0)
        paa = r["pts"] - new_league * r["plays"] - stats.STEAL_EXTRA * r["stl_tov"] + new_league * orb
        out.append({"id": r["id"], "name": r["name"], "gp": r["gp"], "orb_pg": orb / r["gp"],
                    "paa_pg": r["paa_pg"], "new_paa_pg": paa / r["gp"],
                    "paa_ast_pg": r["paa_ast_pg"], "new_paa_ast_pg": (r["paa_ast"] - r["paa"] + paa) / r["gp"]})
    # Players with offensive rebounds but no row (no plays) still count in the league: their credit is
    # in the sum, so the league adds up to 0 over every line, not over the rows.
    check = sum(p["pts"] - new_league * stats.plays(p) - stats.steal_cost(p) for _, p in lines) + new_league * total_orb
    result = {"league_today": league, "league_new": new_league, "player_orbs": total_orb,
              "league_paa_sum": round(check, 6), "qualified": len(out)}
    for key in ("paa_pg", "paa_ast_pg"):
        before = {r["id"]: i + 1 for i, r in enumerate(sorted(out, key=lambda r: -r[key]))}
        after = sorted(out, key=lambda r: -r["new_" + key])
        rank = {r["id"]: i + 1 for i, r in enumerate(after)}
        moves = sorted(out, key=lambda r: r["new_" + key] - r[key])

        def row(r):
            return {"name": r["name"], "before": round(r[key], 2), "after": round(r["new_" + key], 2),
                    "rank_before": before[r["id"]], "rank_after": rank[r["id"]], "orb_pg": round(r["orb_pg"], 1)}
        result[key] = {"top_15": [row(r) for r in after[:15]], "risers": [row(r) for r in moves[::-1][:10]],
                       "fallers": [row(r) for r in moves[:10]]}
    return result


def main():
    totals, counts, by_game = {}, defaultdict(int), {}
    for page in sorted((ROOT / "cache").glob("boxscores_pbp_*.html")):
        game_id = page.stem.rsplit("_", 1)[1]
        t, c, p = read(page.read_text(encoding="utf-8"))
        totals[game_id], by_game[game_id] = t, p
        for k, v in c.items():
            counts[(season(game_id), k)] += v
    result = {"simulation": json.loads((ROOT / "research/turnovers/out/simulation_plays.json").read_text())["offensive_rebounds_read_exactly"]}
    for label, ids in [("all", list(totals))] + [
            (f"{y}-{str(y + 1)[2:]}", [g for g in totals if season(g) == y]) for y in sorted({season(g) for g in totals})]:
        years = {season(g) for g in ids}
        keys = sorted({k for (_, k) in counts})
        result[label] = {"orb_play": summarize({g: totals[g] for g in ids}),
                         "counts": {k: sum(counts[(y, k)] for y in years) for k in keys}}
    games = update.load_games()
    missing = [g["id"] for g in games if g["id"] not in by_game]
    if missing:
        raise SystemExit(f"{len(missing)} of this season's games have no cached page, e.g. {missing[0]}")
    orbs = defaultdict(int)
    for g in games:
        for pid, n in by_game[g["id"]].items():
            orbs[pid] += n
    names = json.loads((update.DATA / "players.json").read_text(encoding="utf-8"))
    result["effect"] = {"games": len(games), "through": max(g["id"] for g in games)[:8], **effect(games, orbs, names)}
    OUT.mkdir(exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
