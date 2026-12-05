"""Issue #27: what players who changed teams say about assist credit.

Run from the repo root:  python3 -m research.trades.trades
Writes research/trades/out/*.csv and summary.json, and prints the findings' numbers.

Two kinds of move, from the saved play-by-play (2025-26 complete, 2026-27 so far):
- midseason 2025-26: a player who played for two teams in the season (most around the 5 Feb deadline);
- offseason: his main team in 2025-26 differs from his main team in 2026-27.

No minutes or lineups exist in the data, so everything is per game, per team game or per attempt.
"""

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

from paa import stats

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
OUT = Path(__file__).resolve().parent / "out"
LAST, THIS = "2025-26", "2026-27"
# Team-level midseason windows: before the deadline week, and once the deadline's arrivals had debuted.
DEADLINE_BEFORE, DEADLINE_AFTER = "20260204", "20260212"
MIN_ATT_BEFORE, MIN_ATT_AFTER_MID, MIN_ATT_AFTER_OFF = 100, 100, 60
BOOT = 4000
RNG = np.random.default_rng(27)


def season_of(gid):
    return LAST if gid < "20260701" else THIS


def load():
    games = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((DATA / "games").glob("*.json"))]
    regular = set(json.loads((DATA / "seasons" / "2026.json").read_text(encoding="utf-8"))["regular_season"])
    games = [g for g in games if season_of(g["id"]) == THIS or g["id"] in regular]
    tracking = [json.loads((DATA / "tracking" / f"{s}.json").read_text(encoding="utf-8")) for s in (LAST, THIS)]
    names = json.loads((DATA / "players.json").read_text(encoding="utf-8"))
    return games, tracking, names


# ---------------------------------------------------------------- per player and team, any set of games

def blank():
    return {"gp": 0, "att": 0, "pts": 0, "fga": 0, "fgm": 0, "ast_fgm": 0, "ast_pts": 0, "unast_fga": 0,
            "charge": 0.0, "credit": 0.0, "assists": 0,
            **{f"{k}_{z}": 0 for z in stats.ZONES for k in ("fga", "fgm", "afgm")}}


def tally(games, shares):
    """{(player, team): counts} over these games, from box lines and shots."""
    out = defaultdict(blank)
    for g in games:
        team_of = {pid: p["team"] for pid, p in g["players"].items()}
        for pid, p in g["players"].items():
            r = out[(pid, p["team"])]
            r["gp"] += 1
            r["att"] += p["att"]
            r["pts"] += p["pts"]
        for shot in g["shots"]:
            shooter, value, made, distance, _, passer = shot.split("|")
            team = team_of.get(shooter)
            if team is None:
                continue
            r = out[(shooter, team)]
            z = stats.zone(value, distance)
            r["fga"] += 1
            if z:
                r[f"fga_{z}"] += 1
            if made != "1":
                continue
            r["fgm"] += 1
            if z:
                r[f"fgm_{z}"] += 1
            if passer:
                r["ast_fgm"] += 1
                r["ast_pts"] += int(value)
                if z:
                    r[f"afgm_{z}"] += 1
                    credit = shares[z]["f"] * int(value)
                    r["charge"] += credit
                    q = out[(passer, team)]
                    q["credit"] += credit
                q2 = out[(passer, team)]
                q2["assists"] += 1
    return out


def team_totals(games):
    """{team: [team games, assisted points, assists, made FG, FGA, points]} over these games."""
    out = defaultdict(lambda: [0, 0, 0, 0, 0, 0])
    for g in games:
        team_of = {pid: p["team"] for pid, p in g["players"].items()}
        for t in (g["home"], g["away"]):
            out[t][0] += 1
        for p in g["players"].values():
            out[p["team"]][5] += p["pts"]
        for shot in g["shots"]:
            shooter, value, made, _, _, passer = shot.split("|")
            t = team_of.get(shooter)
            if t is None:
                continue
            out[t][4] += 1
            if made == "1":
                out[t][3] += 1
                if passer:
                    out[t][1] += int(value)
                    out[t][2] += 1
    return out


def league_rate(games):
    """League numbers for drift: assisted points per team game, assisted share of makes, points per attempt."""
    tt = team_totals(games)
    tg = sum(v[0] for v in tt.values())
    return {"ast_pts_per_tg": sum(v[1] for v in tt.values()) / tg,
            "ast_share": sum(v[2] for v in tt.values()) / sum(v[3] for v in tt.values()),
            "ppa": stats.league_average(games)}


