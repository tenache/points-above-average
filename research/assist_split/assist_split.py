"""How much of the pass's extra value should the passer get (#37)?

A player's value at a given α is PAA + α × NET, NET being what his passes earn at today's f minus what
his passers take from his makes. The α whose values best predict how a team scores when its players are
missing is the answer. Run from the repo root:

    python -m research.assist_split.assist_split sim-plan  # the simulation #37 planned (before anything else)
    python -m research.assist_split.assist_split sim       # the harder one the review asked for
    python -m research.assist_split.assist_split sim-grid  # the harder one's estimates over a grid of true α
    python -m research.assist_split.assist_split placebo   # absences moved to random games
    python -m research.assist_split.assist_split real      # the real fit, its checks and what it means

Each part writes its own file in out/. Nothing here changes the page."""

import json
import os
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

from paa import stats
from research.assist_split import data, model
from research.player_share.player_share import WATCH
from research.trades import trades

OUT = Path(__file__).resolve().parent / "out"
MAIN = ("att", "paa", "net")
TRUE_ALPHAS = (0.0, 0.5, 1.0)
SIM_REPS = 100
SIM_BOOT = 500
PLACEBO_REPS = 200
ALPHA_GRID = np.round(np.arange(-0.5, 2.001, 0.05), 2)
TRUE_GRID = np.round(np.arange(0.0, 2.001, 0.1), 2)  # true α for the interval by inversion
GRID_REPS = 500
DROP_LAST = 15  # games at the end of each finished season left out in that check
SEED = 37


class Setup:
    """Everything the parts share: the tables, the absences, the nuisance columns and the groups."""

    def __init__(self):
        self.by, tracking, self.names = trades.load()
        self.shares = stats.assist_shares([self.by[e] for e in sorted(self.by)[-2:]], tracking)  # as the page does
        self.pg, self.tg = data.build(self.by, self.shares)
        self.ps, self.ps_index, self.pairs = data.roster(self.pg, self.tg)
        self.ps_season = np.array([s for s, _ in self.ps])
        self.ps_rows = data.ps_of_rows(self.pg, self.ps_index)
        self.Z = model.nuisance(self.tg)
        tg = self.tg
        self.team_season = np.char.add(tg["season"].astype(str), tg["team"].astype(str))
        self.group = np.char.add(self.team_season, tg["fold"].astype(str))
        self.cluster = tg["team"]
        self.n_tg = len(tg["y"])
        self.kind = self.absence_kinds()

    def absence_kinds(self):
        """Each absence: 'inside' his stint with the team (between his first and last game for it that
        season: injury, rest), or at its edges, before he joined or after he left: 'moved' if he played
        for another team that season (a trade, mostly), 'edge' if not (a signing, a release, an injury at
        the start or end of the season)."""
        tg, pg = self.tg, self.pg
        game_no = {(g, t): n for g, t, n in zip(tg["gid"], tg["team"], tg["game_no"])}
        first, last, teams = {}, {}, defaultdict(set)
        for s, gid, pid, team in zip(pg["season"], pg["gid"], pg["pid"], pg["team"]):
            k, n = (s, team, pid), game_no[(gid, team)]
            first[k], last[k] = min(first.get(k, n), n), max(last.get(k, n), n)
            teams[(s, pid)].add(team)
        out = []
        for r, p in self.pairs:
            s, pid = self.ps[p]
            k, n = (s, tg["team"][r], pid), tg["game_no"][r]
            out.append("inside" if first[k] < n < last[k] else "moved" if len(teams[(s, pid)]) > 1 else "edge")
        return np.array(out)

    def vals(self, cols):
        return np.stack([self.pg[c].astype(float) for c in cols], 1)

    def fold_values(self, vals):
        return model.fold_values(vals, self.ps_rows, self.pg["season"], self.pg["fold"], self.ps_season)

    def sums(self, values, pairs=None):
        return model.absence_sums(self.pairs if pairs is None else pairs, values, self.tg["fold"], self.n_tg)

    def nuisance_resid(self):
        """Team-game PAA with only the levels, home, rest and opponents fitted (no absences)."""
        X = model.demean(self.Z, self.group)
        y = model.demean(self.tg["y"].astype(float), self.group)
        return y - X @ np.linalg.lstsq(X, y, rcond=None)[0]


def alpha_of(b, i_paa=1, i_net=2):
    return b[..., i_net] / b[..., i_paa]


def summarise(fit, rng, cols, reps=model.BOOT):
    """Coefficients with 90% intervals, and α = b_net / b_paa where there is a NET column."""
    draws = fit.boot(rng, reps)
    lo, hi = model.interval(draws)
    out = {c: [round(float(b), 3), round(float(l), 3), round(float(h), 3)] for c, b, l, h in zip(cols, fit.b, lo, hi)}
    paa = cols.index("paa")
    for c in cols:
        if c.startswith(("net", "a", "c")) and c not in ("att",):
            ratio = draws[:, cols.index(c)] / draws[:, paa]
            sign = -1 if c == "c" else 1  # a finisher's charge enters with the opposite sign
            est = sign * fit.b[cols.index(c)] / fit.b[paa]
            l, h = np.percentile(sign * ratio, [5, 95])
            out[f"alpha_{c}"] = [round(float(est), 3), round(float(l), 3), round(float(h), 3)]
    out["rows"] = int(len(fit.y))
    out["resid_sd"] = round(float(fit.resid.std()), 2)
    return out


