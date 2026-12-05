"""A world where assists follow the player exactly, to see what trades.py's Q2 numbers read there (#31).

Every make is marked assisted again at random, with that player's own assisted share in that zone over
all saved seasons. Shots, makes, zones and rosters stay as they are. In this world no newcomer changes
how often his teammates' shots are assisted, so the "assisted share" part of the stayers' loss should
read about 0; whatever the other numbers read here is what they read with no team effect at all.

Run from the repo root:  python3 -m research.trades.null_check [seeds]   (default 20; ~20 s a seed)
Writes research/trades/out/null.json.
"""

import contextlib
import io
import json
import random
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

import numpy as np

from paa import stats
from research.trades import trades

KEYS = ("share_from_teammates", "of_which_composition", "of_which_fg", "of_which_assisted_share", "share_added_to_team")


def zone(value, distance):
    return stats.zone(value, distance) or ("three" if value == "3" else "two_unk")


def main(seeds=20):
    by, tracking, names = trades.load()
    counts = defaultdict(lambda: [0, 0])
    for gs in by.values():
        for g in gs:
            for shot in g["shots"]:
                shooter, value, made, distance, _, passer = shot.split("|")
                if made == "1":
                    c = counts[(shooter, zone(value, distance))]
                    c[0] += bool(passer)
                    c[1] += 1
    q = {k: a / n for k, (a, n) in counts.items()}
    real = json.loads((trades.OUT / "summary.json").read_text(encoding="utf-8"))
    runs = []
    for seed in range(seeds):
        rng = random.Random(seed)
        fake = {}
        for end, gs in by.items():
            fake[end] = []
            for g in gs:
                shots = []
                for shot in g["shots"]:
                    shooter, value, made, distance, kind, _ = shot.split("|")
                    passer = "nullpass01" if made == "1" and rng.random() < q[(shooter, zone(value, distance))] else ""
                    shots.append("|".join((shooter, value, made, distance, kind, passer)))
                fake[end].append(g | {"shots": shots})
        with tempfile.TemporaryDirectory() as tmp:
            trades.load = lambda: (fake, tracking, names)
            trades.OUT = Path(tmp)
            trades.BOOT = 2
            trades.boot.__defaults__ = (2,)
            with contextlib.redirect_stdout(io.StringIO()):
                trades.main()
            s = json.loads((Path(tmp) / "summary.json").read_text(encoding="utf-8"))
        runs.append({k: {key: s["q2"][k]["iv"][key][0] for key in KEYS} for k in ("midseason", "offseason", "all")})
        print(seed, json.dumps(runs[-1]["all"]), flush=True)
    out = {"seeds": seeds}
    for k in ("midseason", "offseason", "all"):
        out[k] = {}
        for key in KEYS:
            v = np.array([r[k][key] for r in runs])
            out[k][key] = {"null_mean": round(float(v.mean()), 3), "null_5_95": [round(float(np.percentile(v, 5)), 3), round(float(np.percentile(v, 95)), 3)],
                           "real": real["q2"][k]["iv"][key][0]}
    (Path(__file__).resolve().parent / "out" / "null.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    json.dump(out, sys.stdout, indent=1)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 20)
