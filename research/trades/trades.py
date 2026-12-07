"""Issue #27 (and #31): what players who changed teams say about assist credit.

Run from the repo root:  python3 -m research.trades.trades
Writes research/trades/out/*.csv and summary.json, and prints the summary.

Every saved season is used: the past seasons listed in data/seasons/ and the current one so far.
Two kinds of move, each a "window":
- midseason: a player who played for two teams in a finished season (most at the February deadline);
- offseason: his main team (most attempts) in one season differs from his main team in the next.
A deadline mover who stayed with his new team isn't counted again as an offseason move.

No minutes or lineups exist in the data, so everything is per game, per team game or per attempt.
"""

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from paa import stats

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
OUT = Path(__file__).resolve().parent / "out"
# Team-level midseason windows per season (end year): games before the deadline (cut the day before it), and games once the
# deadline's arrivals had debuted (a week after the deadline).
DEADLINES = {2024: ("20240207", "20240216"), 2025: ("20250205", "20250214"), 2026: ("20260204", "20260212")}
MIN_ATT_BEFORE, MIN_ATT_AFTER_MID, MIN_ATT_AFTER_OFF = 100, 100, 60
SHRINK_FGA = 50  # a newcomer's assisted rate from his other stint, shrunk toward the league by this many FGA
BOOT = 3000
RNG = np.random.default_rng(31)


def season_end(gid):
    return int(gid[:4]) + (int(gid[4:6]) >= 7)


def label(end):
    return f"{end - 1}-{str(end)[2:]}"


def load():
    """{season end year: games}: past seasons by their regular-season list, the current one in full."""
    lists = {int(p.stem): set(json.loads(p.read_text(encoding="utf-8"))["regular_season"])
             for p in (DATA / "seasons").glob("*.json")}
    by = defaultdict(list)
    for p in sorted((DATA / "games").glob("*.json")):
        end = season_end(p.stem)
        if end in lists and p.stem not in lists[end]:
            continue  # a past season's play-in or playoff game
        if end not in lists and end <= max(lists, default=0):
            continue  # an older season that isn't listed (not fetched in full)
        by[end].append(json.loads(p.read_text(encoding="utf-8")))
    tracking = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((DATA / "tracking").glob("*.json"))]
    names = json.loads((DATA / "players.json").read_text(encoding="utf-8"))
    return dict(sorted(by.items())), tracking, names


# ---------------------------------------------------------------- counts

