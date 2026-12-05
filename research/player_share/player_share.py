"""Issue #34 (research for #27): a per-player share of the extra value of an assisted shot.

Run from the repo root:  python3 -m research.player_share.player_share
(run research.player_share.simulate first: it says whether the rim and short-two numbers can be trusted).
Writes research/player_share/out/*.csv and summary.json, and prints the summary.

Two parts, as the page's split has two sources (paa/stats.py):
- rim and short twos, from play-by-play: the per-player model in model.py, fitted on every saved season,
  with and without each game's opponent and home/away offset, and on odd vs even games;
- long twos and threes, from NBA.com tracking: each player's pull-up FG% over his catch-and-shoot FG%
  (the raw tables in data/tracking/raw/, not in git), pooled over the seasons copied and shrunk toward
  the league (normal empirical Bayes on the log ratio), checked between seasons and by simulation.
Then how PAA with assists per game would move this season and last if each finisher kept his own share.
"""

import csv
import json
import re
import sys
import unicodedata
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

from paa import stats, tracking
from research.player_share import data, model
from research.player_share.simulate import phi, phi_fg
from research.trades import trades

OUT = Path(__file__).resolve().parent / "out"
RAW = trades.DATA / "tracking" / "raw"
TRACKING_SEASONS = {"2025-26": 2026, "2026-27": 2027}
KINDS = {"two": "long", "three": "three"}  # tracking kind -> the page's zone
MIN_TRK = 30  # catch-and-shoot and pull-up attempts each, pooled over seasons, for a player's own ratio
MIN_TRK_SEASON = 30  # the same in each season, for the between-season check
NBA_TEAM = {"CHA": "CHO", "BKN": "BRK", "PHX": "PHO"}  # NBA.com's codes where Basketball-Reference's differ
WATCH = {  # players #27 asked about, stars, and spot-up shooters
    "wembavi01": "Wembanyama", "davisan02": "Davis", "jokicni01": "Jokic", "gilgesh01": "Gilgeous-Alexander",
    "antetgi01": "Antetokounmpo", "doncilu01": "Doncic", "curryst01": "Curry", "edwaran01": "Edwards",
    "tatumja01": "Tatum", "brunsja01": "Brunson", "goberru01": "Gobert", "hausesa01": "Hauser",
    "robindu01": "D. Robinson", "hieldbu01": "Hield", "kennalu01": "Kennard", "thompkl01": "K. Thompson",
}
RNG = np.random.default_rng(34)


# ---------------------------------------------------------------- rim and short twos

def _fit(args):
    n, a, u, c = args
    prof, nuis = model.profile(model.Player(n, a, u, c))
    return model.fine(prof), nuis


def fit_players(rows, pool):
    res = list(pool.map(_fit, rows, chunksize=2))
    return np.array([r[0] for r in res]), [r[1] for r in res]


MIN_HALF = 100  # shots in the zone in each half, for a player to be in a split check


def quantiles(x):
    return {q: float(np.quantile(x, q)) for q in (0.05, 0.25, 0.5, 0.75, 0.95)}


def corr(x, y):
    return float(np.corrcoef(x, y)[0, 1]) if min(np.std(x), np.std(y)) > 1e-9 else None


