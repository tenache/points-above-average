"""Per-player, per-game shot counts at the rim and on short twos, with each game's offset (#34)."""

from collections import defaultdict

import numpy as np
from scipy.special import logit

from paa import stats

PBP_ZONES = ("rim", "short")
MIN_SHOTS = 300  # a player's shots in the zone over all saved seasons, to get his own estimate


def season_of(gid):
    return int(gid[:4]) + (int(gid[4:6]) >= 7)


def counts(by):
    """{zone: {player: {"gid", "n", "a", "u", "opp", "home", "season"}}}, one entry per game with a shot
    there. by: {season end year: games}, as research.trades.trades.load() gives."""
    out = {z: defaultdict(lambda: {k: [] for k in ("gid", "n", "a", "u", "opp", "home", "season")}) for z in PBP_ZONES}
    for end, games in by.items():
        for g in games:
            team_of = {pid: p["team"] for pid, p in g["players"].items()}
            tally = defaultdict(lambda: [0, 0, 0])
            for shot in g["shots"]:
                shooter, value, made, distance, _, passer = shot.split("|")
                z = stats.zone(value, distance)
                if z not in PBP_ZONES or shooter not in team_of:
                    continue
                t = tally[(shooter, z)]
                t[0] += 1
                if made == "1":
                    t[1 if passer else 2] += 1
            for (pid, z), (n, a, u) in tally.items():
                team = team_of[pid]
                r = out[z][pid]
                r["gid"].append(g["id"])
                r["n"].append(n)
                r["a"].append(a)
                r["u"].append(u)
                r["opp"].append(g["home"] if team == g["away"] else g["away"])
                r["home"].append(team == g["home"])
                r["season"].append(end)
    return out


def offsets(by, zone_counts):
    """Each game's c_g on the logit scale: the opponent's FG% allowed in the zone that season, leaving
    this game out, against the league's, plus half the league's home-minus-away gap (minus half away).
    Adds "c" to every player's entry, in place, and returns the home gap per zone."""
    gaps = {}
    for z, players in zone_counts.items():
        allowed = defaultdict(lambda: [0, 0])  # (season, defence) -> [made, shots]
        game = defaultdict(lambda: [0, 0])  # (gid, defence) -> [made, shots]
        league = defaultdict(lambda: [0, 0])
        side = {True: [0, 0], False: [0, 0]}
        for r in players.values():
            for gid, n, a, u, opp, home, s in zip(r["gid"], r["n"], r["a"], r["u"], r["opp"], r["home"], r["season"]):
                for d in (allowed[(s, opp)], game[(gid, opp)], league[s], side[home]):
                    d[0] += a + u
                    d[1] += n
        gap = logit(side[True][0] / side[True][1]) - logit(side[False][0] / side[False][1])
        gaps[z] = float(gap)
        for r in players.values():
            c = []
            for gid, opp, home, s in zip(r["gid"], r["opp"], r["home"], r["season"]):
                m, n = allowed[(s, opp)]
                gm, gn = game[(gid, opp)]
                lm, ln = league[s]
                c.append(logit((m - gm) / (n - gn)) - logit(lm / ln) + (gap / 2 if home else -gap / 2))
            r["c"] = c
    return gaps


def eligible(zone_counts, min_shots=MIN_SHOTS):
    return {z: {pid: r for pid, r in players.items() if sum(r["n"]) >= min_shots}
            for z, players in zone_counts.items()}


def arrays(r, idx=None):
    idx = np.arange(len(r["n"])) if idx is None else idx
    return tuple(np.asarray(r[k])[idx] for k in ("n", "a", "u", "c") if k in r)