def blank():
    return {"gp": 0, "att": 0, "pts": 0, "fga": 0, "fgm": 0, "ast_fgm": 0, "ast_pts": 0,
            "charge": 0.0, "credit": 0.0, "assists": 0, "dunks": 0,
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
            shooter, value, made, distance, kind, passer = shot.split("|")
            team = team_of.get(shooter)
            if team is None:
                continue
            r = out[(shooter, team)]
            z = stats.zone(value, distance)
            r["fga"] += 1
            r["dunks"] += "dunk" in kind or "alley" in kind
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
                out[(passer, team)]["assists"] += 1
                if z:
                    r[f"afgm_{z}"] += 1
                    credit = shares[z]["f"] * int(value)
                    r["charge"] += credit
                    out[(passer, team)]["credit"] += credit
    return out


def ztally(games):
    """{(player, team, zone): [FGA, made, assisted made]}; a two without a distance is its own zone."""
    out = defaultdict(lambda: [0, 0, 0])
    for g in games:
        team_of = {pid: p["team"] for pid, p in g["players"].items()}
        for shot in g["shots"]:
            shooter, value, made, distance, _, passer = shot.split("|")
            t = team_of.get(shooter)
            if t is None:
                continue
            z = stats.zone(value, distance) or ("three" if value == "3" else "two_unk")
            r = out[(shooter, t, z)]
            r[0] += 1
            if made == "1":
                r[1] += 1
                r[2] += bool(passer)
    return out


ZONE_VALUE = {"rim": 2, "short": 2, "long": 2, "three": 3, "two_unk": 2}


def team_totals(games):
    """{team: [team games, assisted points, assists, made FG, FGA, points]}."""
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


def per_tg(tt, i):
    return sum(v[i] for v in tt.values()) / sum(v[0] for v in tt.values())


def ast_rate(tt):
    """League assisted points per FGA."""
    return sum(v[1] for v in tt.values()) / sum(v[4] for v in tt.values())


def measures(r, ppa):
    """A stint's numbers from its counts. ppa: the league's points per attempt for its season."""
    paa = r["pts"] - ppa * r["att"]
    div = lambda a, b: a / b if b else None
    m = {"gp": r["gp"], "att": r["att"], "fga": r["fga"], "pts": r["pts"], "paa": paa,
         "paa_pa": div(paa, r["att"]), "paa_pg": div(paa, r["gp"]),
         "ast_share": div(r["ast_fgm"], r["fgm"]), "ast_pts_per100": div(100 * r["ast_pts"], r["fga"]),
         "ast_pts_pg": div(r["ast_pts"], r["gp"]), "charge_pg": div(r["charge"], r["gp"]),
         "credit_pg": div(r["credit"], r["gp"]), "rim_share": div(r["fga_rim"], r["fga"]),
         "dunk_share": div(r["dunks"], r["fga"]), "ast_pts": r["ast_pts"]}
    for z in stats.ZONES:
        m[f"ast_share_{z}"] = div(r[f"afgm_{z}"], r[f"fgm_{z}"])
        m[f"fg_{z}"] = div(r[f"fgm_{z}"], r[f"fga_{z}"])
    return m


def teammates_passing(games, team, pid):
    """Assisted share of his teammates' makes (his own shots left out), in these games."""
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


# ---------------------------------------------------------------- statistics

def harmonic(a, b):
    return 1 / (1 / a + 1 / b)


def wls(y, X, w):
    W = np.sqrt(w)[:, None]
    beta, *_ = np.linalg.lstsq(X * W, y * W[:, 0], rcond=None)
    return beta


def boot(fn, clusters, reps=BOOT):
    """90% percentile interval of fn(row indices), resampling clusters (an array of labels per row)."""
    groups = defaultdict(list)
    for i, c in enumerate(clusters):
        groups[c].append(i)
    keys = list(groups)
    vals = []
    for _ in range(reps):
        pick = RNG.integers(0, len(keys), len(keys))
        idx = np.array([i for k in pick for i in groups[keys[k]]])
        try:
            v = fn(idx)
        except np.linalg.LinAlgError:
            continue
        if v is not None and np.all(np.isfinite(v)):
            vals.append(v)
    vals = np.array(vals)
    return np.percentile(vals, 5, axis=0), np.percentile(vals, 95, axis=0)


def fit(rows, ykey, xkeys, wkey="w", cluster="team", fixed="window"):
    """Weighted fit of y on xkeys with one intercept per window; slopes with cluster-bootstrap intervals."""
    y = np.array([r[ykey] for r in rows], float)
    wins = sorted({r[fixed] for r in rows})
    X = np.column_stack([[r[k] for r in rows] for k in xkeys] +
                        [[float(r[fixed] == wn) for r in rows] for wn in wins])
    w = np.array([r[wkey] for r in rows], float)
    b = wls(y, X, w)
    lo, hi = boot(lambda i: wls(y[i], X[i], w[i])[:len(xkeys)], [r[cluster] for r in rows])
    return {k: [round(float(b[j]), 3), round(float(lo[j]), 3), round(float(hi[j]), 3)] for j, k in enumerate(xkeys)} | {"n": len(rows)}


def wmean(x, w, clusters):
    x, w = np.asarray(x, float), np.asarray(w, float)
    est = np.sum(w * x) / np.sum(w)
    lo, hi = boot(lambda i: np.sum(w[i] * x[i]) / np.sum(w[i]), clusters)
    return [round(float(est), 4), round(float(lo), 4), round(float(hi), 4)]


# ---------------------------------------------------------------- windows

def build_windows(by):
    """[{"name", "kind", "pre", "post" (games for the stints), "team_pre", "team_post" (games for team level),
    "ppa_pre", "ppa_post", "moves": [(pid, old, new, split date or None)]}]."""
    first = defaultdict(dict)  # (pid, season) -> {team: first date}
    att = defaultdict(int)
    for end, games in by.items():
        for g in sorted(games, key=lambda g: g["id"]):
            for pid, p in g["players"].items():
                first[(pid, end)].setdefault(p["team"], g["id"][:8])
                att[(pid, end, p["team"])] += p["att"]
    main = {k: max(teams, key=lambda t: att[(k[0], k[1], t)]) for k, teams in first.items()}
    seasons = list(by)
    windows = []
    deadline_new = {}
    for end in seasons:
        if end not in DEADLINES:
            continue
        moves = []
        for (pid, s), teams in first.items():
            if s != end or len(teams) < 2:
                continue
            top = sorted(teams, key=lambda t: -att[(pid, s, t)])[:2]
            old, new = sorted(top, key=teams.get)
            moves.append((pid, old, new, teams[new]))
            deadline_new[(pid, end)] = new
        b, a = DEADLINES[end]
        windows.append({"name": f"mid {label(end)}", "kind": "midseason", "pre": by[end], "post": by[end],
                        "team_pre": [g for g in by[end] if g["id"][:8] < b],
                        "team_post": [g for g in by[end] if g["id"][:8] >= a],
                        "season_pre": end, "season_post": end, "moves": moves})
    for s0, s1 in zip(seasons, seasons[1:]):
        if s1 != s0 + 1:
            continue
        moves = []
        for (pid, s), _ in first.items():
            if s != s1 or (pid, s0) not in first:
                continue
            # A deadline mover's "before" is the team he finished the season with, not the one he left.
            before, after = deadline_new.get((pid, s0), main[(pid, s0)]), main[(pid, s1)]
            if before != after:
                moves.append((pid, before, after, None))
        windows.append({"name": f"off {label(s0)}→{label(s1)}", "kind": "offseason", "pre": by[s0], "post": by[s1],
                        "team_pre": by[s0], "team_post": by[s1], "season_pre": s0, "season_post": s1, "moves": moves})
    return windows


def main():
    by, tracking, names = load()
    seasons = list(by)
    shares = stats.assist_shares([by[s] for s in seasons[-2:]], tracking)  # the page's current shares
    ppa = {s: stats.points_per_attempt(g) for s, g in by.items()}
    OUT.mkdir(parents=True, exist_ok=True)
    line_name = {}
    for gs in by.values():
        for g in gs:
            for pid, p in g["players"].items():
                line_name.setdefault(pid, p.get("name", ""))
    name = lambda pid: names.get(pid) or line_name.get(pid) or pid
    windows = build_windows(by)
    summary = {"seasons": {label(s): len(g) for s, g in by.items()},
               "shares": {z: round(v["f"], 3) for z, v in shares.items()},
               "windows": [w["name"] for w in windows]}

    # ---- stints of every mover, before and after
    movers, stayers = [], []
    for w in windows:
        for pid, old, new, split in w["moves"]:
            if split:
                pre = [g for g in w["pre"] if g["id"][:8] < split]
                post = [g for g in w["post"] if g["id"][:8] >= split]
            else:
                pre, post = w["pre"], w["post"]
            mine_pre = [g for g in pre if g["players"].get(pid, {}).get("team") == old]
            mine_post = [g for g in post if g["players"].get(pid, {}).get("team") == new]
            if not mine_pre or not mine_post:
                continue
            a = tally(mine_pre, shares)[(pid, old)]
            b = tally(mine_post, shares)[(pid, new)]
            ma, mb = measures(a, ppa[w["season_pre"]]), measures(b, ppa[w["season_post"]])
            row = {"window": w["name"], "kind": w["kind"], "id": pid, "name": name(pid), "old": old, "new": new}
            row |= {f"{k}_before": v for k, v in ma.items()} | {f"{k}_after": v for k, v in mb.items()}
            row["team_pass_before"] = teammates_passing(mine_pre, old, pid)
            row["team_pass_after"] = teammates_passing(mine_post, new, pid)
            movers.append(row)
        # players who didn't move: same team on both sides of the window
        tp, tq = tally(w["team_pre"], shares), tally(w["team_post"], shares)
        moved = {m[0] for m in w["moves"]}
        if w["kind"] == "offseason":
            mains = {}
            for (pid, t), r in tp.items():
                if r["att"] > mains.get(pid, (None, -1))[1]:
                    mains[pid] = (t, r["att"])
        min_after = MIN_ATT_AFTER_MID if w["kind"] == "midseason" else MIN_ATT_AFTER_OFF
        for (pid, t), r in tp.items():
            q = tq.get((pid, t))
            if pid in moved or not q or r["att"] < MIN_ATT_BEFORE or q["att"] < min_after:
                continue
            if w["kind"] == "offseason" and mains[pid][0] != t:
                continue
            stayers.append({"window": w["name"], "kind": w["kind"], "id": pid, "team": t,
                            "before": measures(r, ppa[w["season_pre"]]), "after": measures(q, ppa[w["season_post"]])})
    min_after = {"midseason": MIN_ATT_AFTER_MID, "offseason": MIN_ATT_AFTER_OFF}
    keep = [r for r in movers if r["att_before"] >= MIN_ATT_BEFORE and r["att_after"] >= min_after[r["kind"]]]
    for r in keep:
        r["w"] = harmonic(r["att_before"], r["att_after"])
    with open(OUT / "movers.csv", "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=list(keep[0]))
        wr.writeheader()
        for r in keep:
            wr.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})
    summary["movers"] = {wn: sum(r["window"] == wn for r in keep) for wn in summary["windows"]}
    summary["movers_total"] = {k: sum(r["kind"] == k for r in keep) for k in ("midseason", "offseason")}
    summary["players_in_more_than_one_move"] = sum(1 for c in Counter(r["id"] for r in keep).values() if c > 1)

    # ---- Q1: movers' change minus non-movers' change, per kind, pooled over windows
    q1 = {}
    keys = ["paa_pa", "ast_share", "ast_pts_per100", "ast_pts_pg", "charge_pg", "credit_pg",
            "ast_share_rim", "ast_share_short", "ast_share_long", "ast_share_three", "fg_rim", "fg_three"]
    for kind in ("midseason", "offseason"):
        rs = [r for r in keep if r["kind"] == kind]
        cs = [c for c in stayers if c["kind"] == kind]
        out = {}
        for k in keys:
            ok = [r for r in rs if r[f"{k}_before"] is not None and r[f"{k}_after"] is not None]
            cok = [c for c in cs if c["before"][k] is not None and c["after"][k] is not None]
            # each group's change measured against its own window's stayers (window effects out)
            cmean = {}
            for wn in {c["window"] for c in cok}:
                cc = [c for c in cok if c["window"] == wn]
                ww = np.array([harmonic(c["before"]["att"], c["after"]["att"]) for c in cc])
                cmean[wn] = float(np.sum(ww * np.array([c["after"][k] - c["before"][k] for c in cc])) / ww.sum())
            ok = [r for r in ok if r["window"] in cmean]
            d = [r[f"{k}_after"] - r[f"{k}_before"] - cmean[r["window"]] for r in ok]
            out[k] = {"n": len(ok), "movers_minus_stayers": wmean(d, [r["w"] for r in ok], [r["id"] for r in ok]),
                      "abs_change_movers": round(float(np.average(np.abs([r[f"{k}_after"] - r[f"{k}_before"] for r in ok]),
                                                                  weights=[r["w"] for r in ok])), 4),
                      "abs_change_stayers": round(float(np.average(np.abs([c["after"][k] - c["before"][k] for c in cok]),
                                                                   weights=[harmonic(c["before"]["att"], c["after"]["att"]) for c in cok])), 4)}
        q1[kind] = out
    # persistence: a player's assisted share and PAA per attempt before vs after
    pers = {}
    for kind in ("midseason", "offseason"):
        rs = [r for r in keep if r["kind"] == kind and r["ast_share_before"] is not None and r["ast_share_after"] is not None]
        cs = [c for c in stayers if c["kind"] == kind and c["before"]["ast_share"] is not None and c["after"]["ast_share"] is not None]
        cor = lambda a, b: round(float(np.corrcoef(a, b)[0, 1]), 3)
        pers[kind] = {"movers_ast_share": cor([r["ast_share_before"] for r in rs], [r["ast_share_after"] for r in rs]),
                      "stayers_ast_share": cor([c["before"]["ast_share"] for c in cs], [c["after"]["ast_share"] for c in cs]),
                      "movers_paa_pa": cor([r["paa_pa_before"] for r in rs], [r["paa_pa_after"] for r in rs]),
                      "stayers_paa_pa": cor([c["before"]["paa_pa"] for c in cs], [c["after"]["paa_pa"] for c in cs]),
                      "n_movers": len(rs), "n_stayers": len(cs)}
    q1["persistence"] = pers
    summary["q1"] = q1

    # ---- Q2: team level, every window
    mover_rows = {(r["window"], r["id"]): r for r in movers}  # every mover, any attempts
    team_rows = []
    for w in windows:
        a, b = tally(w["team_pre"], shares), tally(w["team_post"], shares)
        za, zb = ztally(w["team_pre"]), ztally(w["team_post"])
        ta, tb = team_totals(w["team_pre"]), team_totals(w["team_post"])
        d_pts, d_ast, d_rate = per_tg(tb, 1) - per_tg(ta, 1), per_tg(tb, 2) - per_tg(ta, 2), ast_rate(tb) - ast_rate(ta)
        league_rate = {"pre": ast_rate(ta), "post": ast_rate(tb)}
        traded = {m[0] for m in w["moves"]}
        for t in sorted(ta):
            ga, gb = ta[t][0], tb[t][0]
            if not gb:
                continue
            pa = {pid for (pid, tt) in a if tt == t}
            pb = {pid for (pid, tt) in b if tt == t}
            stay = pa & pb
            arr = {p for p in pb - pa if p in traded}
            dep = {p for p in pa - pb if p in traded}
            A = lambda who, k: sum(a[(p, t)][k] for p in who) / ga
            B = lambda who, k: sum(b[(p, t)][k] for p in who) / gb
            s_fga_a, s_fga_b = A(stay, "fga"), B(stay, "fga")
            rate_a = A(stay, "ast_pts") / s_fga_a if s_fga_a else 0.0
            rate_b = B(stay, "ast_pts") / s_fga_b if s_fga_b else 0.0
            net_fga = B(arr, "fga") - A(dep, "fga")
            net_ast = B(arr, "ast_pts") - A(dep, "ast_pts")

            def other_rate(pid, side):
                """A newcomer's assisted points per FGA from his other stint (arrival: before; departure:
                after), shrunk toward the league: his luck in this window isn't counted twice."""
                m = mover_rows.get((w["name"], pid))
                if m is None:
                    return None, None
                pts, fga = (m["ast_pts_before"], m["fga_before"]) if side == "arr" else (m["ast_pts_after"], m["fga_after"])
                lr = league_rate["pre"] if side == "arr" else league_rate["post"]
                rim = m["rim_share_before"] if side == "arr" else m["rim_share_after"]
                return (pts + SHRINK_FGA * lr) / (fga + SHRINK_FGA), rim
            pred = {"all": 0.0, "rim": 0.0, "other": 0.0}
            missing = 0
            for side, who, per, games in (("arr", arr, B, gb), ("dep", dep, A, ga)):
                for p in who:
                    r_, rim = other_rate(p, side)
                    if r_ is None:
                        missing += 1
                        continue
                    fga = (b if side == "arr" else a)[(p, t)]["fga"] / games
                    v = (fga * r_ - fga * rate_a) * (1 if side == "arr" else -1)
                    pred["all"] += v
                    pred["rim" if (rim or 0) >= RIM_FINISHER else "other"] += v
            # Split the stayers' loss beyond volume exactly into three parts, per player and zone:
            # composition (which stayers shoot, and from where), their FG% per zone, and their assisted
            # share per zone. Only the last is about how often their shots are assisted.
            pooled = defaultdict(lambda: [0, 0, 0])  # stayers' own counts per zone, before: a fallback
            for (p, tt, z), c in za.items():
                if tt == t and p in stay:
                    for i in range(3):
                        pooled[z][i] += c[i]
            comp = fgp = asp = 0.0
            for (p, tt, z), cb in zb.items():
                if tt != t or p not in stay:
                    continue
                ca, F = za.get((p, t, z), [0, 0, 0]), pooled[z]
                fg_a = ca[1] / ca[0] if ca[0] else (F[1] / F[0] if F[0] else 0.0)
                as_a = ca[2] / ca[1] if ca[1] else (F[2] / F[1] if F[1] else 0.0)
                fg_b = cb[1] / cb[0]
                as_b = cb[2] / cb[1] if cb[1] else as_a
                fga, v = cb[0] / gb, ZONE_VALUE[z]
                comp += fga * v * fg_a * as_a
                fgp += fga * v * (fg_b - fg_a) * as_a
                asp += fga * v * fg_b * (as_b - as_a)
            team_rows.append({
                "window": w["name"], "kind": w["kind"], "team": t, "w": harmonic(ga, gb),
                "stayers": len(stay), "arrivals": len(arr), "departures": len(dep), "no_other_stint": missing,
                "net_fga": net_fga, "net_ast_pts": net_ast, "net_pts": B(arr, "pts") - A(dep, "pts"),
                "net_assists": B(arr, "assists") - A(dep, "assists"),
                "stayers_fga_change": s_fga_b - s_fga_a,
                "stayers_ast_pts_change": B(stay, "ast_pts") - A(stay, "ast_pts") - d_pts * (A(stay, "ast_pts") / (ta[t][1] / ga) if ta[t][1] else 0),
                "stayers_assists_change": B(stay, "assists") - A(stay, "assists") - d_ast * (A(stay, "assists") / (ta[t][2] / ga) if ta[t][2] else 0),
                "team_ast_pts_change": tb[t][1] / gb - ta[t][1] / ga - d_pts,
                "team_pts_change": tb[t][5] / gb - ta[t][5] / ga,
                # same-window excess (as in #30) and the out-of-window one
                "excess_same": net_ast - net_fga * rate_a,
                "excess": pred["all"], "excess_rim": pred["rim"], "excess_other": pred["other"],
                # stayers' assisted points lost beyond their lost shots
                "lost_beyond_volume": -(rate_b - rate_a - d_rate) * s_fga_b,
                "lost_composition": rate_a * s_fga_b - comp, "lost_fg": -fgp,
                "lost_ast_share": -asp + d_rate * s_fga_b})
    with open(OUT / "teams.csv", "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=list(team_rows[0]))
        wr.writeheader()
        for r in team_rows:
            wr.writerow({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()})

    q2 = {}
    for kind in ("midseason", "offseason", "all"):
        tr = [r for r in team_rows if kind == "all" or r["kind"] == kind]
        q2[kind] = {
            "team_windows": len(tr),
            "corr_net_ast_pts_net_fga": round(float(np.corrcoef([r["net_ast_pts"] for r in tr], [r["net_fga"] for r in tr])[0, 1]), 3),
            # the shot budget
            "stayers_fga_vs_net_fga": fit(tr, "stayers_fga_change", ["net_fga"]),
            "stayers_ast_pts_vs_net_ast_pts": fit(tr, "stayers_ast_pts_change", ["net_ast_pts"]),
            # the tests: team total on excess (1: follows the player, 0: set by the team) and stayers' loss
            # beyond volume on excess (1: zero-sum, 0: follows the player)
            "team_ast_pts_vs_excess": fit(tr, "team_ast_pts_change", ["excess"]),
            "lost_beyond_volume_vs_excess": fit(tr, "lost_beyond_volume", ["excess"]),
            "lost_beyond_volume_vs_excess_same_window": fit(tr, "lost_beyond_volume", ["excess_same"]),
            # rim finishers vs everyone else
            "team_ast_pts_vs_excess_rim_and_other": fit(tr, "team_ast_pts_change", ["excess_rim", "excess_other"]),
            "lost_beyond_volume_vs_excess_rim_and_other": fit(tr, "lost_beyond_volume", ["excess_rim", "excess_other"]),
            "lost_parts_vs_excess_rim_and_other": {k: fit(tr, k, ["excess_rim", "excess_other"])
                                                   for k in ("lost_composition", "lost_fg", "lost_ast_share")},
            "stayers_assists_vs_net_ast_pts_and_net_assists": fit(tr, "stayers_assists_change", ["net_ast_pts", "net_assists"]),
            "spread_excess": round(float(np.std([r["excess"] for r in tr])), 3),
        }
    # The out-of-window excess is a noisy measure of what the newcomers really brought (their rate in the
    # other stint isn't their rate here), which shrinks every slope on it by the same factor. Using it as an
    # instrument for the realized excess (same window) undoes that: the share of the newcomers' extra
    # assisted scoring that came out of the stayers is (lost ~ excess) / (realized ~ excess).
    IV_Y = {"share_from_teammates": "lost_beyond_volume", "of_which_composition": "lost_composition",
            "of_which_fg": "lost_fg", "of_which_assisted_share": "lost_ast_share", "share_added_to_team": "team_ast_pts_change"}

    def iv(tr):
        rows_ = list(tr)
        x_real = np.array([r["excess_same"] for r in rows_])
        ys = [np.array([r[k] for r in rows_]) for k in IV_Y.values()]
        wins = sorted({r["window"] for r in rows_})
        Z = np.column_stack([[r["excess"] for r in rows_]] + [[float(r["window"] == wn) for r in rows_] for wn in wins])
        w = np.array([r["w"] for r in rows_])
        def est(i):
            first = wls(x_real[i], Z[i], w[i])[0]
            return np.array([wls(y[i], Z[i], w[i])[0] / first for y in ys] + [first])
        e = est(np.arange(len(rows_)))
        lo, hi = boot(est, [r["team"] for r in rows_])
        trio = lambda j: [round(float(e[j]), 3), round(float(lo[j]), 3), round(float(hi[j]), 3)]
        return {k: trio(j) for j, k in enumerate(IV_Y)} | {"first_stage": trio(len(IV_Y))}
    for kind in ("midseason", "offseason", "all"):
        q2[kind]["iv"] = iv([r for r in team_rows if kind == "all" or r["kind"] == kind])
    # out of sample: one window at a time, its own slope, and the slope of all the others
    q2["by_window"] = {}
    for wn in summary["windows"]:
        tr = [r for r in team_rows if r["window"] == wn]
        rest = [r for r in team_rows if r["window"] != wn]
        q2["by_window"][wn] = {"team_ast_pts_vs_excess": fit(tr, "team_ast_pts_change", ["excess"])["excess"],
                               "lost_ast_share_vs_excess": fit(tr, "lost_ast_share", ["excess"])["excess"],
                               "lost_beyond_volume_vs_excess": fit(tr, "lost_beyond_volume", ["excess"])["excess"],
                               "others_team_ast_pts_vs_excess": fit(rest, "team_ast_pts_change", ["excess"])["excess"] if rest else None}
    q2["rim_finisher_threshold"] = RIM_FINISHER
    summary["q2"] = q2

    # ---- Q3: team passing and his PAA per attempt
    q3 = {}
    for kind in ("midseason", "offseason", "all"):
        rs = [r for r in keep if (kind == "all" or r["kind"] == kind) and r["team_pass_before"] is not None
              and r["team_pass_after"] is not None and r["ast_share_before"] is not None and r["ast_share_after"] is not None]
        base = np.array([r["paa_pa_before"] for r in rs]); base -= np.average(base, weights=[r["w"] for r in rs])
        for r, b_ in zip(rs, base):
            r["d_paa_pa"] = r["paa_pa_after"] - r["paa_pa_before"]
            r["d_ast_share"] = r["ast_share_after"] - r["ast_share_before"]
            r["d_team_pass"] = r["team_pass_after"] - r["team_pass_before"]
            r["base"] = float(b_)
            r["good"] = float(b_ > 0)
            r["d_team_pass_good"] = r["d_team_pass"] * r["good"]
        sd = float(np.std([r["d_team_pass"] for r in rs]))
        f1 = fit(rs, "d_paa_pa", ["d_team_pass", "base"], cluster="id")
        f2 = fit(rs, "d_ast_share", ["d_team_pass", "base"], cluster="id")
        f3 = fit(rs, "d_paa_pa", ["d_team_pass", "d_team_pass_good", "base", "good"], cluster="id")
        per_sd = lambda v: [round(x * sd, 4) for x in v]
        q3[kind] = {"n": len(rs), "sd_team_pass_change": round(sd, 4),
                    "paa_pa_per_sd": per_sd(f1["d_team_pass"]), "regression_to_mean": f1["base"],
                    "ast_share_per_sd": per_sd(f2["d_team_pass"]),
                    "paa_pa_per_sd_extra_for_good": per_sd(f3["d_team_pass_good"])}
    for kind in ("midseason", "offseason"):
        cs = [c for c in stayers if c["kind"] == kind]
        rows_ = [{"y": c["after"]["paa_pa"] - c["before"]["paa_pa"], "x": c["before"]["paa_pa"], "window": c["window"],
                  "id": c["id"], "w": harmonic(c["before"]["att"], c["after"]["att"])} for c in cs]
        m = np.average([r["x"] for r in rows_], weights=[r["w"] for r in rows_])
        for r in rows_:
            r["x"] -= m
        q3[kind]["regression_to_mean_stayers"] = fit(rows_, "y", ["x"], cluster="id")["x"]
    summary["q3"] = q3

    # ---- Q4: out of sample for the player-level relations: fit on midseason, predict offseason; and
    # leave one window out
    def oos(train, test, target):
        if len(train) < 10 or len(test) < 10:
            return None
        X = lambda rs: np.column_stack([np.ones(len(rs)), [r["d_team_pass"] for r in rs]])
        y = lambda rs: np.array([r[target] for r in rs])
        w = lambda rs: np.array([r["w"] for r in rs])
        b = wls(y(train), X(train), w(train))
        pred = X(test) @ b
        yt, wt = y(test), w(test)
        mse = lambda p: float(np.average((yt - p) ** 2, weights=wt))
        null = np.full_like(yt, np.average(yt, weights=wt))
        return {"skill": round(1 - mse(pred) / mse(null), 3), "corr": round(float(np.corrcoef(pred, yt)[0, 1]), 3), "n_test": len(test)}
    allq = [r for r in keep if "d_team_pass" in r]
    q4 = {"mid_to_off": {t: oos([r for r in allq if r["kind"] == "midseason"], [r for r in allq if r["kind"] == "offseason"], t)
                         for t in ("d_ast_share", "d_paa_pa")},
          "leave_one_window_out": {wn: {t: oos([r for r in allq if r["window"] != wn], [r for r in allq if r["window"] == wn], t)
                                        for t in ("d_ast_share", "d_paa_pa")} for wn in summary["windows"]}}
    summary["q4"] = q4

    spot = sorted(keep, key=lambda r: -(r["ast_pts_pg_before"] or 0))[:12]
    summary["spotlight"] = [{k: (round(r[k], 3) if isinstance(r[k], float) else r[k]) for k in
                             ("window", "name", "old", "new", "gp_before", "gp_after", "ast_pts_pg_before", "ast_pts_pg_after",
                              "ast_share_before", "ast_share_after", "paa_pa_before", "paa_pa_after")} for r in spot]
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    json.dump(summary, sys.stdout, indent=1, ensure_ascii=False)


RIM_FINISHER = 0.40  # a newcomer with at least this share of his FGA at the rim counts as a rim finisher

if __name__ == "__main__":
    main()