# ---------------------------------------------------------------- simulation

def sqrtm(c):
    w, v = np.linalg.eigh(c)
    return v * np.sqrt(np.maximum(w, 0))[..., None, :]


def simulate_plan(st, reps=SIM_REPS, alphas=TRUE_ALPHAS, boot=SIM_BOOT):
    """The simulation #37 planned, run before the real fit (out/simulation.json). The real schedule,
    rosters and absences; each tracked player's true values drawn from his posterior; his per-game
    values drawn around them with his own per-game covariance (normal); team PAA = −Σ_absent (PAA + α ×
    NET) of the true values (b_paa 1, b_att 0) + the real residuals (levels, home, rest and opponents
    fitted, absences not) in random order. Then the same pipeline as the real fit. simulate() below is
    the harder version the review asked for."""
    rng = np.random.default_rng(SEED)
    vals = st.vals(MAIN)
    sv = model.season_values(vals, st.ps_rows, st.ps_season)
    post_sqrt, game_sqrt = sqrtm(sv["post_cov"]), sqrtm(sv["per_game_cov"])
    resid = st.nuisance_resid()
    tracked = st.ps_rows >= 0
    rows = st.ps_rows[tracked]
    out = {}
    for alpha in alphas:
        est, b_paa, lo, hi = [], [], [], []
        for _ in range(reps):
            true = sv["post"] + np.einsum("nij,nj->ni", post_sqrt, rng.standard_normal(sv["post"].shape))
            fake = vals.copy()
            fake[tracked] = true[rows] + np.einsum("nij,nj->ni", game_sqrt[rows], rng.standard_normal((len(rows), 3)))
            loss = np.bincount(st.pairs[:, 0], (true @ np.array([0.0, 1.0, alpha]))[st.pairs[:, 1]], st.n_tg)
            y = -loss + rng.permutation(resid)
            fit = model.Fit(y, st.sums(st.fold_values(fake)), st.Z, st.group, st.cluster)
            l, h = np.percentile(alpha_of(fit.boot(rng, boot)), [5, 95])
            est.append(alpha_of(fit.b))
            b_paa.append(fit.b[1])
            lo.append(l)
            hi.append(h)
        est, lo, hi = np.array(est), np.array(lo), np.array(hi)
        out[f"{alpha:.1f}"] = {
            "mean": round(float(est.mean()), 3), "median": round(float(np.median(est)), 3),
            "sd": round(float(est.std()), 3), "p5_p95": [round(float(x), 3) for x in np.percentile(est, [5, 95])],
            "b_paa_mean": round(float(np.mean(b_paa)), 3),
            "coverage90": round(float(np.mean((lo <= alpha) & (alpha <= hi))), 3),
            "median_width90": round(float(np.median(hi - lo)), 3),
            "interval_excludes_0": round(float(np.mean((lo > 0) | (hi < 0))), 3),
            "interval_excludes_1": round(float(np.mean((lo > 1) | (hi < 1))), 3)}
        print(alpha, out[f"{alpha:.1f}"], flush=True)
    return {"reps": reps, "boot": boot, "true_b_paa": 1.0, "true_b_att": 0.0, "alphas": out,
            "residual_sd": round(float(resid.std()), 2)}


def sim_parts(st):
    """What every run of simulate() reuses, worked out once per process."""
    if getattr(st, "_sim", None):
        return st._sim
    vals = st.vals(MAIN)
    sv = model.season_values(vals, st.ps_rows, st.ps_season)
    tracked = np.flatnonzero(st.ps_rows >= 0)
    rows = st.ps_rows[tracked]
    n = np.bincount(rows, minlength=len(st.ps))
    order = tracked[np.argsort(rows, kind="stable")]  # player games, grouped by player-season
    start = np.r_[0, np.cumsum(n)[:-1]]
    dev = vals[tracked] - sv["mean"][rows]  # each tracked player game's real deviation from his season mean
    dev_of = np.zeros_like(vals)
    dev_of[tracked] = dev
    tg_of = {(g, t): i for i, (g, t) in enumerate(zip(st.tg["gid"], st.tg["team"]))}
    pg_tg = np.array([tg_of[(g, t)] for g, t in zip(st.pg["gid"], st.pg["team"])])
    # How team PAA moves with one present player's PAA luck in the real data (his own shots, minus what
    # his teammates lose when he takes more of them): the slope of the team's PAA, around its season
    # average, on his PAA around his.
    y = st.tg["y"].astype(float)
    y_dev = model.demean(y, st.team_season)
    luck_slope = float((dev[:, 1] * y_dev[pg_tg[tracked]]).sum() / (dev[:, 1] ** 2).sum())
    resid = st.nuisance_resid()
    params = len(np.unique(st.group)) + st.Z.shape[1]
    st._sim = {"vals": vals, "sv": sv, "post_sqrt": sqrtm(sv["post_cov"]), "tracked": tracked, "rows": rows,
               "n": n, "order": order, "start": start, "dev_of": dev_of, "pg_tg": pg_tg, "luck_slope": luck_slope,
               "resid": resid * np.sqrt(len(y) / (len(y) - params)), "team_rows": [np.flatnonzero(st.cluster == t) for t in np.unique(st.cluster)]}
    return st._sim


