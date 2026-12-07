"""Team games, who was missing from them, and per-game player values, for #37."""

import datetime
from collections import Counter, defaultdict

import numpy as np

from paa import stats

FOLDS = 5
MIN_GAMES = 10  # games for a team in a season, to be tracked there
MIN_ATT = 6.0  # attempts per game for that team
SEED = 37
INSIDE = ("rim", "short")

# Per-game values: attempts, PAA, what his passes earned (a), what his passers took from his makes (c),
# and NET = a − c split into rim and short twos (net_in) and long twos and threes (net_out).
VALUES = ("att", "paa", "a", "c", "net", "net_in", "net_out")


def credit(g, shares):
    """{player: [a_in, a_out, c_in, c_out]} for one game, at today's f, as stats.assist_credit counts it."""
    out = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
    for shot in g.get("shots", ()):
        shooter, value, made, distance, _, passer = shot.split("|")
        z = stats.zone(value, distance)
        if made != "1" or not passer or z is None:
            continue
        points = shares[z]["f"] * int(value)
        k = 0 if z in INSIDE else 1
        out[passer][k] += points
        out[shooter][2 + k] += points
    return out


def day(gid):
    return datetime.date(int(gid[:4]), int(gid[4:6]), int(gid[6:8]))


def build(by, shares):
    """(player games, team games), each a dict of numpy arrays.

    Player games: season, gid, fold, pid, team and the VALUES columns.
    Team games: season, gid, fold, team, opp, home, rest and opp_rest (days off before the game, 0, 1 or
    2 for two or more), y (the team's PAA in the game), game_no (its nth game of the season) and
    games (its games that season). PAA uses each season's league average; a game's fold is drawn once,
    at random, so both teams' rows share it."""
    ids = sorted(g["id"] for games in by.values() for g in games)
    rng = np.random.default_rng(SEED)
    fold_of = dict(zip(ids, rng.permutation(np.arange(len(ids)) % FOLDS).tolist()))
    pg, tg = defaultdict(list), defaultdict(list)
    for s in sorted(by):
        games = sorted(by[s], key=lambda g: g["id"])
        league = stats.points_per_attempt(games)
        last, count = {}, defaultdict(int)
        for g in games:
            today = day(g["id"])
            got = credit(g, shares)
            y = {g["away"]: 0.0, g["home"]: 0.0}
            for pid, p in g["players"].items():
                paa = p["pts"] - league * p["att"]
                y[p["team"]] += paa
                a_in, a_out, c_in, c_out = got.get(pid, (0.0, 0.0, 0.0, 0.0))
                row = {"season": s, "gid": g["id"], "fold": fold_of[g["id"]], "pid": pid, "team": p["team"],
                       "att": p["att"], "paa": paa, "a": a_in + a_out, "c": c_in + c_out,
                       "net": a_in + a_out - c_in - c_out, "net_in": a_in - c_in, "net_out": a_out - c_out}
                for k, v in row.items():
                    pg[k].append(v)
            rest = {}
            for t in (g["away"], g["home"]):
                rest[t] = min((today - last[t]).days - 1, 2) if t in last else 2
                last[t] = today
                count[t] += 1
            for t, o in ((g["away"], g["home"]), (g["home"], g["away"])):
                row = {"season": s, "gid": g["id"], "fold": fold_of[g["id"]], "team": t, "opp": o,
                       "home": t == g["home"], "rest": rest[t], "opp_rest": rest[o], "y": y[t],
                       "game_no": count[t]}
                for k, v in row.items():
                    tg[k].append(v)
    n = Counter(zip(tg["season"], tg["team"]))
    tg["games"] = [n[k] for k in zip(tg["season"], tg["team"])]
    pg = {k: np.array(v) for k, v in pg.items()}
    tg = {k: np.array(v) for k, v in tg.items()}
    return pg, tg


def roster(pg, tg, min_games=MIN_GAMES, min_att=MIN_ATT):
    """Tracked players and their absences.

    A player is tracked for a team and season with at least min_games games for it and min_att attempts
    per game there. He is absent from every game of that team, that season, he doesn't play for it in:
    injury, rest, before he joined or after he left.

    Returns (ps, ps_index, pairs): ps lists the tracked player-seasons as (season, pid) (one entry
    even when he's tracked for two teams), ps_index maps them to a row, and pairs is an (n, 2) array of
    (team-game row, player-season row), one per absence."""
    games, att = defaultdict(int), defaultdict(float)
    played = set()
    for s, gid, pid, team, a in zip(pg["season"], pg["gid"], pg["pid"], pg["team"], pg["att"]):
        games[(s, team, pid)] += 1
        att[(s, team, pid)] += a
        played.add((gid, team, pid))
    tracked = defaultdict(list)
    for key, n in games.items():
        if n >= min_games and att[key] / n >= min_att:
            tracked[key[:2]].append(key[2])
    ps = sorted({(s, pid) for (s, _), pids in tracked.items() for pid in pids})
    ps_index = {k: i for i, k in enumerate(ps)}
    pairs = [(i, ps_index[(s, pid)])
             for i, (s, gid, team) in enumerate(zip(tg["season"], tg["gid"], tg["team"]))
             for pid in tracked[(s, team)] if (gid, team, pid) not in played]
    return ps, ps_index, np.array(pairs, dtype=int).reshape(-1, 2)


def ps_of_rows(pg, ps_index):
    """Each player game's tracked player-season row, or −1."""
    return np.array([ps_index.get((s, pid), -1) for s, pid in zip(pg["season"], pg["pid"])])
