"""Would a rebounder's offensive rebounds have gone to his teammates anyway? (#48, rule B)

Each teammate is compared with himself: offensive rebounds per chance in games the rebounder plays
and in games he misses. A game is {"id", "season", "misses": {team: reboundable misses},
"opp_drb": {team: the opponent's defensive rebounds}, "opp": {team: the opponent}, "players": {pid: (team, minutes, orb)}};
players with 0 minutes are left out. simulate() makes the same records, with a known answer.

python -m research.offensive_rebounds.teammates sim    (the simulation; writes out/simulation.json)
python -m research.offensive_rebounds.teammates        (the real check; writes out/teammates.json)
python -m research.offensive_rebounds.teammates reads  (box score offensive rebounds against the play-by-play's)
"""

import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).parent / "out"
POOL = 20
MIN_MISSED = 5


def chances(game):
    """Each player's chances in one game: his minutes × his team's reboundable misses per minute."""
    team_minutes = defaultdict(float)
    for team, minutes, _ in game["players"].values():
        team_minutes[team] += minutes / 5
    return {pid: minutes * game["misses"][team] / team_minutes[team]
            for pid, (team, minutes, _) in game["players"].items()}


def expectation(games):
    """e: the league's player offensive rebounds per chance."""
    orb = sum(o for g in games for _, _, o in g["players"].values())
    return orb / sum(sum(chances(g).values()) for g in games)


def stints(games):
    """{(season, team): sorted game ids} and {(season, team, pid): (first, last) game id he played}."""
    team_games, span = defaultdict(list), {}
    for g in games:
        for team in g["misses"]:
            team_games[(g["season"], team)].append(g["id"])
        for pid, (team, _, _) in g["players"].items():
            key = (g["season"], team, pid)
            first, last = span.get(key, (g["id"], g["id"]))
            span[key] = (min(first, g["id"]), max(last, g["id"]))
    return {k: sorted(v) for k, v in team_games.items()}, span


def pool(games, e, size=POOL, min_missed=MIN_MISSED):
    """The players with the most offensive rebounds above expectation over all games, among those who
    missed at least min_missed of their team's games between their first and last game for it.
    Returns [(pid, [(season, team, with ids, without ids)])]."""
    team_games, span = stints(games)
    excess = defaultdict(float)
    for g in games:
        c = chances(g)
        for pid, (_, _, orb) in g["players"].items():
            excess[pid] += orb - e * c[pid]
    played = defaultdict(set)
    for g in games:
        for pid in g["players"]:
            played[pid].add(g["id"])
    out = []
    for pid in sorted(excess, key=lambda p: -excess[p]):
        parts = []
        for (season, team, who), (first, last) in span.items():
            if who != pid:
                continue
            ids = [i for i in team_games[(season, team)] if first <= i <= last]
            parts.append((season, team, [i for i in ids if i in played[pid]], [i for i in ids if i not in played[pid]]))
        if sum(len(p[3]) for p in parts) >= min_missed:
            out.append((pid, parts))
        if len(out) == size:
            break
    return out


def defensive_rates(games):
    """Each team's defensive rebound rate over its season: its defensive rebounds over its opponents'
    reboundable misses. The opponent guard uses these, not the game's own rate, which moves with
    the pooled player's absence."""
    sums = defaultdict(lambda: [0, 0])
    for g in games:
        for team, opponent in g["opp"].items():
            sums[(g["season"], opponent)][0] += g["opp_drb"][team]
            sums[(g["season"], opponent)][1] += g["misses"][team]
    return {k: d / m for k, (d, m) in sums.items()}


def pieces(games, e, chosen):
    """Per game, what the estimate needs: for each pooled player's stint, each teammate's chances and
    offensive rebounds, with the pooled player's own excess. Grouped by (season, team) for resampling."""
    by_id = {g["id"]: g for g in games}
    rates = defensive_rates(games)
    out = []  # one entry per (pooled player, stint): {"with": [...], "without": [...]}
    for pid, parts in chosen:
        for season, team, with_ids, without_ids in parts:
            if not without_ids:
                continue
            rows = {}
            for label, ids in (("with", with_ids), ("without", without_ids)):
                rows[label] = []
                for i in ids:
                    g = by_id[i]
                    c = chances(g)
                    mates = {k: (c[k], o) for k, (t, _, o) in g["players"].items() if t == team and k != pid}
                    own = g["players"][pid][2] - e * c[pid] if pid in g["players"] else 0.0
                    opp = (rates[(season, g["opp"][team])], 1)
                    rows[label].append((mates, own, opp))
            out.append(rows)
    return out