def sim_world(st, alpha, b_att, b_paa, rng):
    """One simulated league: (true values, per-game values, team PAA).

    - True values: each tracked player-season's drawn from his posterior.
    - Per-game values: his true values plus one of his own real per-game deviations, drawn at random
      (so their shape, skew and spread are the real ones, not the normal the shrinkage assumes).
    - Team PAA: the true loss from the absent players, −Σ (b_att × ATT + b_paa × (PAA + α × NET)), plus
      the luck of the players who play (their per-game PAA deviations times the real slope of team PAA
      on them, so a player's luck reaches both his values and his team's PAA, as in the real data),
      plus the real residuals shuffled within each franchise and scaled down so the total spread stays
      the real one (and up for the parameters the fit uses)."""
    p = sim_parts(st)
    sv, rows = p["sv"], p["rows"]
    true = sv["post"] + np.einsum("nij,nj->ni", p["post_sqrt"], rng.standard_normal(sv["post"].shape))
    pick = p["order"][p["start"][rows] + (rng.random(len(rows)) * p["n"][rows]).astype(int)]
    dev = p["dev_of"][pick]
    fake = p["vals"].copy()
    fake[p["tracked"]] = true[rows] + dev
    luck = p["luck_slope"] * np.bincount(p["pg_tg"][p["tracked"]], dev[:, 1], st.n_tg)
    loss = np.bincount(st.pairs[:, 0], (true @ np.array([b_att, b_paa, b_paa * alpha]))[st.pairs[:, 1]], st.n_tg)
    noise = np.empty(st.n_tg)
    for r in p["team_rows"]:
        noise[r] = p["resid"][rng.permutation(r)]
    noise *= np.sqrt(max(0.0, 1 - luck.var() / noise.var()))
    return true, fake, -loss + luck + noise


def sim_once(st, alpha, b_att, b_paa, seed, boot):
    rng = np.random.default_rng(seed)
    _, fake, y = sim_world(st, alpha, b_att, b_paa, rng)
    S = st.sums(st.fold_values(fake))
    fit = model.Fit(y, S, st.Z, st.group, st.cluster)
    lo, hi = np.percentile(alpha_of(fit.boot(rng, boot)), [5, 95])
    leaky = model.Fit(y, S, st.Z, st.team_season, st.cluster)  # levels per team-season, not per fold
    return float(alpha_of(fit.b)), float(lo), float(hi), fit.b.tolist(), leaky.b.tolist()


_ST = None


def _init():
    global _ST
    _ST = Setup()


def _task(args):
    return sim_once(_ST, *args)


def _grid_task(args):
    alpha, b_att, b_paa, seed = args
    _, fake, y = sim_world(_ST, alpha, b_att, b_paa, np.random.default_rng(seed))
    b = model.Fit(y, _ST.sums(_ST.fold_values(fake)), _ST.Z, _ST.group, _ST.cluster).b
    return float(alpha_of(b)), float(b[1])


def pool(workers):
    """Worker processes with one maths thread each: twelve multi-threaded workers mostly wait on each
    other. Workers are spawned (start fresh), so they read these before loading numpy."""
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[var] = "1"
    return ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn"), initializer=_init)


def real_b(st):
    """The real fit's coefficients, the truth in the harder simulations."""
    return model.Fit(st.tg["y"].astype(float), st.sums(st.fold_values(st.vals(MAIN))), st.Z, st.group, st.cluster).b


def calibration(st, b_att, b_paa):
    """Regressing the true values of the absent players on their shrunk ones, in one simulated league:
    slopes near 1 mean the shrinkage is calibrated (the cross terms should be near 0)."""
    true, fake, _ = sim_world(st, 1.0, b_att, b_paa, np.random.default_rng(SEED + 4))
    fv = st.fold_values(fake)
    est = fv[st.pairs[:, 1], st.tg["fold"][st.pairs[:, 0]]]
    X = np.column_stack([np.ones(len(est)), est])
    B = np.linalg.lstsq(X, true[st.pairs[:, 1]], rcond=None)[0][1:]
    return {"rows_shrunk_cols_true": list(MAIN), "slopes": np.round(B, 3).tolist()}