def measures(r, ppa):
    """A stint's numbers from its counts. ppa: the league's points per attempt for its season."""
    paa = r["pts"] - ppa * r["att"]
    m = {"gp": r["gp"], "att": r["att"], "pts": r["pts"], "paa": paa,
         "paa_pa": paa / r["att"] if r["att"] else None,
         "paa_pg": paa / r["gp"] if r["gp"] else None,
         "ast_share": r["ast_fgm"] / r["fgm"] if r["fgm"] else None,
         "ast_pts_per100": 100 * r["ast_pts"] / r["fga"] if r["fga"] else None,
         "ast_pts_pg": r["ast_pts"] / r["gp"] if r["gp"] else None,
         "charge_pg": r["charge"] / r["gp"] if r["gp"] else None,
         "credit_pg": r["credit"] / r["gp"] if r["gp"] else None,
         "fga": r["fga"]}
    for z in stats.ZONES:
        fga, fgm, a = r[f"fga_{z}"], r[f"fgm_{z}"], r[f"afgm_{z}"]
        m[f"ast_share_{z}"] = a / fgm if fgm else None
        m[f"fg_{z}"] = fgm / fga if fga else None
        m[f"fga_{z}"] = fga
    return m


def teammates_passing(games, team, pid):
    """Assisted share of his teammates' makes (his own shots and passes to him left out), in these games."""
    made = assisted = 0
    for g in games:
        if pid not in g["players"] or g["players"][pid]["team"] != team:
            continue
        team_of = {q: p["team"] for q, p in g["players"].items()}
        for shot in g["shots"]:
            shooter, _, ok, _, _, passer = shot.split("|")
            if ok != "1" or team_of.get(shooter) != team or shooter == pid:
                continue
            made += 1
            assisted += bool(passer)
    return assisted / made if made else None


# ---------------------------------------------------------------- stats helpers

def wls(y, X, w):
    """Weighted least squares; returns coefficients."""
    W = np.sqrt(w)[:, None]
    beta, *_ = np.linalg.lstsq(X * W, y * W[:, 0], rcond=None)
    return beta


def boot_ci(fn, n, reps=BOOT):
    """Percentile 90% interval of fn(indices) over resampled units."""
    vals = []
    for _ in range(reps):
        idx = RNG.integers(0, n, n)
        try:
            v = fn(idx)
        except np.linalg.LinAlgError:
            continue
        if v is not None and np.all(np.isfinite(v)):
            vals.append(v)
    vals = np.array(vals)
    return np.percentile(vals, 5, axis=0), np.percentile(vals, 95, axis=0)


def wmean_ci(x, w):
    x, w = np.asarray(x, float), np.asarray(w, float)
    est = np.sum(w * x) / np.sum(w)
    lo, hi = boot_ci(lambda i: np.sum(w[i] * x[i]) / np.sum(w[i]), len(x))
    return est, lo, hi


def fmt_ci(est, lo, hi, d=3):
    return f"{est:+.{d}f} [{lo:+.{d}f}, {hi:+.{d}f}]"


def harmonic(a, b):
    return 1 / (1 / a + 1 / b)


# ---------------------------------------------------------------- the moves

def movers(games):
    """Midseason: [(pid, old, new, first date for new)]; offseason: [(pid, old, new)]. One move per
    player: midseason, his main team before the move and the team he moved to (players on 3 teams
    use the two with most attempts, in date order); offseason, main team by attempts each season."""
    first = defaultdict(dict)
    att = defaultdict(int)
    for g in sorted(games, key=lambda g: g["id"]):
        s = season_of(g["id"])
        for pid, p in g["players"].items():
            first[(pid, s)].setdefault(p["team"], g["id"][:8])
            att[(pid, s, p["team"])] += p["att"]
    mid = []
    for (pid, s), teams in first.items():
        if s != LAST or len(teams) < 2:
            continue
        top = sorted(teams, key=lambda t: -att[(pid, s, t)])[:2]
        old, new = sorted(top, key=teams.get)
        mid.append((pid, old, new, teams[new]))
    off = []
    deadline_new = {m[0]: m[2] for m in mid}
    for (pid, s), teams in first.items():
        if s != THIS or (pid, LAST) not in first:
            continue
        before = max(first[(pid, LAST)], key=lambda t: att[(pid, LAST, t)])
        after = max(teams, key=lambda t: att[(pid, THIS, t)])
        # A player traded at the deadline who stayed with his new team is the same move again: left out.
        if before != after and deadline_new.get(pid) != after:
            off.append((pid, before, after))
    return mid, off