def pbp(by, pool):
    """The model on real games: overdispersion, pooled mu and tau, per-player estimates, and the checks."""
    zc = data.counts(by)
    gaps = data.offsets(by, zc)
    el = data.eligible(zc)
    out, rows_csv = {}, []
    for z, players in el.items():
        pids = sorted(players)
        res = {"players": len(pids), "home_gap_logit": gaps[z]}
        sums = np.zeros(4)
        for pid in pids:
            n, a, u, _ = data.arrays(players[pid])
            sums += (*phi(n, a, u), *phi_fg(n, a, u))
        res["phi"], res["phi_fg"] = sums[0] / sums[1], sums[2] / sums[3]
        ast = np.array([sum(players[p]["a"]) / max(sum(players[p]["a"]) + sum(players[p]["u"]), 1) for p in pids])
        fits = {}
        for label, with_c in (("plain", False), ("offset", True)):
            rows = []
            for pid in pids:
                n, a, u, c = data.arrays(players[pid])
                rows.append((n, a, u, c if with_c else None))
            prof, nuis = fit_players(rows, pool)
            e = model.eb(prof)
            mean, lo, hi = model.summarise(e["post"])
            mles = [model.mle(p) for p in prof]
            fits[label] = (e, mean, lo, hi, mles, nuis)
            res[label] = {"mu": e["mu"], "tau": e["tau"], "lr_vs_tau0": e["lr_vs_tau0"],
                          "mu_at_grid_cap": e["mu"] >= 0.44, "tau_at_grid_cap": e["tau"] >= model.TAUS[-1] - 1e-9,
                          "mle_at_edge": float(np.mean([m[0] in (model.FINE[0], model.FINE[-1]) for m in mles])),
                          "median_kappa": float(np.median([q["kappa"] for q in nuis])),
                          "post_quantiles": quantiles(mean), "mle_quantiles": quantiles([m[0] for m in mles]),
                          "corr_post_assisted_share": corr(mean, ast)}
        # Does the offset move players? (the selection check)
        res["plain_vs_offset"] = {"mle_corr": corr([m[0] for m in fits["plain"][4]], [m[0] for m in fits["offset"][4]]),
                                  "post_corr": corr(fits["plain"][1], fits["offset"][1])}
        # Each player fitted on two halves of his games, each half pooled on its own: odd vs even games
        # (neighbouring games, same role, on both sides) and the first two seasons vs the last two.
        splits = {"odd_even": lambda r, i: i % 2,
                  "seasons": lambda r, i: (np.asarray(r["season"]) >= 2026).astype(int)}
        for split, side in splits.items():
            split_profs = {}
            for label, with_c in (("plain", False), ("offset", True)):
                keep, halves = [], ([], [])
                for pid in pids:
                    r = players[pid]
                    idx = np.arange(len(r["n"]))
                    h = side(r, idx)
                    if min(np.asarray(r["n"])[h == k].sum() for k in (0, 1)) < MIN_HALF:
                        continue
                    keep.append(pid)
                    for k in (0, 1):
                        n, a, u, c = data.arrays(r, idx[h == k])
                        halves[k].append((n, a, u, c if with_c else None))
                profs = [fit_players(rows, pool)[0] for rows in halves]
                mle_h = [[model.mle(p)[0] for p in prof] for prof in profs]
                post_h = [model.summarise(model.eb(prof)["post"])[0] for prof in profs]
                res[f"{split}_{label}"] = {"players": len(keep), "mle_corr": corr(*mle_h), "post_corr": corr(*post_h)}
                split_profs[label] = profs
            # The same prior on both fits, so a change between plain and offsets isn't the pooling's doing:
            # each full fit's pooled (mu, tau), and one near the league's.
            priors = {"plain_fit_prior": (res["plain"]["mu"], res["plain"]["tau"]),
                      "offset_fit_prior": (res["offset"]["mu"], res["offset"]["tau"]), "prior_0.20_0.08": (0.20, 0.08)}
            res[f"{split}_same_prior"] = {
                name: {label: corr(*[model.summarise(model.posterior(p, mu, max(tau, 0.005)))[0] for p in profs])
                       for label, profs in split_profs.items()}
                for name, (mu, tau) in priors.items()}
        out[z] = res
        e, mean, lo, hi, mles, nuis = fits["offset"]
        for i, pid in enumerate(pids):
            r = players[pid]
            rows_csv.append({"zone": z, "player": pid, "games": len(r["n"]), "fga": int(sum(r["n"])),
                             "fg": round((sum(r["a"]) + sum(r["u"])) / sum(r["n"]), 3),
                             "assisted_share_of_makes": round(float(ast[i]), 3),
                             "f_mle": mles[i][0], "f_mle_lo90": mles[i][1], "f_mle_hi90": mles[i][2],
                             "f_post": round(float(mean[i]), 3), "f_post_lo90": float(lo[i]),
                             "f_post_hi90": float(hi[i]), "f_post_plain": round(float(fits["plain"][1][i]), 3),
                             "kappa": round(nuis[i]["kappa"], 1)})
    return out, rows_csv


# ---------------------------------------------------------------- long twos and threes