def simulate(st, reps=SIM_REPS, alphas=TRUE_ALPHAS, boot=SIM_BOOT, workers=12):
    """The harder simulation (review of #38): the real fit's b_att and b_paa as the truth, players' real
    per-game deviations, their luck in the team's PAA and residuals kept within franchises (sim_world).
    Each league is fitted twice: as the real fit does (levels per fold) and with levels per team-season,
    which lets a player's luck reach both his values and his team's level, to show what the folds are for."""
    real = real_b(st)
    b_att, b_paa = float(real[0]), float(real[1])
    tasks = [(a, b_att, b_paa, SEED * 1000 + 100 * i + k, boot) for i, a in enumerate(alphas) for k in range(reps)]
    with pool(workers) as p:
        results = list(p.map(_task, tasks))
    out = {}
    for i, a in enumerate(alphas):
        res = results[i * reps:(i + 1) * reps]
        est = np.array([r[0] for r in res])
        lo, hi = np.array([r[1] for r in res]), np.array([r[2] for r in res])
        b, leaky = np.array([r[3] for r in res]), np.array([r[4] for r in res])
        out[f"{a:.1f}"] = {
            "mean": round(float(est.mean()), 3), "median": round(float(np.median(est)), 3),
            "sd": round(float(est.std()), 3), "p5_p95": [round(float(x), 3) for x in np.percentile(est, [5, 95])],
            "b_att_mean": round(float(b[:, 0].mean()), 3), "b_paa_mean": round(float(b[:, 1].mean()), 3),
            "coverage90": round(float(np.mean((lo <= a) & (a <= hi))), 3),
            "median_width90": round(float(np.median(hi - lo)), 3),
            "interval_excludes_0": round(float(np.mean((lo > 0) | (hi < 0))), 3),
            "interval_excludes_1": round(float(np.mean((lo > 1) | (hi < 1))), 3),
            "team_season_levels": {"b_paa_mean": round(float(leaky[:, 1].mean()), 3),
                                   "alpha_median": round(float(np.median(alpha_of(leaky))), 3)}}
        print(a, out[f"{a:.1f}"], flush=True)
    return {"reps": reps, "boot": boot, "true_b_att": round(b_att, 4), "true_b_paa": round(b_paa, 4),
            "luck_slope": round(sim_parts(st)["luck_slope"], 3), "calibration": calibration(st, b_att, b_paa),
            "alphas": out}


def simulate_grid(st, reps=GRID_REPS, grid=TRUE_GRID, workers=12):
    """The harder simulation's point estimates (no bootstrap) at each true α on a grid, for the interval
    by inversion (inverted() below): the true values whose middle 90% of estimates holds the real one."""
    real = real_b(st)
    b_att, b_paa = float(real[0]), float(real[1])
    tasks = [(float(a), b_att, b_paa, SEED * 100_000 + 1000 * i + k) for i, a in enumerate(grid) for k in range(reps)]
    with pool(workers) as p:
        results = list(p.map(_grid_task, tasks, chunksize=20))
    out = {}
    for i, a in enumerate(grid):
        res = results[i * reps:(i + 1) * reps]
        est = np.array([r[0] for r in res])
        out[f"{a:.1f}"] = {"median": round(float(np.median(est)), 3), "mean": round(float(est.mean()), 3),
                           "p5_p95": [round(float(x), 3) for x in np.percentile(est, [5, 95])],
                           "b_paa_mean": round(float(np.mean([r[1] for r in res])), 3),
                           "estimates": [round(float(x), 4) for x in est]}
        print(a, {k: v for k, v in out[f"{a:.1f}"].items() if k != "estimates"}, flush=True)
    return {"reps": reps, "true_b_att": round(b_att, 4), "true_b_paa": round(b_paa, 4), "alphas": out}


# ---------------------------------------------------------------- placebo

def placebos(st):
    """The planned placebo (levels per fold, as the real fit), and the same with levels per team-season,
    where a player's luck in the games he played reaches both his values and his team's level."""
    return {"fold_levels": placebo(st), "team_season_levels": placebo(st, group=st.team_season, reps=100)}


def placebo(st, reps=PLACEBO_REPS, group=None):
    """Each tracked player's absences moved to random games of the same team and season (as many as he
    really missed), with the real values and outcomes. b_paa and b_net should come out near 0."""
    group = st.group if group is None else group
    rng = np.random.default_rng(SEED + 1)
    values = st.fold_values(st.vals(MAIN))
    key = np.char.add(st.tg["season"].astype(str), st.tg["team"].astype(str))
    rows_of = defaultdict(list)
    for i, k in enumerate(key):
        rows_of[k].append(i)
    count = defaultdict(int)
    for r, p in st.pairs:
        count[(key[r], p)] += 1
    y = st.tg["y"].astype(float)
    draws = []
    for _ in range(reps):
        fake = np.array([(r, p) for (k, p), c in count.items() for r in rng.choice(rows_of[k], c, replace=False)])
        draws.append(model.Fit(y, st.sums(values, fake), st.Z, group, st.cluster).b)
    draws = np.array(draws)
    return {"reps": reps, **{c: {"mean": round(float(draws[:, j].mean()), 3),
                                 "p5_p95": [round(float(x), 3) for x in np.percentile(draws[:, j], [5, 95])]}
                             for j, c in enumerate(MAIN)}}


