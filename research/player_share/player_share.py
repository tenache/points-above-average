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


def pbp(by, pool):
    """The model on real games: overdispersion, pooled mu and tau, per-player estimates, and the checks."""
    zc = data.counts(by)
    gaps = data.offsets(by, zc)
    el = data.eligible(zc)
    out, rows_csv = {}, []
    for z, players in el.items():
        pids = sorted(players)
        res = {"players": len(pids), "home_gap_logit": gaps[z]}
        num = den = 0.0
        for pid in pids:
            n, a, u, _ = data.arrays(players[pid])
            from research.player_share.simulate import phi
            x, y = phi(n, a, u)
            num, den = num + x, den + y
        res["phi"] = num / den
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
                          "mle_at_edge": float(np.mean([m[0] in (model.FINE[0], model.FINE[-1]) for m in mles])),
                          "median_kappa": float(np.median([q["kappa"] for q in nuis])),
                          "post_sd_across_players": float(np.std(mean))}
        # Does the offset move players? (the selection check)
        res["offset_vs_plain_mle_corr"] = float(np.corrcoef([m[0] for m in fits["plain"][4]],
                                                            [m[0] for m in fits["offset"][4]])[0, 1])
        # Odd vs even games, each half pooled on its own.
        halves = []
        for h in (0, 1):
            rows = []
            for pid in pids:
                idx = np.arange(len(players[pid]["n"]))
                n, a, u, c = data.arrays(players[pid], idx[idx % 2 == h])
                rows.append((n, a, u, c))
            prof, _ = fit_players(rows, pool)
            halves.append(prof)
        mle_h = [np.array([model.mle(p)[0] for p in prof]) for prof in halves]
        res["odd_even_mle_corr"] = float(np.corrcoef(*mle_h)[0, 1])
        post_h = [model.summarise(model.eb(p)["post"])[0] for p in halves]
        res["odd_even_post_corr"] = (float(np.corrcoef(*post_h)[0, 1])
                                     if min(np.std(p) for p in post_h) > 1e-9 else None)
        out[z] = res
        e, mean, lo, hi, mles, nuis = fits["offset"]
        for i, pid in enumerate(pids):
            r = players[pid]
            rows_csv.append({"zone": z, "player": pid, "games": len(r["n"]), "fga": int(sum(r["n"])),
                             "fg": round((sum(r["a"]) + sum(r["u"])) / sum(r["n"]), 3),
                             "assisted_share_of_makes": round(sum(r["a"]) / max(sum(r["a"]) + sum(r["u"]), 1), 3),
                             "f_mle": mles[i][0], "f_mle_lo90": mles[i][1], "f_mle_hi90": mles[i][2],
                             "f_post": round(float(mean[i]), 3), "f_post_lo90": float(lo[i]),
                             "f_post_hi90": float(hi[i]), "kappa": round(nuis[i]["kappa"], 1)})
    return out, rows_csv


# ---------------------------------------------------------------- long twos and threes

