"""Made-up seasons for #52, with real rotations (README, *Simulation*).

A dataset has what the estimator reads from real games: per game, cells (the offensive team, its five,
the defending five, units, the five's offensive rebounds) and each player's counts (units on offence and
his offensive rebounds, units on defence and his defensive rebounds). It also has the truth, computed from
the probabilities with no draws, and for the checks in run.py each cell's expected boards and each
player's abilities and expected measured excess.
"""

import math
from collections import defaultdict

POSITIONS = ("PG", "SG", "SF", "PF", "C")
BIGS = ("PF", "C")
TEAMS = 30
SEASONS = ((1, 82), (2, 22))  # (season, rounds); every team plays once a round: 1,230 and 330 games
ABSENT = 0.08  # each player misses a game with this chance
DEFENCE = 0.3  # the offence's chance falls by this much per unit of the defending five's excess
TEAM_DRB = 0.1  # share of defensive rebounds that go to the team, not a player

# Offensive and defensive rebounding abilities, per unit with him on the floor (uniform ranges).
ORB = {"PG": (0.010, 0.025), "SG": (0.012, 0.028), "SF": (0.020, 0.045), "PF": (0.035, 0.070), "C": (0.090, 0.170)}
DRB = {"PG": (0.08, 0.12), "SG": (0.09, 0.13), "SF": (0.11, 0.15), "PF": (0.15, 0.21), "C": (0.20, 0.28)}
TWO_BIGS_PF = (0.070, 0.110)  # the starting PF of a third of the teams
BACKUP_C, STRONG_BACKUP_C = (0.060, 0.100), (0.110, 0.150)
DEEP = (("dG", "SG"), ("dF", "SF"), ("dC", "C"))  # deep bench: who covers which slots
COVERS = {"dG": ("PG", "SG"), "dF": ("SF", "PF"), "dC": ("C",)}

# Worlds (README, *Worlds*): who takes from whom, and the share of his excess that's really extra.
WORLDS = {
    "s0": ("everyone", 0.0, False), "s0 strong": ("everyone", 0.0, True),
    "s0.5": ("everyone", 0.5, False), "s0.5 strong": ("everyone", 0.5, True),
    "s1": ("everyone", 1.0, False), "s1 strong": ("everyone", 1.0, True),
    "only the star takes": ("star", 0.5, False),
    "bigs take, the rest don't": ("bigs", 0.5, False),
    "bigs take only from bigs": ("bigs from bigs", 0.5, False),
}
ONE_S = ("s0", "s0 strong", "s0.5", "s0.5 strong", "s1", "s1 strong")


def poisson(rng, mean):
    limit, k, product = math.exp(-mean), 0, rng.random()
    while product > limit:
        k += 1
        product *= rng.random()
    return k


def league(rng, strong_backup):
    """{player: (team, position, orb ability, drb ability)}, 13 players a team: 5 starters ("s"), 5 bench
    ("b") and 3 deep bench."""
    players = {}
    for t in range(TEAMS):
        for pos in POSITIONS:
            for role in ("s", "b"):
                orb = ORB[pos]
                if pos == "PF" and role == "s" and t % 3 == 0:
                    orb = TWO_BIGS_PF
                if pos == "C" and role == "b":
                    orb = STRONG_BACKUP_C if strong_backup else BACKUP_C
                players[f"t{t:02d}{role}{pos}"] = (t, pos, rng.uniform(*orb), rng.uniform(*DRB[pos]))
        for slot, pos in DEEP:
            orb = BACKUP_C if pos == "C" else ORB[pos]
            players[f"t{t:02d}{slot}"] = (t, pos, rng.uniform(*orb), rng.uniform(*DRB[pos]))
    return players


def rotation(rng, t, absent):
    """The five on the floor in each of the 48 minutes. Each slot's starter opens each half and closes it;
    his bench player plays the middle, from a minute between 8 and 10 to one between 15 and 17 of the half,
    drawn per slot, so the changes are staggered. An absent player's slot is filled by the bench player
    moving up and a deep-bench player covering; if no one can cover, the starter plays after all."""
    deep = [d for d, _ in DEEP if f"t{t:02d}{d}" not in absent]
    slots = []
    for pos in POSITIONS:
        pair = [p for p in (f"t{t:02d}s{pos}", f"t{t:02d}b{pos}") if p not in absent]
        while len(pair) < 2:
            cover = next((d for d in deep if pos in COVERS[d]), None)
            if cover is None:
                pair.append(pair[0] if pair else f"t{t:02d}s{pos}")
                continue
            deep.remove(cover)
            pair.append(f"t{t:02d}{cover}")
        slots.append(pair)
    cuts = [[(rng.randint(8, 10), rng.randint(15, 17)) for _ in range(2)] for _ in POSITIONS]
    minutes = []
    for minute in range(48):
        half, at = divmod(minute, 24)
        minutes.append(tuple(sorted(bench if cuts[k][half][0] <= at < cuts[k][half][1] else starter
                                    for k, (starter, bench) in enumerate(slots))))
    return minutes