def main():
    games, tracking, names = load()
    by_season = {LAST: [g for g in games if season_of(g["id"]) == LAST],
                 THIS: [g for g in games if season_of(g["id"]) == THIS]}
    shares = stats.assist_shares([by_season[THIS], by_season[LAST]], tracking)
    ppa = {s: stats.league_average(gs) for s, gs in by_season.items()}
    OUT.mkdir(parents=True, exist_ok=True)
    name = lambda pid, fallback="": names.get(pid) or fallback or pid
    line_name = {}
    for g in games:
        for pid, p in g["players"].items():
            line_name.setdefault(pid, p.get("name", ""))
    summary = {"shares": {z: round(v["f"], 3) for z, v in shares.items()},
               "league_ppa": {s: round(v, 4) for s, v in ppa.items()}}
    mid, off = movers(games)

    # ---- stints: per player, before and after his move
    rows = []
    for kind, moves in (("midseason", mid), ("offseason", off)):
        for mv in moves:
            pid, old, new = mv[:3]
            if kind == "midseason":
                split = mv[3]
                pre = [g for g in by_season[LAST] if g["id"][:8] < split]
                post = [g for g in by_season[LAST] if g["id"][:8] >= split]
                s_pre = s_post = LAST
            else:
                pre, post, s_pre, s_post = by_season[LAST], by_season[THIS], LAST, THIS
            a = tally([g for g in pre if pid in g["players"] and g["players"][pid]["team"] == old], shares)[(pid, old)]
            b = tally([g for g in post if pid in g["players"] and g["players"][pid]["team"] == new], shares)[(pid, new)]
            if not a["gp"] or not b["gp"]:
                continue
            ma, mb = measures(a, ppa[s_pre]), measures(b, ppa[s_post])
            row = {"kind": kind, "id": pid, "name": name(pid, line_name.get(pid)), "old": old, "new": new}
            for k, v in ma.items():
                row[f"{k}_before"] = v
            for k, v in mb.items():
                row[f"{k}_after"] = v
            row["team_pass_before"] = teammates_passing(pre, old, pid)
            row["team_pass_after"] = teammates_passing(post, new, pid)
            rows.append(row)
    min_after = {"midseason": MIN_ATT_AFTER_MID, "offseason": MIN_ATT_AFTER_OFF}
    keep = [r for r in rows if r["att_before"] >= MIN_ATT_BEFORE and r["att_after"] >= min_after[r["kind"]]]
    with open(OUT / "movers.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(keep[0]))
        w.writeheader()
        for r in keep:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})
    summary["movers"] = {k: sum(r["kind"] == k for r in keep) for k in ("midseason", "offseason")}

    # ---- controls: league drift (midseason) and players who stayed (offseason)
    pre_dl = [g for g in by_season[LAST] if g["id"][:8] < DEADLINE_BEFORE]
    post_dl = [g for g in by_season[LAST] if g["id"][:8] >= DEADLINE_AFTER]
    lr_pre, lr_post = league_rate(pre_dl), league_rate(post_dl)
    lr_last, lr_this = league_rate(by_season[LAST]), league_rate(by_season[THIS])
    summary["league"] = {"before_deadline": lr_pre, "after_deadline": lr_post, LAST: lr_last, THIS: lr_this}

    t_last, t_this = tally(by_season[LAST], shares), tally(by_season[THIS], shares)
    first_team = {}  # (player, season) -> team with most attempts
    for season_, tl in ((LAST, t_last), (THIS, t_this)):
        best = {}
        for (pid, t), r in tl.items():
            if r["att"] > best.get(pid, (None, -1))[1]:
                best[pid] = (t, r["att"])
        for pid, (t, _) in best.items():
            first_team[(pid, season_)] = t
    main_team = {}
    for (pid, t), r in t_last.items():
        if r["att"] > main_team.get((pid, LAST), (None, -1))[1]:
            main_team[(pid, LAST)] = (t, r["att"])
    stayers = []
    for (pid, t), r in t_this.items():
        if main_team.get((pid, LAST), (None,))[0] == t and r["att"] >= MIN_ATT_AFTER_OFF and t_last[(pid, t)]["att"] >= MIN_ATT_BEFORE:
            stayers.append((measures(t_last[(pid, t)], ppa[LAST]), measures(r, ppa[THIS])))
    # midseason non-movers: same team all season, before vs after the deadline windows
    mid_stay = []
    tp, tq = tally(pre_dl, shares), tally(post_dl, shares)
    moved_mid = {m[0] for m in mid}
    for (pid, t), r in tp.items():
        q = tq.get((pid, t))
        if pid in moved_mid or not q or r["att"] < MIN_ATT_BEFORE or q["att"] < MIN_ATT_AFTER_MID:
            continue
        mid_stay.append((measures(r, ppa[LAST]), measures(q, ppa[LAST])))

    # ---- Q1: how his numbers change
    q1 = {}
    keys = ["paa_pa", "paa_pg", "ast_share", "ast_pts_per100", "ast_pts_pg", "charge_pg", "credit_pg",
            "ast_share_rim", "ast_share_short", "ast_share_long", "ast_share_three", "fg_rim", "fg_three"]
    for kind, ctrl in (("midseason", mid_stay), ("offseason", stayers)):
        rs = [r for r in keep if r["kind"] == kind]
        out = {}
        for k in keys:
            ok = [r for r in rs if r[f"{k}_before"] is not None and r[f"{k}_after"] is not None]
            if len(ok) < 8:
                continue
            d = [r[f"{k}_after"] - r[f"{k}_before"] for r in ok]
            w = [harmonic(r["att_before"], r["att_after"]) for r in ok]
            c_ok = [(a, b) for a, b in ctrl if a[k] is not None and b[k] is not None]
            cd = [b[k] - a[k] for a, b in c_ok]
            cw = [harmonic(a["att"], b["att"]) for a, b in c_ok]
            est = wmean_ci(d, w)
            cest = wmean_ci(cd, cw)
            # difference in differences: movers' change minus non-movers' change, bootstrapped jointly
            d_, w_, cd_, cw_ = map(lambda x: np.asarray(x, float), (d, w, cd, cw))
            def did(_):
                i = RNG.integers(0, len(d_), len(d_)); j = RNG.integers(0, len(cd_), len(cd_))
                return np.sum(w_[i] * d_[i]) / np.sum(w_[i]) - np.sum(cw_[j] * cd_[j]) / np.sum(cw_[j])
            vals = [did(None) for _ in range(BOOT)]
            out[k] = {"n": len(ok), "movers": est, "stayers": cest, "n_stayers": len(c_ok),
                      "did": (est[0] - cest[0], float(np.percentile(vals, 5)), float(np.percentile(vals, 95))),
                      "abs_change": float(np.average(np.abs(d), weights=w)),
                      "abs_change_stayers": float(np.average(np.abs(cd), weights=cw))}
        q1[kind] = out
    summary["q1"] = q1

    # ---- Q2: team side. Midseason, per team: stayers' assisted points per team game before vs after the
    # deadline windows, against the net assisted points the roster change brought (arrivals' per team game
    # after, minus departures' per team game before). Zero-sum (assists follow the team): slope −1.
    # Created by the players (assists follow the player): slope 0. Same with assists given by stayers.
    def team_level(pre_g, post_g, label, drift_pts, drift_ast, drift_rate, traded):
        """traded: who counts as an arrival or departure (see the callers); everyone who played for the
        team in both windows is a stayer. drift_rate: the league's change in assisted points per FGA."""
        a, b = tally(pre_g, shares), tally(post_g, shares)
        ta, tb = team_totals(pre_g), team_totals(post_g)
        out = []
        for t in sorted(ta):
            ga, gb = ta[t][0], tb[t][0]
            pa = {pid for (pid, tt) in a if tt == t}
            pb = {pid for (pid, tt) in b if tt == t}
            stay = pa & pb
            arr = {p for p in pb - pa if p in traded}
            dep = {p for p in pa - pb if p in traded}
            s_pts_a = sum(a[(p, t)]["ast_pts"] for p in stay) / ga
            s_pts_b = sum(b[(p, t)]["ast_pts"] for p in stay) / gb
            s_ast_a = sum(a[(p, t)]["assists"] for p in stay) / ga
            s_ast_b = sum(b[(p, t)]["assists"] for p in stay) / gb
            arr_pts = sum(b[(p, t)]["ast_pts"] for p in arr) / gb
            dep_pts = sum(a[(p, t)]["ast_pts"] for p in dep) / ga
            arr_ast = sum(b[(p, t)]["assists"] for p in arr) / gb
            dep_ast = sum(a[(p, t)]["assists"] for p in dep) / ga
            sum_a = lambda who, k: sum(a[(p, t)][k] for p in who) / ga
            sum_b = lambda who, k: sum(b[(p, t)][k] for p in who) / gb
            net_fga = sum_b(arr, "fga") - sum_a(dep, "fga")
            s_fga_a, s_fga_b = sum_a(stay, "fga"), sum_b(stay, "fga")
            rate_a = s_pts_a / s_fga_a if s_fga_a else 0.0
            rate_b = s_pts_b / s_fga_b if s_fga_b else 0.0
            # Assisted points the roster change brought beyond what the stayers' own rate gives on
            # those shots: what a finisher adds by being a finisher, not by taking shots.
            excess = (arr_pts - dep_pts) - net_fga * rate_a
            # Stayers' assisted points lost beyond their lost shots: the drop in their assisted points
            # per FGA (league drift out), times their shots after. 1 per unit of excess: the newcomers'
            # extra assisted scoring came out of the stayers (zero-sum); 0: it was added (follows the player).
            lost = -(rate_b - rate_a - drift_rate) * s_fga_b
            # what arrivals and departures finished (assisted points) and what they passed (assists made)
            out.append({"window": label, "team": t, "games_before": ga, "games_after": gb,
                        "stayers": len(stay), "arrivals": len(arr), "departures": len(dep),
                        "net_ast_pts": arr_pts - dep_pts, "net_assists": arr_ast - dep_ast,
                        "stayers_ast_pts_change": s_pts_b - s_pts_a - drift_pts * (s_pts_a / (ta[t][1] / ga) if ta[t][1] else 0),
                        "stayers_assists_change": s_ast_b - s_ast_a - drift_ast * (s_ast_a / (ta[t][2] / ga) if ta[t][2] else 0),
                        "team_ast_pts_change": tb[t][1] / gb - ta[t][1] / ga - drift_pts,
                        "team_assists_change": tb[t][2] / gb - ta[t][2] / ga - drift_ast,
                        "team_pts_change": tb[t][5] / gb - ta[t][5] / ga,
                        "net_fga": net_fga, "net_pts": sum_b(arr, "pts") - sum_a(dep, "pts"),
                        "stayers_fga_change": s_fga_b - s_fga_a,
                        "stayers_pts_change": sum_b(stay, "pts") - sum_a(stay, "pts"),
                        "stayers_unast_fgm_change": (sum_b(stay, "fgm") - sum_b(stay, "ast_fgm")) - (sum_a(stay, "fgm") - sum_a(stay, "ast_fgm")),
                        "excess_ast_pts": excess, "stayers_lost_beyond_volume": lost,
                        "stayers_rate_before": rate_a, "stayers_fga_after": s_fga_b})
        return out
    tt_pre, tt_post = team_totals(pre_dl), team_totals(post_dl)
    lg = lambda tt, i: sum(v[i] for v in tt.values()) / sum(v[0] for v in tt.values())
    rate = lambda tt: sum(v[1] for v in tt.values()) / sum(v[4] for v in tt.values())
    team_mid = team_level(pre_dl, post_dl, "midseason", lg(tt_post, 1) - lg(tt_pre, 1), lg(tt_post, 2) - lg(tt_pre, 2),
                          rate(tt_post) - rate(tt_pre), moved_mid)
    ttl, ttt = team_totals(by_season[LAST]), team_totals(by_season[THIS])
    drifts = (lg(ttt, 1) - lg(ttl, 1), lg(ttt, 2) - lg(ttl, 2), rate(ttt) - rate(ttl))
    # Offseason, two definitions of who arrived and left. Movers: players on another team in the other
    # season (a real move). Broad: also rookies, players back from a season out, retirees, and players
    # who haven't played yet this season.
    played_last = {pid for g in by_season[LAST] for pid in g["players"]}
    played_this = {pid for g in by_season[THIS] for pid in g["players"]}
    off_movers = {pid for (pid, s) in first_team if s == THIS and (pid, LAST) in first_team
                  and first_team[(pid, s)] != first_team[(pid, LAST)]}
    team_off = team_level(by_season[LAST], by_season[THIS], "offseason", *drifts, off_movers)
    team_off_broad = team_level(by_season[LAST], by_season[THIS], "offseason_broad", *drifts,
                                off_movers | (played_this - played_last) | (played_last - played_this))
    with open(OUT / "teams.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(team_mid[0]))
        w.writeheader()
        for r in team_mid + team_off + team_off_broad:
            w.writerow({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()})

    def slope(rows_, ykey, xkey):
        y = np.array([r[ykey] for r in rows_]); x = np.array([r[xkey] for r in rows_])
        w = np.array([harmonic(r["games_before"], r["games_after"]) for r in rows_], float)
        X = np.column_stack([np.ones_like(x), x])
        b = wls(y, X, w)
        lo, hi = boot_ci(lambda i: wls(y[i], X[i], w[i])[1], len(y))
        r = float(np.corrcoef(x, y)[0, 1])
        return {"slope": float(b[1]), "lo": float(lo), "hi": float(hi), "corr": r, "teams": len(y),
                "spread_x": float(np.std(x))}
    def slope2(rows_, ykey, xkeys):
        y = np.array([r[ykey] for r in rows_])
        X = np.column_stack([np.ones(len(rows_))] + [[r[k] for r in rows_] for k in xkeys])
        w = np.array([harmonic(r["games_before"], r["games_after"]) for r in rows_], float)
        b = wls(y, X, w)
        lo, hi = boot_ci(lambda i: wls(y[i], X[i], w[i])[1:], len(y))
        return {k: (float(b[j + 1]), float(lo[j]), float(hi[j])) for j, k in enumerate(xkeys)}

    def loo(rows_, ykey, xkey):
        out_ = []
        for i in range(len(rows_)):
            rr = rows_[:i] + rows_[i + 1:]
            y = np.array([r[ykey] for r in rr]); x = np.array([r[xkey] for r in rr])
            w = np.array([harmonic(r["games_before"], r["games_after"]) for r in rr], float)
            out_.append(float(wls(y, np.column_stack([np.ones_like(x), x]), w)[1]))
        return [min(out_), max(out_)]

    def corr(rows_, k1, k2):
        return float(np.corrcoef([r[k1] for r in rows_], [r[k2] for r in rows_])[0, 1])

    q2 = {}
    for label, tr in (("midseason", team_mid), ("offseason", team_off), ("offseason_broad", team_off_broad)):
        q2[label] = {
            "arrivals_per_team": float(np.mean([r["arrivals"] for r in tr])),
            "departures_per_team": float(np.mean([r["departures"] for r in tr])),
            "corr_net_ast_pts_net_fga": corr(tr, "net_ast_pts", "net_fga"),
            # the shot budget: stayers lose shots and points one for one with what newcomers take
            "stayers_fga_vs_net_fga": slope(tr, "stayers_fga_change", "net_fga"),
            "stayers_pts_vs_net_pts": slope(tr, "stayers_pts_change", "net_pts"),
            "team_pts_vs_net_pts": slope(tr, "team_pts_change", "net_pts"),
            "stayers_unast_fgm_vs_net_ast_pts": slope(tr, "stayers_unast_fgm_change", "net_ast_pts"),
            "stayers_ast_pts_vs_net_ast_pts_loo": loo(tr, "stayers_ast_pts_change", "net_ast_pts"),
            # the test without volume: 1 zero-sum, 0 follows the player
            "lost_beyond_volume_vs_excess": slope(tr, "stayers_lost_beyond_volume", "excess_ast_pts"),
            # passing: stayers' assists made, against what newcomers finish and what they pass, together
            "stayers_assists_vs_net_ast_pts_and_net_assists": slope2(tr, "stayers_assists_change", ["net_ast_pts", "net_assists"]),
            # finishing: do stayers lose assisted points when finishers arrive? (−1 zero-sum, 0 created)
            "stayers_ast_pts_vs_net_ast_pts": slope(tr, "stayers_ast_pts_change", "net_ast_pts"),
            # team total assisted points vs net (1 created, 0 zero-sum)
            "team_ast_pts_vs_net_ast_pts": slope(tr, "team_ast_pts_change", "net_ast_pts"),
            # do stayers pass more (make more assists) when finishers arrive?
            "stayers_assists_vs_net_ast_pts": slope(tr, "stayers_assists_change", "net_ast_pts"),
            "team_assists_vs_net_assists": slope(tr, "team_assists_change", "net_assists"),
        }
    summary["q2_team"] = q2

    # Q2 per mover: the new team's teammates' passing (assisted share of others' makes) with him vs
    # the same team in the same season without him (midseason: before he arrived); and his old team after.
    per = []
    for r in keep:
        if r["kind"] != "midseason":
            continue
        pid, old, new = r["id"], r["old"], r["new"]
        split = next(m[3] for m in mid if m[0] == pid)
        new_pre = [g for g in by_season[LAST] if g["id"][:8] < split and new in (g["home"], g["away"])]
        new_post = [g for g in by_season[LAST] if g["id"][:8] >= split and pid in g["players"] and g["players"][pid]["team"] == new]
        def others(gs, team):
            made = ast = pts = 0
            for g in gs:
                team_of = {q: p["team"] for q, p in g["players"].items()}
                for shot in g["shots"]:
                    sh, v, ok, _, _, ps = shot.split("|")
                    if team_of.get(sh) != team or sh == pid or ok != "1":
                        continue
                    made += 1
                    if ps and ps != pid:
                        ast += 1
                        pts += int(v)
            return made, ast, pts, len(gs)
        m0, a0, p0, g0 = others(new_pre, new)
        m1, a1, p1, g1 = others(new_post, new)
        if not g0 or not g1:
            continue
        per.append({"id": pid, "name": r["name"], "new": new, "his_ast_pts_pg": r["ast_pts_pg_after"],
                    "others_ast_pts_pg_change": p1 / g1 - p0 / g0 - (lr_post["ast_pts_per_tg"] - lr_pre["ast_pts_per_tg"]) * (p0 / g0) / lr_pre["ast_pts_per_tg"],
                    "w": harmonic(g0, g1)})
    if len(per) >= 8:
        y = np.array([p["others_ast_pts_pg_change"] for p in per]); x = np.array([p["his_ast_pts_pg"] for p in per])
        w = np.array([p["w"] for p in per]); X = np.column_stack([np.ones_like(x), x])
        b = wls(y, X, w); lo, hi = boot_ci(lambda i: wls(y[i], X[i], w[i])[1], len(y))
        summary["q2_mover"] = {"n": len(per), "slope": float(b[1]), "lo": float(lo), "hi": float(hi),
                               "corr": float(np.corrcoef(x, y)[0, 1])}

    # ---- Q3: does a player do better on a team that passes more?
    q3 = {}
    for kind in ("midseason", "offseason", "both"):
        rs = [r for r in keep if (kind == "both" or r["kind"] == kind) and r["team_pass_before"] is not None and r["team_pass_after"] is not None]
        y = np.array([r["paa_pa_after"] - r["paa_pa_before"] for r in rs])
        x = np.array([r["team_pass_after"] - r["team_pass_before"] for r in rs])
        base = np.array([r["paa_pa_before"] for r in rs]); base = base - np.average(base)
        off_ = np.array([r["kind"] == "offseason" for r in rs], float)
        w = np.array([harmonic(r["att_before"], r["att_after"]) for r in rs])
        cols = [np.ones_like(x), x, base] + ([off_] if kind == "both" else [])
        X = np.column_stack(cols)
        b = wls(y, X, w)
        lo, hi = boot_ci(lambda i: wls(y[i], X[i], w[i])[1:3], len(y))
        ya = np.array([(r["ast_share_after"] or 0) - (r["ast_share_before"] or 0) for r in rs])
        ba = wls(ya, np.column_stack(cols), w)
        loa, hia = boot_ci(lambda i: wls(ya[i], X[i], w[i])[1], len(ya))
        good = base > 0
        res = {"n": len(rs), "paa_pa_per_team_pass": (float(b[1]), float(lo[0]), float(hi[0])),
               "regression_to_mean": (float(b[2]), float(lo[1]), float(hi[1])),
               "ast_share_per_team_pass": (float(ba[1]), float(loa), float(hia)),
               "spread_team_pass": float(np.std(x))}
        if good.sum() >= 10:
            Xg = X[good]; bg = wls(y[good], Xg, w[good])
            log_, hig = boot_ci(lambda i: wls(y[good][i], Xg[i], w[good][i])[1], int(good.sum()))
            res["good_players"] = {"n": int(good.sum()), "paa_pa_per_team_pass": (float(bg[1]), float(log_), float(hig))}
        q3[kind] = res
    # regression to the mean for players who didn't move, same specification without team passing
    for kind, ctrl in (("midseason", mid_stay), ("offseason", stayers)):
        y = np.array([b["paa_pa"] - a["paa_pa"] for a, b in ctrl]); base = np.array([a["paa_pa"] for a, b in ctrl])
        w = np.array([harmonic(a["att"], b["att"]) for a, b in ctrl]); base = base - np.average(base)
        X = np.column_stack([np.ones_like(base), base]); bb = wls(y, X, w)
        lo, hi = boot_ci(lambda i: wls(y[i], X[i], w[i])[1], len(y))
        q3[kind]["regression_to_mean_stayers"] = (float(bb[1]), float(lo), float(hi))
    summary["q3"] = q3

    # ---- Q4: out of sample. Fit Q1/Q3 relations on midseason, predict the offseason movers.
    mids = [r for r in keep if r["kind"] == "midseason" and r["team_pass_before"] is not None and r["team_pass_after"] is not None]
    offs = [r for r in keep if r["kind"] == "offseason" and r["team_pass_before"] is not None and r["team_pass_after"] is not None]
    def design(rs):
        x = np.array([r["team_pass_after"] - r["team_pass_before"] for r in rs])
        return np.column_stack([np.ones_like(x), x])
    q4 = {}
    for target in ("ast_share", "paa_pa", "ast_pts_per100"):
        ytr = np.array([r[f"{target}_after"] - r[f"{target}_before"] for r in mids])
        wtr = np.array([harmonic(r["att_before"], r["att_after"]) for r in mids])
        b = wls(ytr, design(mids), wtr)
        yte = np.array([r[f"{target}_after"] - r[f"{target}_before"] for r in offs])
        wte = np.array([harmonic(r["att_before"], r["att_after"]) for r in offs])
        pred = design(offs) @ b
        null = np.full_like(yte, np.average(yte, weights=wte))  # in-sample mean: a generous null
        mse = lambda p: float(np.average((yte - p) ** 2, weights=wte))
        q4[target] = {"slope_mid": float(b[1]), "mse_model": mse(pred), "mse_mean_only": mse(null),
                      "skill": 1 - mse(pred) / mse(null), "corr_pred_obs": float(np.corrcoef(pred, yte)[0, 1])}
    # does a player's assisted share carry over a move at all? (persistence: before vs after)
    for kind in ("midseason", "offseason"):
        rs = [r for r in keep if r["kind"] == kind and r["ast_share_before"] is not None and r["ast_share_after"] is not None]
        a = np.array([r["ast_share_before"] for r in rs]); b_ = np.array([r["ast_share_after"] for r in rs])
        pa = np.array([r["paa_pa_before"] for r in rs]); pb = np.array([r["paa_pa_after"] for r in rs])
        q4[f"persistence_{kind}"] = {"ast_share_corr": float(np.corrcoef(a, b_)[0, 1]),
                                     "paa_pa_corr": float(np.corrcoef(pa, pb)[0, 1]), "n": len(rs)}
    # same persistence for players who stayed (offseason): is a move different from a new season?
    a = np.array([x["ast_share"] for x, y in stayers if x["ast_share"] is not None and y["ast_share"] is not None])
    b_ = np.array([y["ast_share"] for x, y in stayers if x["ast_share"] is not None and y["ast_share"] is not None])
    pa = np.array([x["paa_pa"] for x, y in stayers]); pb = np.array([y["paa_pa"] for x, y in stayers])
    q4["persistence_stayers_offseason"] = {"ast_share_corr": float(np.corrcoef(a, b_)[0, 1]),
                                           "paa_pa_corr": float(np.corrcoef(pa, pb)[0, 1]), "n": len(stayers)}
    summary["q4"] = q4

    # biggest finishers among movers, for the write-up
    spot = sorted(keep, key=lambda r: -(r["ast_pts_pg_before"] or 0))[:15]
    summary["spotlight"] = [{k: (round(r[k], 3) if isinstance(r[k], float) else r[k]) for k in
                             ("kind", "name", "old", "new", "gp_before", "gp_after", "ast_pts_pg_before", "ast_pts_pg_after",
                              "ast_share_before", "ast_share_after", "paa_pa_before", "paa_pa_after",
                              "charge_pg_before", "charge_pg_after", "team_pass_before", "team_pass_after")} for r in spot]
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, default=float), encoding="utf-8")
    json.dump(summary, sys.stdout, indent=1, default=float)


if __name__ == "__main__":
    main()