# ---------------------------------------------------------------- real

def previous_season(st, rng):
    """Values from the player's previous season (shrunk, whole season) instead of the other folds; a
    player who wasn't tracked then gets that season's average. Levels per team and season."""
    sv = model.season_values(st.vals(MAIN), st.ps_rows, st.ps_season)
    prev = np.full((len(st.ps), len(MAIN)), np.nan)  # the first season's rows are never used
    ok = np.zeros(len(st.ps), bool)
    for i, (s, pid) in enumerate(st.ps):
        j = st.ps_index.get((s - 1, pid))
        if j is not None:
            prev[i], ok[i] = sv["post"][j], True
        elif s - 1 in sv["priors"]:
            prev[i] = sv["priors"][s - 1][0]
    first = min(st.by)
    rows = np.flatnonzero(st.tg["season"] > first)
    group = np.char.add(st.tg["season"].astype(str), st.tg["team"].astype(str))
    fit = model.Fit(st.tg["y"].astype(float), st.sums(prev), st.Z, group, st.cluster, rows=rows)
    absent_with_prev = ok[st.pairs[:, 1]][st.tg["season"][st.pairs[:, 0]] > first].mean()
    return summarise(fit, rng, list(MAIN)) | {"absences_with_previous_season": round(float(absent_with_prev), 3)}


def prediction_curve(st, S):
    """Out-of-sample: per season, team PAA and the absence sums with that season's levels, home, rest
    and opponents taken out; then, holding out one season at a time, (b_att, b) fitted on the others
    for the value PAA + α × NET, and the held-out season's error. Returns the share of the remaining
    team-game variance that the absences explain, for each α."""
    y = st.tg["y"].astype(float)
    season = st.tg["season"]
    yt, St = np.empty_like(y), np.empty_like(S)
    for s in np.unique(season):
        r = season == s
        X = model.demean(st.Z[r], st.group[r])
        both = np.column_stack([model.demean(y[r], st.group[r]), model.demean(S[r], st.group[r])])
        both -= X @ np.linalg.lstsq(X, both, rcond=None)[0]
        yt[r], St[r] = both[:, 0], both[:, 1:]
    curve = {}
    for a in ALPHA_GRID:
        X = -np.stack([St[:, 0], St[:, 1] + a * St[:, 2]], 1)
        sse = 0.0
        for h in np.unique(season):
            train, test = season != h, season == h
            b = np.linalg.lstsq(X[train], yt[train], rcond=None)[0]
            sse += float(((yt[test] - X[test] @ b) ** 2).sum())
        curve[float(a)] = sse
    base = float((yt ** 2).sum())
    r2 = {a: 1 - sse / base for a, sse in curve.items()}
    best = max(r2, key=r2.get)
    return {"r2_by_alpha": {f"{a + 0:.2f}": round(v, 5) for a, v in r2.items()},
            "best_alpha": best, "r2_best": round(r2[best], 5), "r2_alpha_0": round(r2[0.0], 5),
            "r2_alpha_1": round(r2[1.0], 5)}


def between_seasons(st, rng, reps=model.BOOT, franchise=False):
    """Weaker check: each team's PAA per game next season against its players' values this season,
    weighted by their share of its games next season. Values are each player's raw per-game means over
    the season (at least 10 games); players without them count in 'new'. With franchise, each franchise
    also gets its own level, so only changes within a franchise count."""
    pg = st.pg
    n, tot = defaultdict(int), defaultdict(lambda: np.zeros(3))
    for s, pid, v in zip(pg["season"], pg["pid"], st.vals(MAIN)):
        n[(s, pid)] += 1
        tot[(s, pid)] += v
    games = defaultdict(int)
    for s, team, pid in zip(pg["season"], pg["team"], pg["pid"]):
        games[(s, team, pid)] += 1
    team_games, team_y = defaultdict(int), defaultdict(float)
    for s, team, y in zip(st.tg["season"], st.tg["team"], st.tg["y"]):
        team_games[(s, team)] += 1
        team_y[(s, team)] += y
    rows, ys, teams, seasons = [], [], [], []
    for (s, team), g in team_games.items():
        if s - 1 not in st.by:
            continue
        p, new = np.zeros(3), 0.0
        for (s2, t2, pid), k in games.items():
            if s2 != s or t2 != team:
                continue
            w = k / g
            if n[(s - 1, pid)] >= 10:
                p += w * tot[(s - 1, pid)] / n[(s - 1, pid)]
            else:
                new += w
        rows.append([*p, new])
        ys.append(team_y[(s, team)] / g)
        teams.append(team)
        seasons.append(s)
    seasons = np.array(seasons)
    teams = np.array(teams)
    D = np.stack([(seasons == s).astype(float) for s in np.unique(seasons)], 1)
    if franchise:
        D = np.hstack([D, np.stack([(teams == t).astype(float) for t in np.unique(teams)[1:]], 1)])
    X = np.hstack([np.array(rows), D])
    y = np.array(ys)
    names = list(MAIN) + ["new"]

    def ols(idx):
        return np.linalg.lstsq(X[idx], y[idx], rcond=None)[0][:4]

    est = ols(np.arange(len(y)))
    uniq = np.unique(teams)
    draws = []
    for _ in range(reps):
        pick = rng.choice(uniq, len(uniq))
        draws.append(ols(np.concatenate([np.flatnonzero(teams == t) for t in pick])))
    draws = np.array(draws)
    lo, hi = np.percentile(draws, [5, 95], axis=0)
    alpha = draws[:, 2] / draws[:, 1]
    return {"team_seasons": len(y), **{c: [round(float(e), 3), round(float(l), 3), round(float(h), 3)]
                                       for c, e, l, h in zip(names, est, lo, hi)},
            "alpha_net": [round(float(est[2] / est[1]), 3), *[round(float(x), 3) for x in np.percentile(alpha, [5, 95])]]}


