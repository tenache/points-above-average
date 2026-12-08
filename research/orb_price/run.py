"""#52's runs, from the repo root:

python -m research.orb_price.run pilot   (README, *Pilot first*: the one-s test's width; writes out/pilot.json)
python -m research.orb_price.run s1      (a check seen on the way: s against the truth in the s = 1 world, with and
                                          without the opponent term; writes out/s1.json)
python -m research.orb_price.run checks  (wK's checks in review: the estimator's own target, and the opponent term
                                          with the defenders' true abilities; writes out/checks.json)
"""

import json
import random
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

from research.orb_price import estimate, sim

OUT = Path(__file__).parent / "out"
PILOT_WORLD, PILOT_DATASETS, SIM_REPS = "s0.5", 10, 200
WIDEST = 0.36  # the widest interval that can pass ±0.3 in 80% of datasets (README)


def pilot(seed=5252):
    rng, nrng = random.Random(seed), np.random.default_rng(seed)
    rows = []
    for k in range(PILOT_DATASETS):
        start = time.perf_counter()
        made = sim.dataset(rng, PILOT_WORLD)
        built = time.perf_counter()
        data = estimate.Data(made["games"], made["big"])
        whole, parts = estimate.fit(data), estimate.fit(data, split=True)
        boots = estimate.bootstrap(data, SIM_REPS, nrng, split=True)
        gap = np.percentile(boots[:, 0] - boots[:, 1], [2.5, 97.5])
        # Not pre-registered, reported for comparison: the same without the opponent term (see README).
        bare = estimate.fit(data, opponent=False)
        bare_boots = estimate.bootstrap(data, SIM_REPS, nrng, split=True, opponent=False)
        bare_gap = np.percentile(bare_boots[:, 0] - bare_boots[:, 1], [2.5, 97.5])
        row = {"truth": made["truth"], "s": whole["coef"][0], "s_big": parts["coef"][0], "s_rest": parts["coef"][1],
               "reliability": {"x": whole["reliability"][0], "bigs": parts["reliability"][1],
                               "rest": parts["reliability"][2]},
               "gap_interval": list(gap), "width": gap[1] - gap[0],
               "without_opponent": {"s": bare["coef"][0], "gap_interval": list(bare_gap),
                                    "width": bare_gap[1] - bare_gap[0]},
               "seconds": {"made": built - start, "fitted": time.perf_counter() - built}}
        rows.append(row)
        print(f"{k + 1}: truth {made['truth']['all']:.3f} (bigs {made['truth']['bigs']:.3f}, rest "
              f"{made['truth']['rest']:.3f}); s {row['s']:.3f}, s_big {row['s_big']:.3f}, s_rest {row['s_rest']:.3f}; "
              f"gap [{gap[0]:+.3f}, {gap[1]:+.3f}], width {row['width']:.3f}; reliability x "
              f"{row['reliability']['x']:.2f}, bigs {row['reliability']['bigs']:.2f}, rest "
              f"{row['reliability']['rest']:.2f} | without the opponent: s {bare['coef'][0]:.3f}, width "
              f"{row['without_opponent']['width']:.3f}; {row['seconds']['made']:.0f} s + {row['seconds']['fitted']:.0f} s",
              flush=True)
    median = statistics.median(r["width"] for r in rows)
    bare_median = statistics.median(r["without_opponent"]["width"] for r in rows)
    result = {"world": PILOT_WORLD, "datasets": PILOT_DATASETS, "reps": SIM_REPS, "median_width": median,
              "widest_that_can_qualify": WIDEST, "too_wide": median > WIDEST,
              "median_width_without_opponent": bare_median, "rows": rows}
    print(f"median width {median:.3f} against {WIDEST}: {'too wide' if median > WIDEST else 'can qualify'}"
          f" (without the opponent: {bare_median:.3f})")
    return result


def s1_check(datasets=4, seed=1):
    rows = []
    for k in range(datasets):
        made = sim.dataset(random.Random(seed + k), "s1")
        data = estimate.Data(made["games"], made["big"])
        rows.append({"truth": made["truth"]["all"], "s": estimate.fit(data)["coef"][0],
                     "s_without_opponent": estimate.fit(data, opponent=False)["coef"][0]})
        print(f"{k + 1}: truth {rows[-1]['truth']:.3f}; s {rows[-1]['s']:.3f}; without the opponent "
              f"{rows[-1]['s_without_opponent']:.3f}", flush=True)
    return {"world": "s1", "rows": rows}


def noise_free(made, value):
    """The slope of each cell's expected boards on the five's summed value(player), with no draws in either:
    within team-season and half, weighted by units, as the estimator demeans."""
    games = sorted(made["games"], key=lambda g: g["id"])
    groups = defaultdict(list)
    for i, g in enumerate(games):
        for t, five, _, n, _, expected_boards in g["cells"]:
            groups[(g["season"], t, i % 2)].append((n, sum(value(p) for p in five), expected_boards))
    num = den = 0.0
    for rows in groups.values():
        units = sum(n for n, _, _ in rows)
        mean_x = sum(n * x for n, x, _ in rows) / units
        mean_y = sum(b for *_, b in rows) / units
        for n, x, b in rows:
            num += (x - mean_x) * (b - n * mean_y)
            den += n * (x - mean_x) ** 2
    return num / den


def checks():
    """1. With no defence effect, the estimator against its own target: the noise-free slope on the five's
    expected measured excess, and on their abilities. 2. The opponent term: the defenders' measured rates,
    no term, and their true abilities."""
    out = {"own_target": {}, "opponent": {}}
    saved = sim.DEFENCE
    try:
        sim.DEFENCE = 0.0
        for world in ("s0.5", "s1", "s0"):
            made = sim.dataset(random.Random(7), world)
            data = estimate.Data(made["games"], made["big"])
            row = {"truth": made["truth"]["all"], "iv": estimate.fit(data, opponent=False)["coef"][0],
                   "noise_free_measured": noise_free(made, lambda p: made["players"][p]["x"]),
                   "noise_free_ability": noise_free(made, lambda p: made["players"][p]["ability"] - made["e"])}
            out["own_target"][world] = row
            print(f"no defence, {world}: " + ", ".join(f"{k} {v:.3f}" for k, v in row.items()), flush=True)
    finally:
        sim.DEFENCE = saved
    for world in ("s1", "s0.5"):
        made = sim.dataset(random.Random(11), world)
        data = estimate.Data(made["games"], made["big"])
        true_drb = np.array([made["players"].get(p, {"drb": 0.0})["drb"] for p in data.ids])
        row = {"truth": made["truth"]["all"], "measured": estimate.fit(data)["coef"][0],
               "no_term": estimate.fit(data, opponent=False)["coef"][0],
               "true_abilities": estimate.fit(data, defence=true_drb)["coef"][0]}
        out["opponent"][world] = row
        print(f"opponent term, {world}: " + ", ".join(f"{k} {v:.3f}" for k, v in row.items()), flush=True)
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    OUT.mkdir(exist_ok=True)
    if sys.argv[1:] == ["pilot"]:
        result = pilot()
        (OUT / "pilot.json").write_text(json.dumps(result, indent=1, default=float), encoding="utf-8")
    elif sys.argv[1:] == ["checks"]:
        (OUT / "checks.json").write_text(json.dumps(checks(), indent=1, default=float), encoding="utf-8")
    elif sys.argv[1:] == ["s1"]:
        (OUT / "s1.json").write_text(json.dumps(s1_check(), indent=1, default=float), encoding="utf-8")
    else:
        sys.exit(__doc__)
