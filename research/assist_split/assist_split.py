"""How much of the pass's extra value should the passer get (#37)?

A player's value at a given α is PAA + α × NET, NET being what his passes earn at today's f minus what
his passers take from his makes. The α whose values best predict how a team scores when its players are
missing is the answer. Run from the repo root:

    python -m research.assist_split.assist_split sim       # the simulation (before anything else)
    python -m research.assist_split.assist_split placebo   # absences moved to random games
    python -m research.assist_split.assist_split real      # the real fit, its checks and what it means

Each part writes its own file in out/. Nothing here changes the page."""

import json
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
        self.group = np.char.add(np.char.add(tg["season"].astype(str), tg["team"].astype(str)), tg["fold"].astype(str))
        self.cluster = tg["team"]
        self.n_tg = len(tg["y"])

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


def simulate(st, reps=SIM_REPS, alphas=TRUE_ALPHAS, boot=SIM_BOOT):
    """The real schedule, rosters and absences; each tracked player's true values drawn from his
    posterior; his per-game values drawn around them with his own per-game covariance; team PAA =
    −Σ_absent (PAA + α × NET) of the true values + the real residuals (levels, home, rest and opponents
    fitted, absences not) in random order. Then the same pipeline as the real fit."""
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


# ---------------------------------------------------------------- placebo

def placebo(st, reps=PLACEBO_REPS):
    """Each tracked player's absences moved to random games of the same team and season (as many as he
    really missed), with the real values and outcomes. b_paa and b_net should come out near 0."""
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
        draws.append(model.Fit(y, st.sums(values, fake), st.Z, st.group, st.cluster).b)
    draws = np.array(draws)
    return {"reps": reps, **{c: {"mean": round(float(draws[:, j].mean()), 3),
                                 "p5_p95": [round(float(x), 3) for x in np.percentile(draws[:, j], [5, 95])]}
                             for j, c in enumerate(MAIN)}}


# ---------------------------------------------------------------- real

def previous_season(st, rng):
    """Values from the player's previous season (shrunk, whole season) instead of the other folds; a
    player who wasn't tracked then gets that season's average. Levels per team and season."""
    sv = model.season_values(st.vals(MAIN), st.ps_rows, st.ps_season)
    prev = np.empty((len(st.ps), len(MAIN)))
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


def between_seasons(st, rng, reps=model.BOOT):
    """Weaker check: each team's PAA per game next season against its players' values this season,
    weighted by their share of its games next season. Values are each player's raw per-game means over
    the season (at least 10 games); players without them count in 'new'."""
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
    D = np.stack([(seasons == s).astype(float) for s in np.unique(seasons)], 1)
    X = np.hstack([np.array(rows), D])
    y = np.array(ys)
    teams = np.array(teams)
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
    out = {"absences_by_spell": {"1-3": int((length <= 3).sum()), "4-10": int(((length > 3) & (length <= 10)).sum()),
                                 "over_10": int((length > 10).sum())}}
    for cut in (3, 10):
        short = length <= cut
        S = np.hstack([st.sums(fv, st.pairs[short]), st.sums(fv, st.pairs[~short])])
        fit = model.Fit(y, S, st.Z, st.group, st.cluster)
        draws = fit.boot(rng)
        for part, (i_paa, i_net) in ((f"up_to_{cut}", (1, 2)), (f"over_{cut}", (4, 5))):
            a = np.percentile(draws[:, i_net] / draws[:, i_paa], [5, 95])
            out[part] = {"paa": round(float(fit.b[i_paa]), 3), "net": round(float(fit.b[i_net]), 3),
                         "alpha_net": [round(float(fit.b[i_net] / fit.b[i_paa]), 3), *[round(float(x), 3) for x in a]]}
    return out


def calibrated(est):
    """The main estimate corrected with the simulation at the nearest true α: its median error taken
    off, and a 90% interval from the spread of its estimates (the bootstrap's covered 77–87%)."""
    sim = json.loads((OUT / "simulation.json").read_text(encoding="utf-8"))["alphas"]
    near = min(sim, key=lambda a: abs(float(a) - est))
    s = sim[near]
    bias = s["median"] - float(near)
    centre = est - bias
    lo, hi = np.array(s["p5_p95"]) - s["median"]
    return {"from_true_alpha": float(near), "bias": round(bias, 3), "estimate": round(centre, 3),
            "interval90": [round(centre + lo, 3), round(centre + hi, 3)]}


def impact(st, alpha):
    """PAA with assists per game at α (rounded to 0.05 and kept within 0–1) against today's α = 1, for
    the last two seasons: how the qualified players' ranks move, and the players #34 watched."""
    a = float(min(max(round(alpha / 0.05) * 0.05, 0.0), 1.0))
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
    out["spells"] = spells(st)
    out["main_calibrated"] = calibrated(out["main"]["alpha_net"][0])
    # What's at stake: the page at the main interval's low end, and at the between-seasons estimate.
    out["impact"] = {"main_low_end": impact(st, out["main"]["alpha_net"][1]),
                     "between_seasons": impact(st, out["between_seasons"]["alpha_net"][0])}
    print(json.dumps(out, indent=1, default=float))
    return out


# ---------------------------------------------------------------- main

def write(name, obj):
    OUT.mkdir(exist_ok=True)
    (OUT / name).write_text(json.dumps(obj, indent=1, default=float), encoding="utf-8")


def main(parts):
    st = Setup()
    if "sim" in parts:
        write("simulation.json", simulate(st))
    if "placebo" in parts:
        write("placebo.json", placebo(st))
    if "real" in parts:
        write("summary.json", real(st))


if __name__ == "__main__":
    main(sys.argv[1:] or ["sim", "placebo", "real"])