def spells(st):
    """Exploratory (not in #37's plan): absences split by the length of the spell they belong to
    (consecutive team games missed), each part with its own coefficients. A team has time to adapt to a
    long absence; a one-game absence it has to play through."""
    key = np.char.add(st.tg["season"].astype(str), st.tg["team"].astype(str))
    runs = defaultdict(list)
    for i, (r, p) in enumerate(st.pairs):
        runs[(key[r], p)].append((st.tg["game_no"][r], i))
    length = np.zeros(len(st.pairs), int)
    for games in runs.values():
        games.sort()
        start = 0
        for j in range(1, len(games) + 1):
            if j == len(games) or games[j][0] != games[j - 1][0] + 1:
                for _, i in games[start:j]:
                    length[i] = j - start
                start = j
    rng = np.random.default_rng(SEED + 3)
    fv = st.fold_values(st.vals(MAIN))
    y = st.tg["y"].astype(float)
    out = {}
    for cut in (3, 10):  # two separate fits, each splitting all absences in two at the cut
        short = length <= cut
        out[f"split_at_{cut}"] = parts(st, fv, y, rng, {f"up_to_{cut}": short, f"over_{cut}": ~short})
    return out


def parts(st, fv, y, rng, masks):
    """One fit with each group of absences (masks over st.pairs) given its own coefficients."""
    S = np.hstack([st.sums(fv, st.pairs[m]) for m in masks.values()])
    fit = model.Fit(y, S, st.Z, st.group, st.cluster)
    draws = fit.boot(rng)
    out = {}
    for i, (name, m) in enumerate(masks.items()):
        i_paa, i_net = 3 * i + 1, 3 * i + 2
        a = np.percentile(draws[:, i_net] / draws[:, i_paa], [5, 95])
        lo, hi = np.percentile(draws[:, i_paa], [5, 95])
        n_lo, n_hi = np.percentile(draws[:, i_net], [5, 95])
        out[name] = {"absences": int(m.sum()), "att": round(float(fit.b[3 * i]), 3),
                     "paa": [round(float(fit.b[i_paa]), 3), round(float(lo), 3), round(float(hi), 3)],
                     "net": [round(float(fit.b[i_net]), 3), round(float(n_lo), 3), round(float(n_hi), 3)],
                     "alpha_net": [round(float(fit.b[i_net] / fit.b[i_paa]), 3), *[round(float(x), 3) for x in a]]}
    return out


def kinds(st):
    """Exploratory (review of #38): absences inside a player's stint (injury, rest) against those at its
    edges (before he joined or after he left: traded players, and the rest), each with its own
    coefficients in one fit; and the inside ones alone, the others left out."""
    rng = np.random.default_rng(SEED + 5)
    fv = st.fold_values(st.vals(MAIN))
    y = st.tg["y"].astype(float)
    out = {"joint": parts(st, fv, y, rng, {k: st.kind == k for k in ("inside", "moved", "edge")})}
    inside = st.kind == "inside"
    fit = model.Fit(y, st.sums(fv, st.pairs[inside]), st.Z, st.group, st.cluster)
    out["inside_alone"] = summarise(fit, rng, list(MAIN))
    return out


def carry_over(st, min_first=30, min_next=20):
    """How a player's per-game values carry over from one season to the next, for players with one
    team in each (at least min_first and min_next games): correlation and slope, for those who stayed
    and those who moved."""
    n, tot, teams = defaultdict(int), defaultdict(lambda: np.zeros(3)), defaultdict(set)
    for s, pid, team, v in zip(st.pg["season"], st.pg["pid"], st.pg["team"], st.vals(MAIN)):
        n[(s, pid)] += 1
        tot[(s, pid)] += v
        teams[(s, pid)].add(team)
    rows = {"stayed": [], "moved": []}
    for (s, pid), k in list(n.items()):
        nxt = (s + 1, pid)
        if k >= min_first and n.get(nxt, 0) >= min_next and len(teams[(s, pid)]) == 1 and len(teams[nxt]) == 1:
            kind = "stayed" if teams[(s, pid)] == teams[nxt] else "moved"
            rows[kind].append(np.r_[tot[(s, pid)] / k, tot[nxt] / n[nxt]])
    out = {}
    for kind, r in rows.items():
        r = np.array(r)
        out[kind] = {"players": len(r), **{c: {"corr": round(float(np.corrcoef(r[:, j], r[:, 3 + j])[0, 1]), 3),
                                               "slope": round(float(np.polyfit(r[:, j], r[:, 3 + j], 1)[0]), 3)}
                                           for j, c in enumerate(MAIN)}}
    return out


