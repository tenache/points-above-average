"""From per-game counts to the numbers the page shows."""

from collections import defaultdict

# Leaderboard and versus-teammates minimum: his points over his team's games this season, so a
# player who stops playing falls off (45 points in game 1 drops below 5 after 9 more team games).
SEASON_MIN_PTS_PER_TEAM_GAME = 5
NIGHT_MIN_PTS = 10  # last-night minimum, points in the game


def game_date(game_id):
    return f"{game_id[:4]}-{game_id[4:6]}-{game_id[6:8]}"


def ratio(points, attempts):
    return points / attempts if attempts else None


def stint_team_games(games):
    """{(player, team): his team's games that count for him there}. A player's team games are
    his team's games this season; for a traded player, his old team's games until his first game
    for the new one, then the new team's from there on."""
    dates = defaultdict(list)  # team -> dates of its games
    first = defaultdict(dict)  # player -> {team: date of his first game for it}
    for g in sorted(games, key=lambda g: g["id"]):
        date = g["id"][:8]
        dates[g["away"]].append(date)
        dates[g["home"]].append(date)
        for pid, p in g["players"].items():
            first[pid].setdefault(p["team"], date)
    out = {}
    for pid, teams in first.items():
        order = sorted(teams, key=teams.get)
        for i, team in enumerate(order):
            start = teams[team] if i else ""
            end = teams[order[i + 1]] if i + 1 < len(order) else "99999999"
            out[(pid, team)] = sum(start <= d < end for d in dates[team])
    return out


# PAA counts plays (issue #45): a play ends with an attempt or a turnover, and an offensive rebound
# starts a new one, so a player's plays are his attempts plus his turnovers. A steal hands the other
# team 0.18 points more on its next play than a miss or a score does; a dead-ball turnover, nothing
# more (research/turnovers, research/plays). NBA only: EuroLeague box scores don't say which
# turnovers were steals, so there every turnover costs the league average.
STEAL_EXTRA = 0.18


# True shooting, the usual way: points over 2 × (FGA + 0.44 × FTA). Free throws the team hands to
# anyone (technicals and the like) are left out of his points and his FTA alike, as everywhere here.
TS_FTA = 0.44


def true_shooting(p):
    shots = p.get("fga", 0) + TS_FTA * p.get("fta", 0)
    return p["pts"] / (2 * shots) if shots else None


def plays(p):
    return p["att"] + p.get("tov", 0)


def steal_cost(p):
    """What his turnovers that were steals handed over beyond the league average."""
    return STEAL_EXTRA * p.get("stl_tov", 0)


def league_average(games):
    """Points per play, with the steals' extra taken out of the points, so that a turnover costs this,
    a steal this + STEAL_EXTRA, and the league's PAA adds up to 0."""
    lines = [p for g in games for p in g["players"].values()]
    return ratio(sum(p["pts"] - steal_cost(p) for p in lines), sum(plays(p) for p in lines))


def points_per_attempt(games):
    """The league's points per attempt, the base before #45: kept for the research that was done on it
    (research/assist_split, research/trades), so reruns match their saved results."""
    lines = [p for g in games for p in g["players"].values()]
    return ratio(sum(p["pts"] for p in lines), sum(p["att"] for p in lines))


def above_average(p, league):
    """Points minus the league average × plays, minus the steals' extra."""
    return p["pts"] - league * plays(p) - steal_cost(p)


# Assist credit (issue #20). The passer of a made, assisted field goal worth v points gets f × v of
# it and the shooter keeps the rest, so the two add up to the shot's points: nothing is counted twice.
# f = 1 − p_u / p_a for the shot's zone, p_a and p_u being the league's FG% on assisted and unassisted
# shots there; per assisted attempt the passer then averages (p_a − p_u) × v, the points the pass adds.
ZONES = ("rim", "short", "long", "three")  # 0–3 ft, 4–9 ft, twos from 10 ft or more, threes


def zone(value, distance):
    if value == "3":
        return "three"
    if not distance:
        return None  # the page didn't say: the shot isn't split
    feet = int(distance)
    return "rim" if feet <= 3 else "short" if feet <= 9 else "long"