def estimate(parts):
    """s = 1 − taken / excess, as a ratio of sums over the pool, and the opponents' average season
    defensive rebound rate in with-games and without-games."""
    taken = excess = 0.0
    opp = {"with": [0, 0], "without": [0, 0]}
    for rows in parts:
        sums = {}
        for label in ("with", "without"):
            s = defaultdict(lambda: [0.0, 0])
            for mates, own, (drb, misses) in rows[label]:
                for k, (c, o) in mates.items():
                    s[k][0] += c
                    s[k][1] += o
                if label == "with":
                    excess += own
                opp[label][0] += drb
                opp[label][1] += misses
            sums[label] = s
        for k, (c_with, o_with) in sums["with"].items():
            c_without, o_without = sums["without"].get(k, (0.0, 0))
            if c_with and c_without:
                taken += c_with * (o_without / c_without - o_with / c_with)
    return {"s": 1 - taken / excess if excess else float("nan"), "taken": taken, "excess": excess,
            "opp_drb_with": opp["with"][0] / max(opp["with"][1], 1),
            "opp_drb_without": opp["without"][0] / max(opp["without"][1], 1)}


def interval(parts, reps=1000, seed=48):
    """95% interval for s, resampling each stint's with-games and without-games separately."""
    rng = random.Random(seed)
    draws = []
    for _ in range(reps):
        sample = [{label: [rng.choice(rows[label]) for _ in rows[label]] for label in ("with", "without")}
                  for rows in parts]
        draws.append(estimate(sample)["s"])
    draws.sort()
    return [draws[int(0.025 * reps)], draws[int(0.975 * reps) - 1]]


def decide(low, high):
    """The decision rule fixed in the README: the share s the term gets, or None (offensive rebounds stay off)."""
    if high - low <= 0.5 and low <= 1 <= high:
        return 1.0
    if low > 0:
        return min(low, 1.0)
    return None


# --- Simulation: made-up seasons where the true s is known ---------------------------------------

def simulate(rng, s_true, strong_backup, teams=30, games_per_team=82):
    """One made-up season. Each team has five positions with a starter and a backup; the starter plays
    a random 30–38 of 48 minutes, so teammates share only part of their minutes. Position 4's starter
    is the star rebounder; he misses some games and his backup then plays all 48. While the star is on
    the floor his teammates' offensive rebound chances shrink so that a share 1 − s_true of his
    expected excess comes out of theirs. Returns (games, {star: the boards his teammates expected to
    lose to him})."""
    rates = {}
    rosters = {}
    for t in range(teams):
        roster = []
        for pos in range(5):
            for role in ("starter", "backup"):
                pid = f"t{t}p{pos}{role[0]}"
                base = [0.025, 0.03, 0.045, 0.07, 0.09][pos] * rng.uniform(0.7, 1.3)
                if pos == 4 and role == "starter":
                    base = rng.uniform(0.13, 0.19)
                if pos == 4 and role == "backup" and strong_backup:
                    base = rng.uniform(0.11, 0.15)
                rates[pid] = base
                roster.append((pos, role, pid))
        rosters[t] = roster
    star = {t: f"t{t}p4s" for t in range(teams)}
    missing = {t: set(rng.sample(range(games_per_team), rng.randint(5, 15))) for t in range(teams)}
    games, taken = [], defaultdict(float)
    for n in range(games_per_team):
        order = list(range(teams))
        rng.shuffle(order)
        for a, b in zip(order[::2], order[1::2]):
            record = {"id": f"g{n:03d}-{a:02d}-{b:02d}", "season": 0, "misses": {}, "opp_drb": {}, "opp": {a: b, b: a},
                      "players": {}}
            for t in (a, b):
                star_out = n in missing[t]
                starter_minutes = {pos: set(rng.sample(range(48), rng.randint(30, 38))) for pos in range(5)}
                if star_out:
                    starter_minutes[4] = set()
                minutes, orbs, misses = defaultdict(int), defaultdict(int), 0
                for minute in range(48):
                    floor = [f"t{t}p{pos}{'s' if minute in starter_minutes[pos] else 'b'}" for pos in range(5)]
                    for pid in floor:
                        minutes[pid] += 1
                    q = {pid: rates[pid] for pid in floor}
                    if star[t] in floor:
                        others = sum(r for pid, r in q.items() if pid != star[t])
                        take = (1 - s_true) * max(rates[star[t]] - 0.05, 0)
                        lam = max(1 - take / others, 0)
                        q = {pid: (r if pid == star[t] else r * lam) for pid, r in q.items()}
                    for _ in range(_poisson(rng, 1.0)):
                        misses += 1
                        taken[star[t]] += sum(rates[pid] - q[pid] for pid in floor)
                        draw = rng.random()
                        for pid in floor:
                            if draw < q[pid]:
                                orbs[pid] += 1
                                break
                            draw -= q[pid]
                record["misses"][t] = misses
                record["opp_drb"][t] = round(misses * 0.7)
                for pid, m in minutes.items():
                    record["players"][pid] = (t, m, orbs[pid])
            games.append(record)
    return games, dict(taken)


