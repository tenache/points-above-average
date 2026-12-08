"""Made-up games with a known answer, to test the possession reader (#43).

Each possession's points depend on how it started (TRUE below). The games are written as
the same events the page reader makes, with the awkward cases in them: and-ones, a missed
first free throw with a team rebound, offensive rebounds, technical free throws (one missed and
written as the defense's rebound), away-from-play and clear-path free throws, and periods
that end mid-possession. possessions() has to give back the generator's own possessions.

python -m research.turnovers.simulate
"""

import json
import random
from pathlib import Path

from research.turnovers.possessions import counted, possessions

TRUE = {"steal": 1.30, "dead": 1.10, "drb": 1.15, "score": 1.10}  # points per possession
OUT = Path(__file__).parent / "out"


def _play(rng, start):
    """Events for one possession (without period and clock), its points, and how it ended."""
    scale = TRUE.get(start, 1.1) / 1.1
    events, points = [], 0
    while True:
        roll = rng.random()
        if roll < 0.13:
            return events + [("to", rng.random() < 0.55)], points, "to"
        if roll < 0.13 + 0.12:  # a two-shot foul; sometimes the first one misses with a team rebound
            first = rng.random() < 0.78
            events += [("ft", (first, 1, 2, ""))]
            if not first:
                events += [("formality", None)]
            second = rng.random() < 0.78
            events += [("ft", (second, 2, 2, ""))]
            points += first + second
            if second:
                return events, points, "score"
        else:
            value = 3 if rng.random() < 0.4 else 2
            made = rng.random() < min(0.95, (0.36 if value == 3 else 0.55) * scale)
            events += [("fg", value if made else 0)]
            points += value * made
            if made:
                if rng.random() < 0.06:  # and-one at the same time on the clock
                    extra = rng.random() < 0.75
                    events += [("ft", (extra, 1, 1, ""))]
                    points += extra
                    if not extra:
                        if rng.random() < 0.25:
                            events += [("orb", None)]
                            continue
                        return events, points, "miss"
                return events, points, "score"
        if rng.random() < 0.26:
            events += [("orb", None)]
            continue
        return events, points, "miss"


def game(rng):
    """Events, the true possessions (team, start, period, seconds left, points) of one game, its
    true plays (#45: an offensive rebound, not the free-throw formality, starts a new play), and
    whether each offensive rebound that starts a play is a player's (True) or the team's (#48)."""
    other = {"away": "home", "home": "away"}
    events, truth, plays_truth, orbs = [], [], [], []

    def add(points):
        truth[-1] = truth[-1][:4] + (truth[-1][4] + points,)
        plays_truth[-1] = plays_truth[-1][:4] + (plays_truth[-1][4] + points,)
    for period in range(1, 5):
        left, team, start, bonus = 720.0, rng.choice(["away", "home"]), "period", 0
        while left > 0:
            plays, points, end = _play(rng, start)
            truth.append((team, start, period, left, bonus))
            plays_truth.append((team, start, period, left, bonus))
            bonus = 0
            for index, (kind, detail) in enumerate(plays):
                if kind == "formality":  # the page writes it as either team's rebound
                    events.append((period, left, other[team], "drb", None) if rng.random() < 0.3
                                  else (period, left, team, "orb", False))
                    continue
                if kind == "orb":  # one in ten is the team's (off a defender); no draw, so the games stay the same
                    detail = len(events) % 10 != 0
                left = max(0.0, left - (0 if kind == "ft" else rng.uniform(2, 9)))
                events.append((period, left, team, kind, detail))
                if kind == "orb":
                    plays_truth.append((team, "orb", period, left, 0))
                    orbs.append(detail)
                add(detail if kind == "fg" else detail[0] if kind == "ft" else 0)
                # Extras only after a miss mid-possession: after a make or the last play, they would be
                # ambiguous on a real page too (an and-one, or the next possession).
                # Not right before an offensive rebound either: after a missed technical or clear-path
                # free throw, that rebound would read as the free throw's formality.
                roll = (rng.random() if index < len(plays) - 1 and kind == "fg" and not detail
                        and plays[index + 1][0] != "orb" else 1)
                if roll < 0.01:  # a technical free throw for the defense: not this possession's
                    events.append((period, left, other[team], "ft", (True, 1, 1, "technical")))
                elif roll < 0.015:  # the offense misses a technical, written as the defense's rebound
                    events += [(period, left, team, "ft", (False, 1, 1, "technical")),
                               (period, left, other[team], "drb", None)]
                elif roll < 0.02:  # an away-from-play free throw for the defense: no one's possession
                    events.append((period, left, other[team], "ft", (rng.random() < 0.8, 1, 1, "")))
                elif roll < 0.023:  # clear path: the offense scores and keeps the ball
                    made = rng.random() < 0.8
                    events.append((period, left, team, "ft", (made, 1, 1, "clear path")))
                    add(made)
            if left <= 0:
                break
            if end == "miss":
                left -= 1
                if left <= 0:
                    break
                events.append((period, left, other[team], "drb", None))
                start = "drb"
            elif end == "to":
                start = "steal" if plays[-1][1] else "dead"
            else:
                start = "score"
                if rng.random() < 0.02:  # a flagrant on the inbound: the new offense shoots and keeps the ball
                    bonus = rng.random() < 0.8
                    events.append((period, left, other[team], "ft", (bonus, 1, 1, "flagrant")))
            team = other[team]
    return events, truth, plays_truth, orbs


def run(games=3000, seed=1, plays=False):
    rng = random.Random(seed)
    found, true = {}, {}
    exact = orbs_exact = 0
    for _ in range(games):
        events, truth, plays_truth, orbs = game(rng)
        truth = plays_truth if plays else truth
        where = []
        got = possessions(events, plays=plays, where=where)
        exact += [p for p in got if counted(p)] == [t for t in truth if counted(t)]
        # Offensive rebounds that start a play, player's or team's, in order (#48).
        orbs_exact += [e[4] for e, i in where if e[3] == "orb" and i is not None] == (orbs if plays else [])
        for source, store in ((got, found), (truth, true)):
            for p in source:
                if counted(p):
                    n, pts = store.get(p[1], (0, 0))
                    store[p[1]] = (n + 1, pts + p[4])
    result = {"games": games, "games_read_exactly": exact, "offensive_rebounds_read_exactly": orbs_exact,
              "points_per_possession": {k: {"true": round(true[k][1] / true[k][0], 4),
                                             "found": round(found[k][1] / found[k][0], 4),
                                             "possessions": found[k][0]} for k in sorted(true)}}
    OUT.mkdir(exist_ok=True)
    (OUT / ("simulation_plays.json" if plays else "simulation.json")).write_text(json.dumps(result, indent=1))
    return result


if __name__ == "__main__":
    print(json.dumps(run(), indent=1))