def inverted(est):
    """Not in #37's plan: a 90% interval by inverting the harder simulation (simulation_grid.json). The
    true α whose middle 90% of estimates (5th to 95th percentile, interpolated between grid points)
    holds the real estimate; and how often each true α gives an estimate at least as high."""
    sim = json.loads((OUT / "simulation_grid.json").read_text(encoding="utf-8"))["alphas"]
    grid = np.array([float(a) for a in sim])
    p5, p95 = (np.array([sim[a]["p5_p95"][j] for a in sim]) for j in (0, 1))
    fine = np.round(np.arange(grid[0], grid[-1] + 1e-9, 0.01), 2)
    ok = fine[(np.interp(fine, grid, p5) <= est) & (est <= np.interp(fine, grid, p95))]
    if not len(ok):
        return None  # no true α on the grid gives an estimate like this one
    return {"estimate": round(float(est), 3), "interval90": [float(ok.min()), float(ok.max())],
            "at_grid_edge": bool(ok.min() == grid[0] or ok.max() == grid[-1]),
            "share_at_least_estimate": {a: round(float(np.mean(np.array(s["estimates"]) >= est)), 3)
                                        for a, s in sim.items()}}


def calibration_real(st, fv):
    """Are the shrunk values calibrated on the real data, not only in the simulation (where true values
    come from the shrinkage's own model)? Each tracked player game's values regressed on the player's
    shrunk values for its fold (from his other folds): per game played, and with each player-season
    weighted by its absences, all of them or one kind at a time. Slopes near 1 (cross terms near 0) mean
    calibrated. Also the weighted map itself, E[values | shrunk], for recalibrated()."""
    tracked = st.ps_rows >= 0
    ps, x = st.ps_rows[tracked], st.vals(MAIN)[tracked]
    est = fv[ps, st.pg["fold"][tracked]]
    games = np.bincount(ps, minlength=len(st.ps)).astype(float)

    def fit(w, idx=slice(None)):
        X = np.column_stack([np.ones(len(est[idx])), est[idx]]) * np.sqrt(w[idx])[:, None]
        return np.linalg.lstsq(X, x[idx] * np.sqrt(w[idx])[:, None], rcond=None)[0]

    def weight(pairs):
        return (np.bincount(pairs[:, 1], minlength=len(st.ps)) / np.maximum(games, 1))[ps]

    w_all = weight(st.pairs)
    out = {"rows_shrunk_cols_values": list(MAIN), "per_game": np.round(fit(np.ones(len(est)))[1:], 3).tolist()}
    C = fit(w_all)
    out["by_absences"] = np.round(C[1:], 3).tolist()
    rng = np.random.default_rng(SEED + 6)
    u = np.unique(ps)
    rows_of = np.split(np.argsort(ps, kind="stable"), np.cumsum(np.bincount(ps, minlength=len(st.ps)))[:-1])
    draws = []
    for _ in range(200):  # resampling player-seasons
        idx = np.concatenate([rows_of[p] for p in rng.choice(u, len(u))])
        draws.append(np.diag(fit(w_all, idx)[1:]))
    out["by_absences_diag_p5_p95"] = np.round(np.percentile(draws, [5, 95], axis=0), 3).tolist()
    out["by_kind_diag"] = {k: np.round(np.diag(fit(weight(st.pairs[st.kind == k]))[1:]), 3).tolist()
                           for k in ("inside", "moved", "edge")}
    return out, C


def recalibrated(st, fv, C, rng):
    """Robustness (review of #38): the main fit with each shrunk value replaced by E[values | shrunk]
    from calibration_real(), weighted by absences. The interval doesn't count the map's own noise."""
    v = C[0] + fv @ C[1:]
    return summarise(model.Fit(st.tg["y"].astype(float), st.sums(v), st.Z, st.group, st.cluster), rng, list(MAIN))