def regression_share(seasons, zone_name):
    """p_a, p_u and f for a zone from play-by-play, which marks assists on makes only. Each player's
    attempts there are his assisted makes / p_a + his unassisted makes / p_u, so a least-squares fit
    (no intercept) of attempts on the two kinds of makes, one row per player and season, gives 1/p_a
    and 1/p_u. Sound at the rim and on short twos; on jumpers who shoots confounds it (good pull-up
    shooters are rarely assisted), so those zones use NBA.com's tracking instead.

    Unweighted on purpose: weighting rows by 1/attempts moves weight to low-volume players, whose
    make counts are the noisiest, and noise in the makes pulls the fit toward f = 0."""
    rows = defaultdict(lambda: [0, 0, 0])  # (season, player) -> [assisted makes, unassisted makes, attempts]
    for i, games in enumerate(seasons):
        for g in games:
            for shot in g.get("shots", ()):
                shooter, value, made, distance, _, passer = shot.split("|")
                if zone(value, distance) != zone_name:
                    continue
                row = rows[(i, shooter)]
                row[2] += 1
                if made == "1":
                    row[0 if passer else 1] += 1
    saa = sum(a * a for a, u, _ in rows.values())
    suu = sum(u * u for a, u, _ in rows.values())
    sau = sum(a * u for a, u, _ in rows.values())
    say = sum(a * n for a, u, n in rows.values())
    suy = sum(u * n for a, u, n in rows.values())
    det = saa * suu - sau * sau
    if not det:
        return None
    inv_a, inv_u = (say * suu - suy * sau) / det, (suy * saa - say * sau) / det
    if inv_a <= 0 or inv_u <= 0:
        return None  # no FG% fits: too few shots to say

    p_a, p_u = 1 / inv_a, 1 / inv_u
    return {"f": max(0.0, 1 - p_u / p_a), "p_a": p_a, "p_u": p_u, "source": "play-by-play",
            "fga": sum(n for _, _, n in rows.values())}


def tracking_share(tracking, kind):
    """f for jumpers from NBA.com tracking: pull-up FG% over catch-and-shoot FG%, each player compared
    only with himself, the seasons' sums added (paa/tracking.py, within_player)."""
    num = sum(t["within_player"][kind]["num"] for t in tracking)
    den = sum(t["within_player"][kind]["den"] for t in tracking)
    if not den:
        return None
    return {"f": max(0.0, 1 - num / den), "pull_up_over_catch": num / den, "source": "tracking",
            "player_seasons": sum(t["within_player"][kind]["players"] for t in tracking)}


def assist_shares(seasons, tracking):
    """{zone: {"f": passer's share, ...how it was found}} from this season's and last season's games
    and tracking copies, or None when a zone can't be worked out (no tracking copy, say)."""
    shares = {"rim": regression_share(seasons, "rim"), "short": regression_share(seasons, "short"),
              "long": tracking_share(tracking, "two"), "three": tracking_share(tracking, "three")}
    return shares if all(shares.values()) else None


def assist_credit(games, shares):
    """{player: [points credited to him as the passer, points his passers took from his makes]}."""
    out = defaultdict(lambda: [0.0, 0.0])
    for g in games:
        for shot in g.get("shots", ()):
            shooter, value, made, distance, _, passer = shot.split("|")
            z = zone(value, distance)
            if made != "1" or not passer or z is None:
                continue
            credit = shares[z]["f"] * int(value)
            out[passer][0] += credit
            out[shooter][1] += credit
    return out


def assists(games):
    """{player: assists}: his passes that led to a made field goal, as the play-by-play names them.
    Every assisted make counts, with or without a distance (assist_credit skips those)."""
    out = defaultdict(int)
    for g in games:
        for shot in g.get("shots", ()):
            _, _, made, _, _, passer = shot.split("|")
            if made == "1" and passer:
                out[passer] += 1
    return out


# Offensive rebounds above average (#51), counted in boards. To the team an offensive rebound is worth
# a new play. How much of that the rebounder earned couldn't be measured (research/orb_price), so PAA
# and PAA with assists leave it out, and a third column (#59) adds it at the plain value: L per board
# above average, every one counted as his own, as PAA counts points. A player's chances are his minutes
# × his team's reboundable misses per minute; e, the league's offensive rebounds per chance, makes the
# column add up to 0 over the league.
REGULATION_MINUTES, OVERTIME_MINUTES = 48, 5


def misses_per_minute(games):
    """{team: its reboundable misses per minute of its games}."""
    misses, minutes = defaultdict(int), defaultdict(int)
    for g in games:
        length = REGULATION_MINUTES + OVERTIME_MINUTES * max(g["periods"] - 4, 0)
        for team, n in g["misses"].items():
            misses[team] += n
            minutes[team] += length
    return {team: misses[team] / minutes[team] for team in minutes}


