"""What a turnover hands the other team, from every cached play-by-play page (#43).

python -m research.turnovers.turnovers   (writes out/summary.json; run simulate.py first)
"""

import json
import random
from pathlib import Path

from research.turnovers.possessions import counted, events, possessions

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).parent / "out"
KINDS = ("steal", "dead", "drb", "score")


def season(game_id):
    """2025 for a game of the 2025-26 season (ids start with the date)."""
    year, month = int(game_id[:4]), int(game_id[4:6])
    return year if month >= 8 else year - 1


def game_totals(pages):
    """Per game: {kind: [possessions, points]}, plus a check on real pages: points placed in a
    possession vs the final score, and possessions the reader lost track of."""
    games, placed, scored, gaps, unknown = {}, 0, 0, [], 0
    for page in pages:
        game_id = page.stem.rsplit("_", 1)[1]
        found, final = events(page.read_text(encoding="utf-8"))
        totals = {kind: [0, 0] for kind in KINDS}
        mine = possessions(found)
        unknown += sum(p[1] == "unknown" for p in mine)
        game_placed = sum(p[4] for p in mine)
        placed += game_placed
        if final:
            gaps.append(sum(final.values()) - game_placed)
        for possession in mine:
            if counted(possession):
                totals[possession[1]][0] += 1
                totals[possession[1]][1] += possession[4]
        scored += sum(final.values()) if final else 0
        games[game_id] = totals
    check = {"points_placed": placed, "points_scored": scored, "games_exact": sum(g == 0 for g in gaps),
             "games_off_by_more_than_3": sum(abs(g) > 3 for g in gaps),
             "mean_gap_per_game": round(sum(gaps) / len(gaps), 3), "unknown_possessions": unknown,
             "unknown_per_game": round(unknown / len(games), 3)}
    return games, check


def measures(totals):
    """Points per possession by start, the baseline and the extra costs, from summed totals."""
    n = {kind: sum(t[kind][0] for t in totals) for kind in KINDS}
    pts = {kind: sum(t[kind][1] for t in totals) for kind in KINDS}
    ppp = {kind: pts[kind] / n[kind] for kind in KINDS}
    base = (pts["drb"] + pts["score"]) / (n["drb"] + n["score"])
    alls = (pts["steal"] + pts["dead"]) / (n["steal"] + n["dead"])
    return {**{f"ppp_{k}": ppp[k] for k in KINDS}, "baseline": base,
            "extra_steal": ppp["steal"] - base, "extra_dead": ppp["dead"] - base,
            "extra_any": alls - base, "steal_minus_dead": ppp["steal"] - ppp["dead"]}


def summarize(games, reps=1000, seed=43):
    totals = list(games.values())
    point = measures(totals)
    rng = random.Random(seed)
    draws = [measures([rng.choice(totals) for _ in totals]) for _ in range(reps)]
    out = {"games": len(totals),
           "possessions": {k: sum(t[k][0] for t in totals) for k in KINDS}}
    for key, value in point.items():
        values = sorted(d[key] for d in draws)
        out[key] = [round(value, 4), round(values[int(0.025 * reps)], 4), round(values[int(0.975 * reps) - 1], 4)]
    return out


def main():
    pages = sorted((ROOT / "cache").glob("boxscores_pbp_*.html"))
    games, check = game_totals(pages)
    result = {"check": check, "all": summarize(games)}
    for year in sorted({season(g) for g in games}):
        result[f"{year}-{str(year + 1)[2:]}"] = summarize({g: t for g, t in games.items() if season(g) == year})
    OUT.mkdir(exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(result, indent=1))
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