def impact(st, alpha):
    """PAA with assists per game at α (rounded to 0.05 and kept within 0–1) against today's α = 1, for
    the last two seasons: how the qualified players' ranks move, and the players #34 watched."""
    a = float(min(max(round(round(alpha / 0.05) * 0.05, 2), 0.0), 1.0))
    out = {"alpha_used": a}
    for end in sorted(st.by)[-2:]:
        rows = {}
        for label, scale in (("today", 1.0), ("alpha", a)):
            shares = {z: dict(s, f=s["f"] * scale) for z, s in st.shares.items()}
            _, season = stats.season(st.by[end], st.names, shares=shares)
            q = [r for r in season if r["qualified"]]
            q.sort(key=lambda r: -r["paa_ast_pg"])
            rows[label] = {r["id"]: (i, r) for i, r in enumerate(q, 1)}
        moves = [abs(rows["today"][pid][0] - rows["alpha"][pid][0]) for pid in rows["today"]]
        delta = {pid: rows["alpha"][pid][1]["paa_ast_pg"] - rows["today"][pid][1]["paa_ast_pg"] for pid in rows["today"]}
        order = sorted(delta, key=delta.get)

        def line(pid):
            (i, r), (j, r2) = rows["today"][pid], rows["alpha"][pid]
            return {"name": r["name"], "today": round(r["paa_ast_pg"], 2), "rank_today": i,
                    "at_alpha": round(r2["paa_ast_pg"], 2), "rank_at_alpha": j}

        out[trades.label(end)] = {
            "qualified": len(moves), "rank_moves_median": float(np.median(moves)), "rank_moves_max": int(max(moves)),
            "abs_change_pg_median": round(float(np.median(np.abs(list(delta.values())))), 3),
            "abs_change_pg_p90": round(float(np.quantile(np.abs(list(delta.values())), 0.9)), 3),
            "watch": {WATCH[pid]: line(pid) for pid in WATCH if pid in rows["today"]},
            "gain_most": [line(pid) for pid in order[::-1][:5]], "lose_most": [line(pid) for pid in order[:5]]}
    return out


def real(st):
    rng = np.random.default_rng(SEED + 2)
    y = st.tg["y"].astype(float)
    S = st.sums(st.fold_values(st.vals(MAIN)))
    out = {"shares_today": {z: round(s["f"], 3) for z, s in st.shares.items()},
           "data": {"team_games": st.n_tg, "tracked_player_seasons": len(st.ps), "absences": len(st.pairs),
                    "team_games_with_an_absence": int(len(np.unique(st.pairs[:, 0]))),
                    "seasons": {trades.label(s): int((st.tg["season"] == s).sum()) for s in sorted(st.by)}}}
    out["main"] = summarise(model.Fit(y, S, st.Z, st.group, st.cluster), rng, list(MAIN))
    # Levels per team-season: lets a player's luck reach both his values and his team's level (see
    # placebo.json, team_season_levels); shown for comparison, not used.
    out["team_season_levels"] = summarise(model.Fit(y, S, st.Z, st.team_season, st.cluster), rng, list(MAIN))
    half = (st.tg["game_no"] > st.tg["games"] / 2).astype(int).astype(str)
    out["half_season_levels"] = summarise(model.Fit(y, S, st.Z, np.char.add(st.group, half), st.cluster), rng, list(MAIN))
    finished = st.tg["season"] < max(st.by)
    keep = np.flatnonzero(~(finished & (st.tg["game_no"] > st.tg["games"] - DROP_LAST)))
    out["without_last_15"] = summarise(model.Fit(y, S, st.Z, st.group, st.cluster, rows=keep), rng, list(MAIN))
    out["previous_season_values"] = previous_season(st, rng)
    for name, cols in (("passing_and_finishing", ("att", "paa", "a", "c")), ("by_zone", ("att", "paa", "net_in", "net_out"))):
        Sx = st.sums(st.fold_values(st.vals(cols)))
        out[name] = summarise(model.Fit(y, Sx, st.Z, st.group, st.cluster), rng, list(cols))
    out["prediction"] = prediction_curve(st, S)
    out["between_seasons"] = between_seasons(st, rng)
    out["between_seasons_franchise_levels"] = between_seasons(st, rng, franchise=True)
    out["carry_over"] = carry_over(st)
    out["spells"] = spells(st)
    out["kinds"] = kinds(st)
    fv = st.fold_values(st.vals(MAIN))
    out["calibration_real"], C = calibration_real(st, fv)
    out["recalibrated"] = recalibrated(st, fv, C, rng)
    out["main_inverted"] = inverted(out["main"]["alpha_net"][0])
    # Not in #37's plan: the estimate rounds to 1 (no change), so what's at stake is shown at the
    # low end of the interval by inversion.
    out["impact"] = {"inverted_low_end": impact(st, out["main_inverted"]["interval90"][0])}
    print(json.dumps(out, indent=1, default=float))
    return out


# ---------------------------------------------------------------- main

def write(name, obj):
    OUT.mkdir(exist_ok=True)
    (OUT / name).write_text(json.dumps(obj, indent=1, default=float), encoding="utf-8")


def main(parts):
    st = Setup()
    if "sim-plan" in parts:
        write("simulation.json", simulate_plan(st))
    if "sim" in parts:
        write("simulation_hard.json", simulate(st))
    if "sim-grid" in parts:
        write("simulation_grid.json", simulate_grid(st))
    if "placebo" in parts:
        write("placebo.json", placebos(st))
    if "real" in parts:
        write("summary.json", real(st))


if __name__ == "__main__":
    main(sys.argv[1:] or ["sim-plan", "sim", "sim-grid", "placebo", "real"])
