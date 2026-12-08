"""Rule B on this season's page (#48): PAA + s·L·(orb − e·chances), with s from the teammates check.
The check's decision was withdrawn after review (README, *Withdrawn after review*), so this shows
what it would have done, not what the page will do.

python -m research.offensive_rebounds.ranking   (after teammates; writes out/ranking.json)
"""

import json
from collections import defaultdict

from paa import stats, update
from research.offensive_rebounds.teammates import OUT, chances, decide, load_games


def main():
    check = json.loads((OUT / "teammates.json").read_text(encoding="utf-8"))
    s = decide(*check["interval"])
    games = update.load_games()
    ids = {g["id"] for g in games}
    box = [g for g in load_games() if g["id"] in ids]
    if len(box) != len(ids):
        raise SystemExit(f"{len(ids) - len(box)} of this season's games have no box score")
    e = sum(o for g in box for _, _, o in g["players"].values()) / sum(sum(chances(g).values()) for g in box)
    above = defaultdict(float)
    orb, minutes = defaultdict(int), defaultdict(float)
    for g in box:
        c = chances(g)
        for pid, (_, m, o) in g["players"].items():
            above[pid] += o - e * c[pid]
            orb[pid] += o
            minutes[pid] += m
    names = json.loads((update.DATA / "players.json").read_text(encoding="utf-8"))
    league, rows = stats.season(games, names, shares=update.assist_split(games, log=lambda *_: None)["zones"])
    rows = [r for r in rows if r["qualified"]]
    term = {r["id"]: (s or 0) * league * above[r["id"]] / r["gp"] for r in rows}
    result = {"s": s, "league": league, "e_this_season": e, "games": len(box),
              "term_sum_all_players": (s or 0) * league * sum(above.values())}
    for key in ("paa_pg", "paa_ast_pg"):
        before = {r["id"]: i + 1 for i, r in enumerate(sorted(rows, key=lambda r: -r[key]))}
        after = sorted(rows, key=lambda r: -(r[key] + term[r["id"]]))
        rank = {r["id"]: i + 1 for i, r in enumerate(after)}

        def row(r):
            return {"name": r["name"], "before": round(r[key], 2), "after": round(r[key] + term[r["id"]], 2),
                    "rank_before": before[r["id"]], "rank_after": rank[r["id"]],
                    "orb_pg": round(orb[r["id"]] / r["gp"], 1), "mpg": round(minutes[r["id"]] / r["gp"], 1),
                    "term_pg": round(term[r["id"]], 2)}
        moves = sorted(rows, key=lambda r: term[r["id"]])
        result[key] = {"top_15": [row(r) for r in after[:15]], "risers": [row(r) for r in moves[::-1][:10]],
                       "fallers": [row(r) for r in moves[:10]],
                       "watch": [row(r) for r in rows if any(n in r["name"] for n in ("Dončić", "Gilgeous", "Edwards", "Maxey", "Curry", "Diabaté", "Kessler"))]}
    (OUT / "ranking.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