def offensive_rebounds(games, totals):
    """(e, {player: his chances}): his minutes with each team, from the season totals page, × that team's
    misses per minute. None without totals, or if a game was saved before misses were read.

    Minutes come from the totals page and offensive rebounds from the saved games: on a day when one
    has a game the other doesn't yet, a player's number is about a game off until the next fetch, and
    a game he played without a recorded play (minutes, but not in our games) stays a game's chances
    off for good. The check line counts such players."""
    if not totals or not games or any("misses" not in g for g in games):
        return None
    rate = misses_per_minute(games)
    chances = {pid: sum(mp * rate[team] for team, mp in t["mp_team"].items())
               for pid, t in totals.items() if t.get("mp_team") and all(team in rate for team in t["mp_team"])}
    orbs = defaultdict(int)
    for g in games:
        for pid, p in g["players"].items():
            orbs[pid] += p["orb"]
    total = sum(chances.values())
    return (sum(orbs[pid] for pid in chances) / total, chances) if total else None


# Steals above average (#74), the other side of a turnover. PAA already charges every turnover to the
# player who lost the ball (L, and STEAL_EXTRA more for a steal); the stealer gets nothing there. A
# fourth column adds him at the plain value, as the third does offensive rebounds: L per steal above
# average, every one counted as his own. L and not L + STEAL_EXTRA: the fast break's extra is already
# in the points of whoever scores it. A player's chances are his minutes × the field-goal attempts and
# turnovers his team's opponents had per minute (a trip to the line can't be stolen); e, the league's
# steals per chance, makes the column add up to 0. Steals, minutes and the games they're divided by all
# come from the season totals page, so they're of the same games; the PAA part is of our saved games.
# A play is charged to the ball handler (L + STEAL_EXTRA) and credited to the stealer (L), as a missed
# shot is to the shooter and its offensive rebound to the rebounder: above average, the league stays at 0.


def opponent_plays_per_minute(games):
    """{team: its opponents' field-goal attempts and turnovers per minute of its games}: the plays that
    could be stolen, without trips to the line."""
    against, minutes = defaultdict(int), defaultdict(int)
    for g in games:
        length = REGULATION_MINUTES + OVERTIME_MINUTES * max(g["periods"] - 4, 0)
        ran = defaultdict(int)
        for p in g["players"].values():
            ran[p["team"]] += p.get("fga", 0) + p.get("tov", 0)
        for team, opponent in ((g["away"], g["home"]), (g["home"], g["away"])):
            against[team] += ran[opponent]
            minutes[team] += length
    return {team: against[team] / minutes[team] for team in minutes}


def steals(games, totals):
    """(e, {player: his chances}): his minutes with each team, from the season totals page, × that team's
    opponents' plays per minute. None without totals, without steals on them (fetched before they were
    read), or if a game was saved before periods were read."""
    if not totals or not games or any("periods" not in g for g in games):
        return None
    rate = opponent_plays_per_minute(games)
    chances = {pid: sum(mp * rate[team] for team, mp in t["mp_team"].items())
               for pid, t in totals.items()
               if "stl" in t and t.get("mp_team") and all(team in rate for team in t["mp_team"])}
    total, stolen = sum(chances.values()), sum(totals[pid]["stl"] for pid in chances)
    return (stolen / total, chances) if total and stolen else None