def _poisson(rng, mean):
    import math
    limit, k, p = math.exp(-mean), 0, rng.random()
    while p > limit:
        k += 1
        p *= rng.random()
    return k


def run_simulation(seasons=50, reps=1000):
    """Each scenario, several made-up seasons: the mean estimate has to be within 0.05 of the true s
    and the 95% interval has to cover it in at least 90% of them (fixed in the README)."""
    rng = random.Random(4848)
    out = {}
    for name, s_true, strong in (("s=1, strong backup", 1.0, True), ("s=1", 1.0, False),
                                 ("s=0.5", 0.5, False), ("s=0.5, strong backup", 0.5, True), ("s=0", 0.0, False)):
        rows = []
        for _ in range(seasons):
            games, taken = simulate(rng, s_true, strong)
            e = expectation(games)
            chosen = pool(games, e)
            parts = pieces(games, e, chosen)
            est = estimate(parts)
            low, high = interval(parts, reps=reps, seed=rng.randrange(10**9))
            # The true s over the pool: what teammates were designed to lose, over the pool's excess.
            truth = 1 - sum(taken.get(pid, 0) for pid, _ in chosen) / est["excess"]
            rows.append({"truth": truth, "s": est["s"], "low": low, "high": high,
                         "stars_in_pool": sum(pid.endswith("p4s") for pid, _ in chosen)})
        mean = sum(r["s"] for r in rows) / len(rows)
        mean_truth = sum(r["truth"] for r in rows) / len(rows)
        covered = sum(r["low"] <= r["truth"] <= r["high"] for r in rows) / len(rows)
        out[name] = {"mean_estimate": round(mean, 3), "mean_truth": round(mean_truth, 3),
                     "covered": covered, "mean_width": round(sum(r["high"] - r["low"] for r in rows) / len(rows), 3),
                     "passes": abs(mean - mean_truth) <= 0.05 and covered >= 0.9, "seasons": rows}
        print(name, {k: v for k, v in out[name].items() if k != "seasons"}, flush=True)
    return out


# --- The real games -------------------------------------------------------------------------------

