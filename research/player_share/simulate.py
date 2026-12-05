"""Can the per-player model (model.py) recover known values? Run before reading any real player's f (#34).

Run from the repo root:  python3 -m research.player_share.simulate
Writes research/player_share/out/simulation.json and prints a table.

Each eligible player keeps his real shots per game at the rim or on short twos; his true f is drawn
around 0.20 (spread tau), his p_a and mean pass share pi from his real FG% and assisted share, and his
games are drawn from the model. Scenarios vary how much pi moves from game to game (kappa: smaller is
more), and add the two things that would fool the model: lineups that bring both more passes and better
shots, and hot or cold nights.

Also measured: the overdispersion of assisted makes among makes (phi), which the real data has too, so the
scenario that looks like the real games can be picked out without reading any player's f.
"""

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from research.player_share import data, model

OUT = Path(__file__).resolve().parent / "out"
MU, TAU = 0.20, 0.08
SCENARIOS = {
    "no spread (tau 0), kappa 30": dict(tau=0.0, kappa=30),
    "kappa 3 (pass share swings wildly: a check that the model works)": dict(kappa=3),
    "kappa 10": dict(kappa=10),
    "kappa 30": dict(kappa=30),
    "kappa 100": dict(kappa=100),
    "kappa 1000": dict(kappa=1000),
    "kappa 30 + lineups": dict(kappa=30, shift_sd=0.15, pi_shift=0.5),
    "kappa 30 + hot nights": dict(kappa=30, hot_sd=0.25),
}


def phi(n, a, u):
    """Overdispersion of assisted makes among a player's makes, game to game: 1 means binomial (the pass
    share doesn't move); more means it does. Pooled over players as sum of squares over sum of variances."""
    m = a + u
    q = a.sum() / max(m.sum(), 1)
    return float(((a - m * q) ** 2).sum()), float((m * q * (1 - q)).sum())


def phi_fg(n, a, u):
    """The same for FG% (makes among shots, game to game): more than 1 means hot and cold nights, or
    anything else that moves his FG% from game to game. Needs no model and no f, like phi."""
    m = a + u
    q = m.sum() / max(n.sum(), 1)
    return float(((m - n * q) ** 2).sum()), float((n * q * (1 - q)).sum())


def fit_one(args):
    n, a, u = args
    prof, _ = model.profile(model.Player(n, a, u))
    return model.fine(prof)


def fit_all(rows, pool):
    return np.array(list(pool.map(fit_one, rows, chunksize=4)))


def scenario(players, spec, rng, pool):
    tau = spec.get("tau", TAU)
    truth, rows, halves = [], [], ([], [])
    num = den = num_fg = den_fg = 0.0
    ast_share = []
    for r in players:
        n, a, u = (np.asarray(r[k]) for k in ("n", "a", "u"))
        made = a.sum() + u.sum()
        fg = made / n.sum()
        ast = a.sum() / made
        f = float(np.clip(rng.normal(MU, tau), -0.2, 0.42))
        # p_a and pi so that his FG% and assisted share come out right at this f:
        # fg = pi p_a + (1 - pi) p_a (1 - f) and ast = pi p_a / fg give p_a = fg (ast + (1 - ast) / (1 - f)).
        pa = min(fg * (ast + (1 - ast) / (1 - f)), 0.97)
        pi = ast * fg / pa
        ast_share.append(ast)
        sa, su = model.simulate(n, f, pa, min(max(pi, 0.02), 0.98), spec["kappa"], rng, spec.get("shift_sd", 0.0),
                                spec.get("pi_shift", 0.0), spec.get("hot_sd", 0.0))
        truth.append(f)
        rows.append((n, sa, su))
        x, y = phi(n, sa, su)
        num, den = num + x, den + y
        x, y = phi_fg(n, sa, su)
        num_fg, den_fg = num_fg + x, den_fg + y
        idx = np.arange(len(n))
        for h in (0, 1):
            halves[h].append((n[idx % 2 == h], sa[idx % 2 == h], su[idx % 2 == h]))
    truth = np.array(truth)
    prof = fit_all(rows, pool)
    pooled = model.eb(prof)
    mean, lo, hi = model.summarise(pooled["post"])
    half = []
    for h in (0, 1):
        e = model.eb(fit_all(halves[h], pool))
        half.append(model.summarise(e["post"])[0])
    split = np.corrcoef(half[0], half[1])[0, 1] if np.std(half[0]) > 0 and np.std(half[1]) > 0 else None
    mles = np.array([model.mle(p)[0] for p in prof])
    return {
        "players": len(players), "true_mu": MU, "true_tau": tau,
        "phi": num / den, "phi_fg": num_fg / den_fg,
        "mu": pooled["mu"], "tau": pooled["tau"], "lr_vs_tau0": pooled["lr_vs_tau0"],
        "corr_post_truth": float(np.corrcoef(mean, truth)[0, 1]) if np.std(mean) > 0 and tau > 0 else None,
        "rmse_post": float(np.sqrt(((mean - truth) ** 2).mean())),
        "rmse_fitted_mu": float(np.sqrt(((pooled["mu"] - truth) ** 2).mean())),
        "rmse_true_mu": float(np.sqrt(((MU - truth) ** 2).mean())),
        # With no true spread every interval is judged on one value, so coverage says little there.
        # With no true spread, or none found (zero-width intervals), coverage says little.
        "coverage90": float(((lo <= truth) & (truth <= hi)).mean()) if tau > 0 and pooled["tau"] > 0 else None,
        # True f is drawn apart from the assisted share, so any link here is the model's own doing.
        "corr_post_assisted_share": float(np.corrcoef(mean, ast_share)[0, 1]) if np.std(mean) > 0 else None,
        "width90": float((hi - lo).mean()),
        "mle_at_edge": float(np.isin(mles, [model.FINE[0], model.FINE[-1]]).mean()),
        "split_half_corr": None if split is None else float(split),
    }


def main(seed=34):
    from research.trades import trades
    by, _, _ = trades.load()
    zc = data.eligible(data.counts(by))
    rng = np.random.default_rng(seed)
    out = {}
    with ProcessPoolExecutor() as pool:
        for z in data.PBP_ZONES:
            players = list(zc[z].values())
            for name, spec in SCENARIOS.items():
                res = scenario(players, spec, rng, pool)
                out.setdefault(z, {})[name] = res
                print(z, name, json.dumps({k: (round(v, 3) if isinstance(v, float) else v) for k, v in res.items()}),
                      flush=True)
    OUT.mkdir(exist_ok=True)
    (OUT / "simulation.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(*(int(a) for a in sys.argv[1:]))