def season(games, names=None, min_pts=SEASON_MIN_PTS_PER_TEAM_GAME, shares=None, totals=None):
    """One row per player for the season, sorted by PAA per game (best first). With assist shares,
    each row also has PAA with assists: his PAA, plus what his passes earned, minus his passers' part
    of his assisted makes. A player with no plays gets no row, so his passes don't show. With the
    season totals, each row also has his offensive rebounds above average per game (None when his
    minutes aren't on the totals page), and with both, PAA with assists and offensive rebounds: plus L
    for each offensive rebound above average. Likewise his steals (from the totals page) and steals
    above average per game, and the fourth number per game, PAA with assists, offensive rebounds and
    steals: plus L for each steal above average a game."""
    names = names or {}
    league = league_average(games)
    credit = assist_credit(games, shares) if shares else None
    passes = assists(games) if shares else None
    rebounds = offensive_rebounds(games, totals)
    thefts = steals(games, totals)
    played = stint_team_games(games)
    rows = {}
    for g in sorted(games, key=lambda g: g["id"]):
        for pid, p in g["players"].items():
            row = rows.setdefault(pid, {"id": pid, "name": names.get(pid) or p["name"], "team": p["team"],
                                        "gp": 0, "pts": 0, "att": 0, "fga": 0, "fta": 0,
                                        "tov": 0, "stl_tov": 0, "orb": 0})
            row["team"] = p["team"]  # the latest team, for traded players
            row["gp"] += 1
            row["pts"] += p["pts"]
            row["att"] += p["att"]
            row["fga"] += p.get("fga", 0)
            row["fta"] += p.get("fta", 0)
            row["tov"] += p.get("tov", 0)
            row["stl_tov"] += p.get("stl_tov", 0)
            row["orb"] += p.get("orb", 0)
    out = []
    for row in rows.values():
        row["plays"] = plays(row)
        if not row["plays"]:
            continue
        row["ppg"] = row["pts"] / row["gp"]
        row["ts"] = true_shooting(row)
        row["plays_pg"] = row["plays"] / row["gp"]
        row["tov_pg"] = row["tov"] / row["gp"]
        row["ppp"] = row["pts"] / row["plays"]
        row["paa"] = above_average(row, league)
        row["paa_pp"] = row["paa"] / row["plays"]
        row["paa_pg"] = row["paa"] / row["gp"]
        row["team_gp"] = sum(n for (p, _), n in played.items() if p == row["id"])
        row["pts_per_team_game"] = row["pts"] / row["team_gp"]
        row["qualified"] = row["pts_per_team_game"] >= min_pts
        if credit is not None:
            got, given = credit.get(row["id"], (0.0, 0.0))
            row["ast_pts"] = got
            row["paa_ast"] = row["paa"] + got - given
            row["paa_ast_pg"] = row["paa_ast"] / row["gp"]
            row["ast"] = passes.get(row["id"], 0)
            row["ast_pg"] = row["ast"] / row["gp"]
        if rebounds:
            e, chances = rebounds
            row["orb_pg"] = row["orb"] / row["gp"]
            c = chances.get(row["id"])
            row["orb_above_pg"] = None if c is None else (row["orb"] - e * c) / row["gp"]
            if credit is not None:
                row["paa_ast_orb"] = None if c is None else row["paa_ast"] + league * (row["orb"] - e * c)
                row["paa_ast_orb_pg"] = None if c is None else row["paa_ast_orb"] / row["gp"]
        if thefts:
            e, chances = thefts
            c = chances.get(row["id"])
            # Per game over the totals page's games, the same games as the steals and minutes: on a day
            # when the page has a game our saved games don't yet, his gp is one short.
            g = c is not None and totals[row["id"]].get("g")
            row["stl"] = totals[row["id"]]["stl"] if g else None
            row["stl_pg"] = row["stl"] / g if g else None
            row["stl_above_pg"] = (row["stl"] - e * c) / g if g else None
            if rebounds and credit is not None:
                ok = g and row["paa_ast_orb_pg"] is not None
                row["paa_ast_orb_stl_pg"] = row["paa_ast_orb_pg"] + league * row["stl_above_pg"] if ok else None
        out.append(row)
    out.sort(key=lambda r: -r["paa_pg"])
    return league, out


def versus_teammates(games, names=None, min_pts=SEASON_MIN_PTS_PER_TEAM_GAME):
    """One row per player and team: his points per play minus his teammates', counting only the
    games he played for that team, each steal he gave up as STEAL_EXTRA points less (as in PAA).
    Sorted by that gap."""
    names = names or {}
    stints = defaultdict(lambda: {"gp": 0, "pts": 0, "net": 0.0, "plays": 0, "team_net": 0.0, "team_plays": 0})
    for g in games:
        team_totals = defaultdict(lambda: [0.0, 0])
        for p in g["players"].values():
            team_totals[p["team"]][0] += p["pts"] - steal_cost(p)
            team_totals[p["team"]][1] += plays(p)
        for pid, p in g["players"].items():
            stint = stints[(pid, p["team"])]
            stint["name"] = names.get(pid) or p["name"]
            stint["gp"] += 1
            stint["pts"] += p["pts"]
            stint["net"] += p["pts"] - steal_cost(p)
            stint["plays"] += plays(p)
            stint["team_net"] += team_totals[p["team"]][0]
            stint["team_plays"] += team_totals[p["team"]][1]
    played = stint_team_games(games)
    out = []
    for (pid, team), s in stints.items():
        rest_net, rest_plays = s["team_net"] - s["net"], s["team_plays"] - s["plays"]
        if not s["plays"] or not rest_plays:
            continue
        ppp, rest = s["net"] / s["plays"], rest_net / rest_plays
        out.append({"id": pid, "name": s["name"], "team": team, "gp": s["gp"],
                    "ppg": s["pts"] / s["gp"], "plays": s["plays"], "ppp": ppp, "rest_ppp": rest,
                    "diff": ppp - rest, "team_gp": played[(pid, team)],
                    "qualified": s["pts"] / played[(pid, team)] >= min_pts})
    out.sort(key=lambda r: -r["diff"])
    return out