def read_game(game_id, pbp_html, box_html):
    """One real game as a record: minutes and offensive rebounds from the box score, reboundable
    misses from the play-by-play (offensive rebounds that start a play, plus the other team's
    defensive rebounds)."""
    from bs4 import BeautifulSoup

    from research.turnovers.possessions import events, possessions
    from research.turnovers.turnovers import season

    found, _ = events(pbp_html)
    where = []
    possessions(found, plays=True, where=where)
    orb = {"away": 0, "home": 0}
    drb = {"away": 0, "home": 0}
    for (_, _, team, kind, _), index in where:
        if kind == "orb" and index is not None:
            orb[team] += 1
    for _, _, team, kind, _ in found:
        if kind == "drb":
            drb[team] += 1
    other = {"away": "home", "home": "away"}
    soup = BeautifulSoup(box_html, "html.parser")
    tables = [t for t in soup.find_all("table") if (t.get("id") or "").endswith("-game-basic")]
    if len(tables) != 2:
        raise ValueError(f"{game_id}: {len(tables)} box score tables")
    record = {"id": game_id, "season": season(game_id), "misses": {}, "opp_drb": {}, "opp": {}, "players": {}}
    abbr = [t["id"].split("-")[1] for t in tables]
    for side, table, opponent in zip(("away", "home"), tables, reversed(abbr)):
        team = table["id"].split("-")[1]
        record["opp"][team] = opponent
        record["misses"][team] = orb[side] + drb[other[side]]
        record["opp_drb"][team] = drb[other[side]]
        for row in table.select("tbody tr"):
            link = row.find("th", attrs={"data-stat": "player"})
            mp = row.find(attrs={"data-stat": "mp"})
            if link is None or link.find("a") is None or mp is None or not (mp.get("csk") or "").isdigit():
                continue  # the Reserves header, or a player who didn't play
            seconds = int(mp["csk"])
            if seconds == 0:
                continue
            pid = link.find("a")["href"].rsplit("/", 1)[1].removesuffix(".html")
            orb_cell = row.find(attrs={"data-stat": "orb"})
            record["players"][pid] = (team, seconds / 60, int(orb_cell.get_text(strip=True) or 0))
    return record


def load_games():
    games, missing = [], []
    for page in sorted((ROOT / "cache").glob("boxscores_pbp_*.html")):
        game_id = page.stem.rsplit("_", 1)[1]
        box = ROOT / "cache" / f"boxscores_{game_id}.html"
        if not box.exists():
            missing.append(game_id)
            continue
        games.append(read_game(game_id, page.read_text(encoding="utf-8"), box.read_text(encoding="utf-8")))
    if missing:
        raise SystemExit(f"{len(missing)} games have no box score yet, e.g. {missing[0]}: run fetch_boxscores first")
    return games


def check_reads():
    """Each player's offensive rebounds in the box score against the play-by-play's, and each team's
    minutes, over every cached game."""
    from research.offensive_rebounds.orb import read

    n = differ = 0
    minutes = []
    for page in sorted((ROOT / "cache").glob("boxscores_pbp_*.html")):
        game_id = page.stem.rsplit("_", 1)[1]
        pbp = page.read_text(encoding="utf-8")
        record = read_game(game_id, pbp, (ROOT / "cache" / f"boxscores_{game_id}.html").read_text(encoding="utf-8"))
        _, _, by_player = read(pbp)
        box = {pid: o for pid, (_, _, o) in record["players"].items() if o}
        differ += box != {pid: o for pid, o in by_player.items() if o}
        minutes += [sum(m for t, m, _ in record["players"].values() if t == team) for team in record["misses"]]
        n += 1
    return {"games": n, "games_where_offensive_rebounds_differ": differ,
            "team_minutes": [round(min(minutes)), round(max(minutes))]}


def run_real():
    games = load_games()
    e = expectation(games)
    chosen = pool(games, e)
    parts = pieces(games, e, chosen)
    est = estimate(parts)
    low, high = interval(parts)
    result = {"games": len(games), "e": e, "pool": [
        {"id": pid, "games_missed": sum(len(p[3]) for p in parts_), "games_played": sum(len(p[2]) for p in parts_)}
        for pid, parts_ in chosen], **est, "interval": [low, high]}
    gap = est["opp_drb_without"] - est["opp_drb_with"]
    result["opponent_gap"] = gap
    result["opponent_adjustment_needed"] = abs(gap) > 0.01
    # None means "offensive rebounds stay off", so a firing guard gets its own mark
    result["decision"] = "adjust first" if result["opponent_adjustment_needed"] else decide(low, high)
    return result


if __name__ == "__main__" and sys.argv[1:] == ["reads"]:
    print(json.dumps(check_reads()))
elif __name__ == "__main__" and sys.argv[1:] == ["sim"]:
    OUT.mkdir(exist_ok=True)
    result = run_simulation()
    (OUT / "simulation.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
elif __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    result = run_real()
    (OUT / "teammates.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "pool"}, indent=1))
