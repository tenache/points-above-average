"""Made-up games with a known answer, to test the possession reader (#43).

Each possession's points depend on how it started (TRUE below). The games are written as
the same events the page reader makes, with the awkward cases in them: and-ones, a missed
first free throw with a team rebound, offensive rebounds, technical free throws, and periods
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
            events += [("ft", (first, 1, 2, False))]
            if not first:
                events += [("formality", None)]
            second = rng.random() < 0.78
            events += [("ft", (second, 2, 2, False))]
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
                    events += [("ft", (extra, 1, 1, False))]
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
    """Events and the true possessions (team, start, period, seconds left, points) of one game."""
    other = {"away": "home", "home": "away"}
    events, truth = [], []
    for period in range(1, 5):
        left, team, start = 720.0, rng.choice(["away", "home"]), "period"
        while left > 0:
            plays, points, end = _play(rng, start)
            truth.append((team, start, period, left, points))
            for kind, detail in plays:
                if kind == "formality":  # the page writes it as either team's rebound
                    events.append((period, left, other[team], "drb", None) if rng.random() < 0.3
                                  else (period, left, team, "orb", None))
                    continue
                left = max(0.0, left - (0 if kind == "ft" else rng.uniform(2, 9)))
                events.append((period, left, team, kind, detail))
                if rng.random() < 0.01:  # a technical free throw for the defense: not this possession's
                    events.append((period, left, other[team], "ft", (True, 1, 1, True)))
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
            team = other[team]
    return events, truth


def run(games=3000, seed=1):
    rng = random.Random(seed)
    found, true = {}, {}
    exact = 0
    for _ in range(games):
        events, truth = game(rng)
        got = possessions(events)
        exact += [p for p in got if counted(p)] == [t for t in truth if counted(t)]
        for source, store in ((got, found), (truth, true)):
            for p in source:
                if counted(p):
                    n, pts = store.get(p[1], (0, 0))
                    store[p[1]] = (n + 1, pts + p[4])
    result = {"games": games, "games_read_exactly": exact,
              "points_per_possession": {k: {"true": round(true[k][1] / true[k][0], 4),
                                             "found": round(found[k][1] / found[k][0], 4),
                                             "possessions": found[k][0]} for k in sorted(true)}}
    OUT.mkdir(exist_ok=True)
    (OUT / "simulation.json").write_text(json.dumps(result, indent=1))
    return result


if __name__ == "__main__":
    print(json.dumps(run(), indent=1))