def _key(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower().replace(".", "").replace("'", "")
    t = [x for x in s.split() if x not in ("jr", "sr", "ii", "iii", "iv")]
    return t[0][0], " ".join(t[1:])


def _full(name):
    return " ".join(_key(name)[1:]) + "|" + unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()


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
    out, missed = {}, []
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
        if cand:
            out[name] = next(iter(cand))
        else:
            missed.append(name)
    return out, missed


def tracking_counts(by, names):
    """{kind: {player: {season: [catch made, catch att, pull made, pull att]}}} and the names not matched."""
    out = {k: defaultdict(dict) for k in KINDS}
    missed = {}
    for season, end in TRACKING_SEASONS.items():
        folder = RAW / season
        texts = {f: (folder / f).read_text(encoding="utf-8") for f in ("player-catch-shoot.txt", "player-pull-up.txt")}
        catch = tracking.players(texts["player-catch-shoot.txt"], "player-catch-shoot.txt")
        pull = tracking.players(texts["player-pull-up.txt"], "player-pull-up.txt")
        rows = tracking.read_table(texts["player-catch-shoot.txt"], "player-catch-shoot.txt")
        rows += [r for r in tracking.read_table(texts["player-pull-up.txt"], "player-pull-up.txt") if r["PLAYER"] not in catch]
        ids, missed[season] = match(rows, by[end], names)
        for name, pid in ids.items():
            for kind in KINDS:
                cm, ca = catch.get(name, {kind: (0, 0)})[kind]
                um, ua = pull.get(name, {kind: (0, 0)})[kind]
                out[kind][pid][season] = [cm, ca, um, ua]
    return out, missed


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
    """The largest tau whose profile log-likelihood (mu maximised) is within `level` of the best:
    a one-sided 95% (two-sided 90%) likelihood bound on the true spread."""
    def prof(tau):
        s = tau ** 2 + v
        mu = np.sum(r / s) / np.sum(1 / s)
        return -0.5 * np.sum(np.log(s) + (r - mu) ** 2 / s)
    taus = np.linspace(0, 0.6, 1201)
    ll = np.array([prof(t) for t in taus])
    return float(taus[ll >= ll.max() - level].max())


def tracking_part(by, names, league):
    counts, missed = tracking_counts(by, names)
    res, rows_csv, own, own_hi = {"unmatched": missed}, [], {}, {}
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
             "league_ratio_today": R, "f_today": f_today, "tau_log_ratio": tau, "tau_log_ratio_upper90": tau_hi, "loglik_gain_vs_tau0": gain,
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
            k["between_seasons"] = {"players": len(both), "corr": float(np.corrcoef(r1, r2)[0, 1]),
                                    "expected_corr_if_tau_is_real": float(tau ** 2 / np.sqrt((tau ** 2 + v1.mean()) * (tau ** 2 + v2.mean())))}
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
            cover = np.mean(np.abs(post - truth) <= 1.645 * sd)
            got.append((tt, np.corrcoef(post, truth)[0, 1] if t and np.std(post) > 0 else np.nan,
                        np.sqrt(np.mean((post - truth) ** 2)), np.sqrt(np.mean((m - truth) ** 2)), cover))
        g = np.array(got, dtype=float)
        out[label] = {"tau_true": t, "tau_found_mean": float(g[:, 0].mean()), "tau_found_p90": float(np.quantile(g[:, 0], 0.9)),
                      "corr_post_truth": None if not t else float(np.nanmean(g[:, 1])),
                      "rmse_post": float(g[:, 2].mean()), "rmse_league": float(g[:, 3].mean()),
                      "coverage90": float(g[:, 4].mean())}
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
            f = own.get(z, {}).get(shooter, shares[z]["f"])
            c = f * int(value)
            out[passer][0] += c
            out[shooter][1] += c
    return out


def impact(by, tracking_json, own, names):
    """PAA with assists per game, today's shares vs each finisher's own (long twos and threes only),
    for last season and this one so far. Shares come from the two seasons, as the page works them out."""
    ends = sorted(by)[-2:]
    shares = stats.assist_shares([by[e] for e in ends], tracking_json)
    out, rows_csv = {}, []
    for end in ends:
        games = by[end]
        league, rows = stats.season(games, names, shares=shares)
        mine = credit(games, shares, own)
        q = [r for r in rows if r["qualified"]]
        for r in q:
            got, given = mine.get(r["id"], (0.0, 0.0))
            r["paa_own_pg"] = (r["paa"] + got - given) / r["gp"]
            r["delta_pg"] = r["paa_own_pg"] - r["paa_ast_pg"]
        rank_today = {r["id"]: i for i, r in enumerate(sorted(q, key=lambda r: -r["paa_ast_pg"]), 1)}
        rank_own = {r["id"]: i for i, r in enumerate(sorted(q, key=lambda r: -r["paa_own_pg"]), 1)}
        d = np.array([r["delta_pg"] for r in q])
        out[trades.label(end)] = {
            "qualified": len(q), "abs_delta_pg_median": float(np.median(np.abs(d))),
            "abs_delta_pg_p90": float(np.quantile(np.abs(d), 0.9)), "abs_delta_pg_max": float(np.abs(d).max()),
            "rank_moves_median": float(np.median([abs(rank_today[i] - rank_own[i]) for i in rank_today])),
            "rank_moves_max": int(max(abs(rank_today[i] - rank_own[i]) for i in rank_today)),
            "watch": {WATCH[r["id"]]: {"paa_ast_pg_today": round(r["paa_ast_pg"], 2), "paa_own_pg": round(r["paa_own_pg"], 2),
                                       "rank_today": rank_today[r["id"]], "rank_own": rank_own[r["id"]]}
                      for r in q if r["id"] in WATCH},
        }
        for r in q:
            rows_csv.append({"season": trades.label(end), "player": r["id"], "name": r["name"], "gp": r["gp"],
                             "paa_pg": round(r["paa_pg"], 3), "paa_ast_pg_today": round(r["paa_ast_pg"], 3),
                             "paa_own_pg": round(r["paa_own_pg"], 3), "delta_pg": round(r["delta_pg"], 3),
                             "rank_today": rank_today[r["id"]], "rank_own": rank_own[r["id"]]})
    return out, shares, rows_csv


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    by, tracking_json, _ = trades.load()
    names = json.loads((trades.DATA / "players.json").read_text(encoding="utf-8"))
    OUT.mkdir(exist_ok=True)
    summary = {}
    with ProcessPoolExecutor() as pool:
        summary["pbp"], rows = pbp(by, pool)
    write_csv(OUT / "pbp_players.csv", rows)
    ends = sorted(by)[-2:]
    shares = stats.assist_shares([by[e] for e in ends], tracking_json)
    summary["tracking"], rows, own, own_hi = tracking_part(by, names, shares)
    write_csv(OUT / "tracking_players.csv", rows)
    summary["impact"], shares, rows = impact(by, tracking_json, own, names)
    write_csv(OUT / "impact.csv", rows)
    # The most the data allows: each player's tracking ratio shrunk with tau at its upper bound.
    summary["impact_at_upper_tau"], _, rows = impact(by, tracking_json, own_hi, names)
    write_csv(OUT / "impact_at_upper_tau.csv", rows)
    summary["shares_today"] = {z: round(s["f"], 3) for z, s in shares.items()}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, default=float), encoding="utf-8")
    print(json.dumps(summary, indent=1, default=float))


if __name__ == "__main__":
    sys.exit(main())