def nights(games, names=None, min_pts=NIGHT_MIN_PTS, shares=None):
    """{date: rows} with every player's game line, PAA measured against the league average
    through that date, so a night's numbers never change later.
    With assist shares, each line also has PAA with assists for that game (its credit is the
    season's own, game by game, so a player's lines add up to his season row, except passes in a
    game where he had no play: that game has no line), and qualified_ast:
    at least min_pts counting the points his passes earned. The shares are the season's current
    ones, so a past night's PAA with assists moves a little when they're worked out again."""
    names = names or {}
    by_date = defaultdict(list)
    for g in games:
        by_date[game_date(g["id"])].append(g)
    out = {}
    points = count = 0
    for date in sorted(by_date):
        for g in by_date[date]:
            for p in g["players"].values():
                points += p["pts"] - steal_cost(p)
                count += plays(p)
        league = ratio(points, count)
        rows = []
        for g in by_date[date]:
            credit = assist_credit([g], shares) if shares else None
            passes = assists([g]) if shares else None
            for pid, p in g["players"].items():
                n = plays(p)
                if not n:
                    continue
                opponent = g["home"] if p["team"] == g["away"] else g["away"]
                paa = above_average(p, league)
                rows.append({"id": pid, "name": names.get(pid) or p["name"], "team": p["team"],
                             "opp": opponent, "game": g["id"], "pts": p["pts"], "att": p["att"],
                             "tov": p.get("tov", 0), "stl_tov": p.get("stl_tov", 0), "plays": n,
                             "ppp": p["pts"] / n, "paa_pp": paa / n, "paa": paa, "ts": true_shooting(p),
                             "qualified": p["pts"] >= min_pts})
                if "orb" in p:
                    rows[-1]["orb"] = p["orb"]
                if credit is not None:
                    got, given = credit.get(pid, (0.0, 0.0))
                    rows[-1].update(ast_pts=got, paa_ast=rows[-1]["paa"] + got - given,
                                    qualified_ast=p["pts"] + got >= min_pts, ast=passes.get(pid, 0))
        rows.sort(key=lambda r: (-r["paa"], r["name"] or r["id"]))
        out[date] = {"league_ppp": league, "rows": rows}
    return out


def check(games, totals):
    """Players whose parsed season totals differ from Basketball-Reference's own."""
    mine = defaultdict(lambda: {"fga": 0, "fta": 0, "tov": 0, "pts": 0, "orb": 0, "stl": 0, "g": 0})
    # Games saved before steals were read (#74) don't have them: steals are checked once every game does.
    keys = ("g", "fga", "fta", "tov", "pts", "orb") + (("stl",) if all("stl" in p for g in games for p in g["players"].values()) else ())
    for g in games:
        for pid, p in g["players"].items():
            m = mine[pid]
            m["g"] += 1
            m["fga"] += p["fga"]
            m["fta"] += p["fta"] + p["other_fta"]
            m["tov"] += p.get("tov", 0)
            m["pts"] += p["pts"] + p["other_ftm"]
            m["orb"] += p.get("orb", 0)
            m["stl"] += p.get("stl", 0)
    problems = []
    for pid, official in totals.items():
        m = mine.get(pid, {"fga": 0, "fta": 0, "tov": 0, "pts": 0, "orb": 0, "stl": 0, "g": 0})
        # Totals saved before turnovers (or offensive rebounds) were read don't have them: those are
        # checked from the next fetch.
        diff = {k: m[k] - official[k] for k in keys
                if k in official and m[k] != official[k]}
        if diff:
            problems.append({"id": pid, "name": official["name"], "diff": diff})
    for pid in mine.keys() - totals.keys():
        problems.append({"id": pid, "name": pid, "diff": {"missing_from_totals": True}})
    return problems