def _key(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower().replace(".", "").replace("'", "")
    t = [x for x in s.split() if x not in ("jr", "sr", "ii", "iii", "iv")]
    return t[0][0], " ".join(t[1:])


def match(rows, games, names):
    """{NBA.com name: player id} for one season: full name from data/players.json first, then initial and
    surname from the box scores, narrowed by team and then by games played. Unmatched names are left out."""
    full = defaultdict(set)
    for pid, n in names.items():
        full[re.sub(r"[^a-z ]", "", unicodedata.normalize("NFKD", n).encode("ascii", "ignore").decode().lower())].add(pid)
    short, teams, gp = defaultdict(set), defaultdict(set), defaultdict(int)
    for g in games:
        for pid, p in g["players"].items():
            short[_key(p["name"])].add(pid)
            teams[pid].add(p["team"])
            gp[pid] += 1
    out, missed, loose = {}, [], []
    for r in rows:
        name = r["PLAYER"]
        plain = re.sub(r"[^a-z ]", "", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower())
        cand = {p for p in full.get(plain, ()) if p in gp}
        if len(cand) != 1:
            cand = short.get(_key(name), set())
            if len(cand) > 1:
                cand = {p for p in cand if NBA_TEAM.get(r["TEAM"], r["TEAM"]) in teams[p]} or cand
            if len(cand) > 1:
                want = int(r["GP"])
                cand = {min(cand, key=lambda p: abs(gp[p] - want))}
                pick = next(iter(cand))
                if abs(gp[pick] - want) > 3:
                    loose.append(f"{name} -> {pick} ({gp[pick]} games here, {want} on NBA.com)")
        if cand:
            out[name] = next(iter(cand))
        else:
            missed.append(name)
    return out, missed, loose


def tracking_counts(by, names):
    """{kind: {player: {season: [catch made, catch att, pull made, pull att]}}} and the names not matched
    (or matched only loosely, by games played)."""
    out = {k: defaultdict(dict) for k in KINDS}
    missed, loose = {}, {}
    for season, end in TRACKING_SEASONS.items():
        folder = RAW / season
        texts = {f: (folder / f).read_text(encoding="utf-8") for f in ("player-catch-shoot.txt", "player-pull-up.txt")}
        catch = tracking.players(texts["player-catch-shoot.txt"], "player-catch-shoot.txt")
        pull = tracking.players(texts["player-pull-up.txt"], "player-pull-up.txt")
        rows = tracking.read_table(texts["player-catch-shoot.txt"], "player-catch-shoot.txt")
        rows += [r for r in tracking.read_table(texts["player-pull-up.txt"], "player-pull-up.txt") if r["PLAYER"] not in catch]
        ids, missed[season], loose[season] = match(rows, by[end], names)
        for name, pid in ids.items():
            for kind in KINDS:
                cm, ca = catch.get(name, {kind: (0, 0)})[kind]
                um, ua = pull.get(name, {kind: (0, 0)})[kind]
                out[kind][pid][season] = [cm, ca, um, ua]
    return out, missed, loose


def log_ratio(cm, ca, um, ua):
    """log(pull-up FG% / catch FG%) and its sampling variance (half a make added to each, to keep 0 finite)."""
    r = np.log((um + 0.5) / (ua + 1)) - np.log((cm + 0.5) / (ca + 1))
    v = 1 / (um + 0.5) - 1 / (ua + 1) + 1 / (cm + 0.5) - 1 / (ca + 1)
    return r, v


def eb_normal(r, v):
    """mu and tau of r_i ~ N(mu, tau^2 + v_i) by maximum likelihood, the log-likelihood gain over tau = 0,
    and each player's posterior mean and sd."""
    def nll(p):
        mu, lt = p
        s = np.exp(2 * lt) + v
        return 0.5 * np.sum(np.log(s) + (r - mu) ** 2 / s)
    best = min((minimize(nll, [np.average(r, weights=1 / v), lt]) for lt in (-4, -2, -1)), key=lambda x: x.fun)
    mu, tau = best.x[0], float(np.exp(best.x[1]))
    mu0 = np.average(r, weights=1 / v)
    gain = nll([mu0, -30]) - best.fun
    if tau < 1e-4:
        tau = 0.0
    post, sd = shrink(r, v, mu, tau)
    return float(mu), tau, float(gain), post, sd


def shrink(r, v, mu, tau):
    if not tau:
        return np.full(len(r), mu), np.zeros(len(r))
    w = (1 / v) / (1 / v + 1 / tau ** 2)
    return w * r + (1 - w) * mu, np.sqrt(1 / (1 / v + 1 / tau ** 2))


def tau_upper(r, v, level=1.353):
    """The largest tau whose profile log-likelihood (mu maximised) is within `level` of the best: an upper
    likelihood bound on the true spread, about one-sided 95% (the best tau can sit on 0, a boundary)."""
    def prof(tau):
        s = tau ** 2 + v
        mu = np.sum(r / s) / np.sum(1 / s)
        return -0.5 * np.sum(np.log(s) + (r - mu) ** 2 / s)
    taus = np.linspace(0, 0.6, 1201)
    ll = np.array([prof(t) for t in taus])
    return float(taus[ll >= ll.max() - level].max())


def tracking_part(by, names, league):
    counts, missed, loose = tracking_counts(by, names)
    res, rows_csv, own, own_hi = {"unmatched": missed, "matched_by_games_played_only": loose}, [], {}, {}
    for kind, players in counts.items():
        pooled = {pid: np.sum(list(s.values()), axis=0) for pid, s in players.items()}
        pids = sorted(p for p, c in pooled.items() if c[1] >= MIN_TRK and c[3] >= MIN_TRK)
        r, v = log_ratio(*np.array([pooled[p] for p in pids]).T)
        mu, tau, gain, post, sd = eb_normal(r, v)
        R = league[KINDS[kind]]["pull_up_over_catch"]  # today's league ratio (Mantel-Haenszel)
        f_today = 1 - R
        f_own = 1 - R * np.exp(post - mu)  # his shrunk ratio, centred on today's league value
        own[KINDS[kind]] = dict(zip(pids, f_own))
        tau_hi = tau_upper(r, v)
        post_hi, _ = shrink(r, v, mu, tau_hi)
        own_hi[KINDS[kind]] = dict(zip(pids, 1 - R * np.exp(post_hi - mu)))
        k = {"players": len(pids), "mu_log_ratio": mu, "ratio_at_mu": float(np.exp(mu)),
             "league_ratio_today": R, "f_today": f_today, "tau_log_ratio": tau, "tau_log_ratio_upper": tau_hi, "loglik_gain_vs_tau0": gain,
             # True f if the spread were at its upper bound (5th and 95th percentile), against what shrunk
             # estimates at that spread could show (f_own_at_upper_tau_quantiles).
             "true_f_at_upper_tau_5_95": [float(1 - R * np.exp(1.645 * tau_hi)), float(1 - R * np.exp(-1.645 * tau_hi))],
             "median_shrink_weight_at_upper_tau": float(np.median((1 / v) / (1 / v + 1 / tau_hi ** 2))) if tau_hi else 0.0,
             "median_sampling_sd": float(np.median(np.sqrt(v))),
             "f_own_quantiles": {q: float(np.quantile(f_own, q)) for q in (0.05, 0.25, 0.5, 0.75, 0.95)},
             "f_own_at_upper_tau_quantiles": {q: float(np.quantile(1 - R * np.exp(post_hi - mu), q)) for q in (0.05, 0.25, 0.5, 0.75, 0.95)},
             "f_raw_quantiles": {q: float(np.quantile(1 - R * np.exp(r - mu), q)) for q in (0.05, 0.25, 0.5, 0.75, 0.95)}}
        # Between seasons: players with enough of both kinds in each season on their own.
        both = [p for p in players if all(s in players[p] and players[p][s][1] >= MIN_TRK_SEASON
                                          and players[p][s][3] >= MIN_TRK_SEASON for s in TRACKING_SEASONS)]
        if len(both) >= 10:
            r1, v1 = log_ratio(*np.array([players[p]["2025-26"] for p in both]).T)
            r2, v2 = log_ratio(*np.array([players[p]["2026-27"] for p in both]).T)
            k["between_seasons"] = {
                "players": len(both), "corr": float(np.corrcoef(r1, r2)[0, 1]),
                # The correlation if the spread were at its upper bound, and the noise in a correlation of this
                # many players: when the first is well inside the second, the check can't tell the two apart.
                "expected_corr_at_upper_tau": float(tau_hi ** 2 / np.sqrt((tau_hi ** 2 + v1.mean()) * (tau_hi ** 2 + v2.mean()))),
                "corr_se_if_no_spread": float(1 / np.sqrt(len(both) - 1))}
        k["simulation"] = simulate_tracking(np.array([pooled[p] for p in pids]), mu, tau)
        res[kind] = k
        for i, p in enumerate(pids):
            cm, ca, um, ua = pooled[p]
            rows_csv.append({"kind": kind, "player": p, "name": names.get(p, ""), "catch_fgm": cm, "catch_fga": ca,
                             "pull_fgm": um, "pull_fga": ua, "ratio_raw": round(float(np.exp(r[i])), 3),
                             "ratio_shrunk": round(float(np.exp(post[i])), 3),
                             "f_own": round(float(f_own[i]), 3),
                             "f_own_lo90": round(float(1 - R * np.exp(post[i] + 1.645 * sd[i] - mu)), 3),
                             "f_own_hi90": round(float(1 - R * np.exp(post[i] - 1.645 * sd[i] - mu)), 3)})
    return res, rows_csv, own, own_hi


def simulate_tracking(c, mu, tau, reps=20):
    """With the real attempts and catch FG%, true log ratios drawn from N(mu, tau^2) (and a world with
    tau = 0): does eb_normal find tau, and do the shrunk values track the truth?"""
    out = {}
    for label, t in (("tau as estimated", tau), ("tau 0", 0.0)):
        got = []
        for _ in range(reps):
            truth = RNG.normal(mu, t, len(c))
            pc = np.clip((c[:, 0] + 0.5) / (c[:, 1] + 1), 0.05, 0.95)
            pu = np.clip(pc * np.exp(truth), 0.02, 0.98)
            cm, um = RNG.binomial(c[:, 1], pc), RNG.binomial(c[:, 3], pu)
            r, v = log_ratio(cm, c[:, 1], um, c[:, 3])
            m, tt, gain, post, sd = eb_normal(r, v)
            # With tau found to be 0 the intervals have no width, so coverage counts only runs where it isn't.
            cover = np.mean(np.abs(post - truth) <= 1.645 * sd) if tt else np.nan
            got.append((tt, np.corrcoef(post, truth)[0, 1] if t and np.std(post) > 0 else np.nan,
                        np.sqrt(np.mean((post - truth) ** 2)), np.sqrt(np.mean((m - truth) ** 2)),
                        np.sqrt(np.mean((mu - truth) ** 2)), cover))
        g = np.array(got, dtype=float)
        out[label] = {"tau_true": t, "tau_found_mean": float(g[:, 0].mean()), "tau_found_p90": float(np.quantile(g[:, 0], 0.9)),
                      "corr_post_truth": None if not t else float(np.nanmean(g[:, 1])),
                      "rmse_post": float(g[:, 2].mean()), "rmse_fitted_mu": float(g[:, 3].mean()),
                      "rmse_true_mu": float(g[:, 4].mean()), "share_of_runs_tau_found_0": float(np.mean(g[:, 0] == 0)),
                      "coverage90_when_tau_found": (None if not t or np.all(np.isnan(g[:, 5]))
                                                    else float(np.nanmean(g[:, 5])))}
    return out


# ---------------------------------------------------------------- what it would change

def credit(games, shares, own):
    """Like stats.assist_credit, with the shooter's own f where `own` has one for the zone."""
    out = defaultdict(lambda: [0.0, 0.0])
    for g in games:
        for shot in g.get("shots", ()):
            shooter, value, made, distance, _, passer = shot.split("|")
            z = stats.zone(value, distance)
            if made != "1" or not passer or z is None:
                continue
            f = max(0.0, own.get(z, {}).get(shooter, shares[z]["f"]))  # floored at 0, as the page's f is
            c = f * int(value)
            out[passer][0] += c
            out[shooter][1] += c
    return out


def ranked(games, names, shares, own):
    """Qualified season rows with PAA with assists per game today and with `own` shares, and both ranks."""
    _, rows = stats.season(games, names, shares=shares)
    mine = credit(games, shares, own)
    q = [r for r in rows if r["qualified"]]
    for r in q:
        got, given = mine.get(r["id"], (0.0, 0.0))
        r["paa_own_pg"] = (r["paa"] + got - given) / r["gp"]
        r["delta_pg"] = r["paa_own_pg"] - r["paa_ast_pg"]
    today = {r["id"]: i for i, r in enumerate(sorted(q, key=lambda r: -r["paa_ast_pg"]), 1)}
    theirs = {r["id"]: i for i, r in enumerate(sorted(q, key=lambda r: -r["paa_own_pg"]), 1)}
    for r in q:
        r["rank_today"], r["rank_own"] = today[r["id"]], theirs[r["id"]]
    return q


def impact(by, shares, own, names):
    """PAA with assists per game, today's shares vs each finisher's own (long twos and threes only), for last
    season and this one so far. Returns aggregates (committed) and per-player results (kept local: they come
    from each player's NBA.com tracking ratio, and only league numbers from those tables go in git)."""
    public, local, rows_csv = {}, {}, []
    for end in sorted(by)[-2:]:
        q = ranked(by[end], names, shares, own)
        d = np.array([r["delta_pg"] for r in q])
        moves = [abs(r["rank_today"] - r["rank_own"]) for r in q]
        public[trades.label(end)] = {
            "qualified": len(q), "abs_delta_pg_median": float(np.median(np.abs(d))),
            "abs_delta_pg_p90": float(np.quantile(np.abs(d), 0.9)), "abs_delta_pg_max": float(np.abs(d).max()),
            "rank_moves_median": float(np.median(moves)), "rank_moves_max": int(max(moves))}

        def row(r):
            return {"name": r["name"], "paa_ast_pg_today": round(r["paa_ast_pg"], 2), "paa_own_pg": round(r["paa_own_pg"], 2),
                    "rank_today": r["rank_today"], "rank_own": r["rank_own"]}
        local[trades.label(end)] = {
            "watch": {WATCH[r["id"]]: row(r) for r in q if r["id"] in WATCH},
            "keeps_more": [row(r) for r in sorted(q, key=lambda r: -r["delta_pg"])[:10]],
            "keeps_less": [row(r) for r in sorted(q, key=lambda r: r["delta_pg"])[:10]]}
        for r in q:
            rows_csv.append({"season": trades.label(end), "player": r["id"], "name": r["name"], "gp": r["gp"],
                             "paa_pg": round(r["paa_pg"], 3), "paa_ast_pg_today": round(r["paa_ast_pg"], 3),
                             "paa_own_pg": round(r["paa_own_pg"], 3), "delta_pg": round(r["delta_pg"], 3),
                             "rank_today": r["rank_today"], "rank_own": r["rank_own"]})
    return public, local, rows_csv


def rim_at_stake(by, shares, names, values=(0.10, 0.30)):
    """What is at stake at the rim and on short twos for the watched players: their PAA with assists per
    game and rank if their own f there were each of `values` instead of the league's (play-by-play only)."""
    out = {}
    for end in sorted(by)[-2:]:
        season = {}
        for v in values:
            own = {z: {pid: v for pid in WATCH} for z in data.PBP_ZONES}
            for r in ranked(by[end], names, shares, own):
                if r["id"] in WATCH:
                    w = season.setdefault(WATCH[r["id"]], {"today": round(r["paa_ast_pg"], 2), "rank_today": r["rank_today"]})
                    w[f"f_{v:.2f}"] = round(r["paa_own_pg"], 2)
                    w[f"rank_{v:.2f}"] = r["rank_own"]
        out[trades.label(end)] = season
    return out


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    by, tracking_json, _ = trades.load()
    names = json.loads((trades.DATA / "players.json").read_text(encoding="utf-8"))
    OUT.mkdir(exist_ok=True)
    summary, local = {}, {}
    with ProcessPoolExecutor() as pool:
        summary["pbp"], rows = pbp(by, pool)
    write_csv(OUT / "pbp_players.csv", rows)
    shares = stats.assist_shares([by[e] for e in sorted(by)[-2:]], tracking_json)  # as the page works them out
    summary["shares_today"] = {z: round(s["f"], 3) for z, s in shares.items()}
    summary["rim_at_stake"] = rim_at_stake(by, shares, names)
    summary["tracking"], rows, own, own_hi = tracking_part(by, names, shares)
    write_csv(OUT / "tracking_players.csv", rows)
    summary["impact"], local["impact"], rows = impact(by, shares, own, names)
    write_csv(OUT / "impact.csv", rows)
    # Each player's tracking ratio shrunk with tau at its upper bound: the most the estimates could move.
    summary["impact_at_upper_tau"], local["impact_at_upper_tau"], rows = impact(by, shares, own_hi, names)
    write_csv(OUT / "impact_at_upper_tau.csv", rows)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, default=float), encoding="utf-8")
    (OUT / "local.json").write_text(json.dumps(local, indent=1, default=float, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=1, default=float))


if __name__ == "__main__":
    sys.exit(main())