def rates(world, five, ability, e, is_big, star):
    """Each player's chance of the offensive rebound on a miss with this five on the floor, in five's order.
    A taker shifts his teammates' rates by -(1 - s)(ability - e) in total, spread in proportion to the
    abilities of those he takes from; every rate stays within [0, 1]."""
    who, s, _ = WORLDS[world]
    q = [ability[p] for p in five]
    for k, p in enumerate(five):
        if who == "star" and p != star or who in ("bigs", "bigs from bigs") and not is_big[p]:
            continue
        targets = [j for j in range(5) if j != k and (who != "bigs from bigs" or is_big[five[j]])]
        total = sum(ability[five[j]] for j in targets)
        if not total:
            continue
        shift = (1 - s) * (ability[p] - e)
        for j in targets:
            q[j] -= shift * ability[five[j]] / total
    return [min(max(v, 0.0), 1.0) for v in q]


AVERAGE = "average"  # the average player of the truth: rate e, not a big, not a star, takes nothing


def dataset(rng, world):
    """One made-up dataset: {"games", "big", "truth"}."""
    _, _, strong = WORLDS[world]
    players = league(rng, strong)
    team_of = {p: v[0] for p, v in players.items()}
    is_big = {p: v[1] in BIGS for p, v in players.items()}
    is_big[AVERAGE] = False
    ability = {p: v[2] for p, v in players.items()}
    drb = {p: v[3] for p, v in players.items()}
    star = {t: max((p for p in players if team_of[p] == t), key=ability.get) for t in range(TEAMS)}

    # Who plays which minutes first, so e and the defensive average are the league's, minute-weighted.
    schedule = []
    for season, rounds in SEASONS:
        for r in range(rounds):
            order = list(range(TEAMS))
            rng.shuffle(order)
            for k, (a, b) in enumerate(zip(order[::2], order[1::2])):
                absent = {p for p in players if team_of[p] in (a, b) and rng.random() < ABSENT}
                schedule.append((f"{season}{r:03d}{k:02d}", season, a, b, rotation(rng, a, absent),
                                 rotation(rng, b, absent)))
    on_floor = defaultdict(int)
    for *_, mins_a, mins_b in schedule:
        for five in mins_a + mins_b:
            for p in five:
                on_floor[p] += 1
    e = sum(ability[p] * n for p, n in on_floor.items()) / sum(on_floor.values())
    d_avg = sum(drb[p] * n for p, n in on_floor.items()) / sum(on_floor.values())
    ability[AVERAGE] = e

    cache = {}

    def team_rates(five, t):
        if five not in cache:
            q = rates(world, five, ability, e, is_big, star[t])
            # The truth: the team's expected boards with him, against an average player in his place.
            gains = []
            for k in range(5):
                swapped = five[:k] + (AVERAGE,) + five[k + 1:]
                gains.append(sum(q) - sum(rates(world, swapped, ability, e, is_big, star[t])))
            cache[five] = (q, gains)
        return cache[five]

    games = []
    expected = defaultdict(lambda: [0.0, 0.0, 0.0])  # player: [chances, measured rate x chances, gain x chances]
    for game_id, season, a, b, mins_a, mins_b in schedule:
        cells = defaultdict(lambda: [0, 0, 0.0])  # units, boards, expected boards
        counts = defaultdict(lambda: [0, 0, 0, 0])  # player: units on offence, orbs, units on defence, drbs
        for minute in range(48):
            for t, five, defenders in ((a, mins_a[minute], mins_b[minute]), (b, mins_b[minute], mins_a[minute])):
                q, gains = team_rates(five, t)
                total = sum(q)
                after = max(total - DEFENCE * sum(drb[p] - d_avg for p in defenders), 0.0)
                scale = min(after, 1.0) / total if total else 0.0
                q = [v * scale for v in q]
                for k, p in enumerate(five):
                    expected[p][0] += 1
                    expected[p][1] += q[k]
                    expected[p][2] += gains[k]
                n = poisson(rng, 1.0)
                if not n:
                    continue
                cell = cells[(t, five, defenders)]
                cell[0] += n
                cell[2] += n * sum(q)
                d_total = sum(drb[p] for p in defenders)
                for p in five:
                    counts[p][0] += n
                for p in defenders:
                    counts[p][2] += n
                for _ in range(n):
                    draw = rng.random()
                    for k, p in enumerate(five):
                        if draw < q[k]:
                            counts[p][1] += 1
                            cell[1] += 1
                            break
                        draw -= q[k]
                    else:
                        if rng.random() >= TEAM_DRB:
                            draw = rng.random() * d_total
                            for p in defenders:
                                if draw < drb[p]:
                                    counts[p][3] += 1
                                    break
                                draw -= drb[p]
        games.append({"id": game_id, "season": season,
                      "cells": [(t, five, defenders, n, y, expected_boards)
                                for (t, five, defenders), (n, y, expected_boards) in cells.items()],
                      "counts": {p: tuple(c) for p, c in counts.items()}})
    measured_e = sum(v[1] for v in expected.values()) / sum(v[0] for v in expected.values())
    truth = {}
    for name, keep in (("all", lambda p: True), ("bigs", lambda p: is_big[p]), ("rest", lambda p: not is_big[p])):
        num = den = 0.0
        for p, (w, rate_sum, gain_sum) in expected.items():
            if keep(p):
                x, g = rate_sum / w - measured_e, gain_sum / w
                num += w * g * x
                den += w * x * x
        truth[name] = num / den
    big = {(season, p) for season, _ in SEASONS for p in players if is_big[p]}
    players_out = {p: {"ability": ability[p], "drb": drb[p], "x": rate_sum / w - measured_e}
                   for p, (w, rate_sum, _) in expected.items() if p != AVERAGE}
    return {"games": games, "big": big, "truth": truth, "team": {p: team_of[p] for p in players}, "e": e,
            "players": players_out}
