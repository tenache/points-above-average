from datetime import date

import pytest

from paa import parse, stats, update


def line(team, pts, att, **extra):
    p = parse.new_player()
    p.update(team=team, pts=pts, att=att, fga=att, **extra)
    return p


def game(gid, away, home, players):
    return {"id": gid, "away": away, "home": home, "players": players, "unparsed": []}


def test_the_examples_with_an_average_of_one():
    # League: 10 points on 10 attempts. A made 2 is +1; a made 2 and a miss is 0.
    games = [game("202611010HHH", "AAA", "HHH", {
        "one": line("AAA", 2, 1), "two": line("AAA", 2, 2), "rest": line("HHH", 6, 7)})]
    league, rows = stats.season(games)
    by_id = {r["id"]: r for r in rows}
    assert league == 1
    assert by_id["one"]["paa_pp"] == 1 and by_id["one"]["paa"] == 1
    assert by_id["two"]["paa_pp"] == 0 and by_id["two"]["paa"] == 0
    assert [r["id"] for r in rows][0] == "one"


def test_a_turnover_is_a_play_and_a_steal_costs_more():
    # 12 points, 10 attempts, 2 turnovers (one a steal): L = (12 - 0.18) / 12.
    games = [game("202611010HHH", "AAA", "HHH", {
        "shooter": line("AAA", 12, 8), "loser": line("AAA", 0, 2, tov=2, stl_tov=1)})]
    league, rows = stats.season(games)
    by_id = {r["id"]: r for r in rows}
    assert league == pytest.approx((12 - stats.STEAL_EXTRA) / 12)
    assert by_id["loser"]["plays"] == 4 and by_id["loser"]["tov"] == 2
    assert by_id["loser"]["paa"] == pytest.approx(-4 * league - stats.STEAL_EXTRA)
    assert by_id["shooter"]["paa"] == pytest.approx(12 - 8 * league)
    assert by_id["loser"]["paa_pp"] == pytest.approx(by_id["loser"]["paa"] / 4)
    assert sum(r["paa"] for r in rows) == pytest.approx(0)  # the league adds up to 0


def test_a_player_with_only_turnovers_gets_a_row():
    games = [game("202611010HHH", "AAA", "HHH", {"a": line("AAA", 10, 10), "b": line("AAA", 0, 0, tov=1)})]
    league, rows = stats.season(games)
    by_id = {r["id"]: r for r in rows}
    assert league == pytest.approx(10 / 11) and by_id["b"]["paa"] == pytest.approx(-10 / 11)


def test_games_saved_before_turnovers_count_attempts_only():
    p = line("AAA", 10, 5)
    del p["tov"], p["stl_tov"]
    assert stats.plays(p) == 5 and stats.steal_cost(p) == 0


def test_leaderboard_minimum_is_points_per_team_game():
    # Thomas's example: 45 points in game 1, then out. 45 / 9 team games = 5 (still on);
    # 45 / 10 = 4.5 (off).
    first = game("202611010HHH", "AAA", "HHH", {"star": line("AAA", 45, 20), "mate": line("AAA", 10, 10)})
    rest = [game(f"202611{d:02d}0HHH", "AAA", "HHH", {"mate": line("AAA", 10, 10)}) for d in range(2, 11)]
    _, rows = stats.season([first] + rest[:8])
    star = {r["id"]: r for r in rows}["star"]
    assert (star["team_gp"], star["qualified"]) == (9, True)
    _, rows = stats.season([first] + rest)
    star = {r["id"]: r for r in rows}["star"]
    assert (star["gp"], star["team_gp"], star["pts_per_team_game"], star["qualified"]) == (1, 10, 4.5, False)
    mates = {r["id"]: r for r in stats.versus_teammates([first] + rest)}
    assert not mates["star"]["qualified"] and mates["star"]["team_gp"] == 10


def test_a_traded_player_counts_his_old_team_until_the_trade_then_the_new_one():
    # 20 points a game for 4 games with AAA, then 2 games with BBB (whose season is 6 games long):
    # 120 points over 4 + 2 team games, not over BBB's 6.
    games = [game(f"2026110{d}0HHH", "AAA", "HHH", {"t": line("AAA", 20, 10), "m": line("AAA", 5, 5)})
             for d in range(1, 5)]
    games += [game(f"2026110{d}0HHH", "BBB", "HHH", {"b": line("BBB", 5, 5)}) for d in range(1, 5)]
    games += [game(f"2026110{d}0HHH", "BBB", "HHH", {"t": line("BBB", 0, 5), "b": line("BBB", 5, 5)})
              for d in (5, 6)]
    _, rows = stats.season(games)
    traded = {r["id"]: r for r in rows}["t"]
    assert (traded["team"], traded["team_gp"]) == ("BBB", 6)
    stints = {(r["id"], r["team"]): r for r in stats.versus_teammates(games)}
    assert stints[("t", "AAA")]["team_gp"] == 4 and stints[("t", "BBB")]["team_gp"] == 2


def test_players_without_attempts_count_games_but_get_no_row():
    games = [game("202611010HHH", "AAA", "HHH", {"a": line("AAA", 10, 5), "b": line("AAA", 0, 0)}),
             game("202611020HHH", "AAA", "HHH", {"a": line("AAA", 0, 0)})]
    _, rows = stats.season(games)
    assert [(r["id"], r["gp"], r["ppg"]) for r in rows] == [("a", 2, 5)]


def test_versus_teammates_uses_only_his_games_and_his_team():
    games = [
        game("202611010HHH", "AAA", "HHH", {"star": line("AAA", 30, 20), "mate": line("AAA", 10, 10),
                                            "opp": line("HHH", 50, 10)}),
        game("202611020HHH", "AAA", "HHH", {"mate": line("AAA", 100, 10)}),
    ]
    rows = {r["id"]: r for r in stats.versus_teammates(games)}
    assert rows["star"]["rest_ppp"] == 1  # only the first game's teammate, not the 100 points
    assert rows["star"]["diff"] == pytest.approx(0.5)
    assert "opp" not in rows  # his team had nobody else, the other team's players aren't teammates


def test_versus_teammates_counts_turnovers_and_steals_as_paa_does():
    games = [game("202611010HHH", "AAA", "HHH", {"star": line("AAA", 20, 8, tov=2, stl_tov=1),
                                                  "mate": line("AAA", 10, 10)})]
    rows = {r["id"]: r for r in stats.versus_teammates(games)}
    assert rows["star"]["plays"] == 10
    assert rows["star"]["ppp"] == pytest.approx((20 - stats.STEAL_EXTRA) / 10)
    assert rows["mate"]["rest_ppp"] == pytest.approx((20 - stats.STEAL_EXTRA) / 10)


def test_a_player_alone_on_his_team_has_no_teammates_row():
    games = [game("202611010HHH", "AAA", "HHH", {"solo": line("AAA", 10, 5), "opp": line("HHH", 5, 5)})]
    assert stats.versus_teammates(games) == []


def test_traded_player_gets_one_row_per_team():
    games = [game("202611010HHH", "AAA", "HHH", {"t": line("AAA", 10, 5), "m": line("AAA", 5, 5)}),
             game("202611020HHH", "BBB", "HHH", {"t": line("BBB", 10, 10), "n": line("BBB", 10, 5)})]
    rows = stats.versus_teammates(games)
    assert sorted((r["id"], r["team"]) for r in rows if r["id"] == "t") == [("t", "AAA"), ("t", "BBB")]
    _, season = stats.season(games)
    assert {r["id"]: r for r in season}["t"]["team"] == "BBB"


def test_nights_use_the_league_average_through_that_night():
    games = [game("202611010HHH", "AAA", "HHH", {"a": line("AAA", 10, 10), "h": line("HHH", 10, 10)}),
             game("202611020HHH", "AAA", "HHH", {"a": line("AAA", 30, 10), "h": line("HHH", 10, 10)})]
    nights = stats.nights(games)
    assert nights["2026-11-01"]["league_ppp"] == 1
    assert nights["2026-11-02"]["league_ppp"] == pytest.approx(60 / 40)
    rows = {r["id"]: r for r in nights["2026-11-02"]["rows"]}
    assert rows["a"]["paa_pp"] == pytest.approx(3 - 1.5)
    assert rows["a"]["opp"] == "HHH" and rows["h"]["opp"] == "AAA"
    assert rows["a"]["qualified"] and rows["h"]["qualified"]
    assert not {r["id"]: r for r in stats.nights(
        [game("202611030HHH", "AAA", "HHH", {"x": line("AAA", 9, 3)})])["2026-11-03"]["rows"]}["x"]["qualified"]


def test_check_reports_differences_with_official_totals():
    games = [game("202611010HHH", "AAA", "HHH", {"a": line("AAA", 10, 5, fta=2, other_fta=1, other_ftm=1)})]
    ok = {"a": {"name": "A", "g": 1, "fga": 5, "fta": 3, "pts": 11}}
    assert stats.check(games, ok) == []
    off = {"a": {"name": "A", "g": 1, "fga": 6, "fta": 3, "pts": 11}}
    assert stats.check(games, off) == [{"id": "a", "name": "A", "diff": {"fga": -1}}]
    turnovers = {"a": {"name": "A", "g": 1, "fga": 5, "fta": 3, "tov": 1, "pts": 11}}
    assert stats.check(games, turnovers) == [{"id": "a", "name": "A", "diff": {"tov": -1}}]


@pytest.mark.parametrize("today, expected", [
    (date(2026, 9, 30), []),
    (date(2026, 10, 25), ["october"]),
    (date(2026, 11, 24), ["october", "november"]),
    (date(2027, 1, 3), ["october", "november", "december", "january"]),
    (date(2027, 8, 1), ["october", "november", "december", "january", "february", "march", "april", "may", "june"]),
])
def test_months_to_check(today, expected):
    assert update.months_to_check(today) == expected


def test_paa_per_game_is_the_season_total_over_his_games_and_orders_the_rows():
    # League: 40 points on 40 attempts = 1.0. Volume shooter: 30 on 20 in each of 2 games, +10 a game.
    # Efficient bench player: 6 on 2 in 1 game, +4 a game but a far better rate.
    games = [game("202611010HHH", "AAA", "HHH", {"vol": line("AAA", 30, 20), "bench": line("AAA", 6, 2),
                                                  "h": line("HHH", 0, 0)}),
             game("202611020HHH", "AAA", "HHH", {"vol": line("AAA", 30, 20), "miss": line("HHH", 0, 16)})]
    league, rows = stats.season(games)
    assert league == 66 / 58
    by_id = {r["id"]: r for r in rows}
    assert by_id["vol"]["paa_pg"] == by_id["vol"]["paa"] / 2
    assert [r["id"] for r in rows] == sorted(by_id, key=lambda k: -by_id[k]["paa_pg"])
    assert by_id["bench"]["paa_pp"] > by_id["vol"]["paa_pp"] and rows[0]["id"] == "vol"


def test_a_night_counts_turnovers_in_the_average_and_the_line():
    rows = stats.nights([game("202611010HHH", "AAA", "HHH", {
        "a": line("AAA", 12, 6, tov=2, stl_tov=2), "h": line("HHH", 8, 8)})])["2026-11-01"]
    league = (20 - 2 * stats.STEAL_EXTRA) / 16
    assert rows["league_ppp"] == pytest.approx(league)
    a = {r["id"]: r for r in rows["rows"]}["a"]
    assert (a["att"], a["tov"], a["stl_tov"], a["plays"]) == (6, 2, 2, 8)
    assert a["paa"] == pytest.approx(12 - 8 * league - 2 * stats.STEAL_EXTRA)


def test_a_night_row_carries_the_game_s_points_above_average():
    rows = stats.nights([game("202611010HHH", "AAA", "HHH", {"a": line("AAA", 12, 6), "h": line("HHH", 6, 6)})])
    row = {r["id"]: r for r in rows["2026-11-01"]["rows"]}["a"]
    assert row["paa"] == 12 - 1.5 * 6


def test_a_night_row_carries_his_offensive_rebounds_when_the_game_counts_them():
    rows = stats.nights([game("202611010HHH", "AAA", "HHH", {"a": line("AAA", 12, 6, orb=3), "h": line("HHH", 6, 6)})])
    by_id = {r["id"]: r for r in rows["2026-11-01"]["rows"]}
    assert (by_id["a"]["orb"], by_id["h"]["orb"]) == (3, 0)
    # Box scores without them (EuroLeague) leave the field out rather than show a false 0.
    bare = {k: v for k, v in line("AAA", 12, 6).items() if k != "orb"}
    rows = stats.nights([game("202611010HHH", "AAA", "HHH", {"a": bare})])
    assert "orb" not in rows["2026-11-01"]["rows"][0]


def test_true_shooting_on_the_season_and_on_a_night():
    # 20 points on 10 FGA and 5 FTA: 20 / (2 × (10 + 0.44 × 5)) = 20 / 24.4.
    lines = {"a": line("AAA", 20, 12, fta=5), "h": line("HHH", 0, 0)}
    lines["a"]["fga"] = 10
    games = [game("202611010HHH", "AAA", "HHH", lines)]
    night = {r["id"]: r for r in stats.nights(games)["2026-11-01"]["rows"]}
    assert night["a"]["ts"] == pytest.approx(20 / 24.4)
    season = {r["id"]: r for r in stats.season(games)[1]}
    assert season["a"]["ts"] == pytest.approx(20 / 24.4)
    assert stats.true_shooting({"pts": 0, "fga": 0, "fta": 0}) is None


def test_a_night_is_ordered_by_the_game_s_points_above_average():
    # League 1.0 that night. Volume: 20 on 10 (+10, rate +1.0). Efficient: 6 on 2 (+4, rate +2.0).
    rows = stats.nights([game("202611010HHH", "AAA", "HHH", {"vol": line("AAA", 20, 10), "eff": line("AAA", 6, 2),
                                                             "h": line("HHH", 0, 14)})])["2026-11-01"]["rows"]
    assert [r["id"] for r in rows] == ["vol", "eff", "h"]


SHARES = {"rim": {"f": 0.25}, "short": {"f": 0.2}, "long": {"f": 0.05}, "three": {"f": 0.1}}


def tracked(two, three):
    return {"within_player": {"two": {"num": two[0], "den": two[1], "players": 1},
                              "three": {"num": three[0], "den": three[1], "players": 1}}}


@pytest.mark.parametrize("value, distance, expected", [
    ("2", "0", "rim"), ("2", "3", "rim"), ("2", "4", "short"), ("2", "9", "short"), ("2", "10", "long"),
    ("2", "22", "long"), ("3", "22", "three"), ("3", "", "three"), ("2", "", None)])
def test_zones(value, distance, expected):
    assert stats.zone(value, distance) == expected


def test_an_assisted_make_is_split_and_a_miss_gives_the_passer_nothing():
    # League: 8 points on 8 attempts. A made, assisted 2 at the rim: the passer gets 0.25 × 2 = 0.5,
    # the shooter keeps 2 − 0.5 − 1 = +0.5. A made, assisted 3: 0.1 × 3 = 0.3 to the passer.
    shots = ["s|2|1|0|layup|p", "s|2|0|0|layup|p", "s|3|1|25|jump shot|p", "p|2|0|15|jump shot|"]  # a miss naming a passer: still nothing
    games = [dict(game("202611010HHH", "AAA", "HHH", {
        "s": line("AAA", 5, 3), "p": line("AAA", 0, 1), "rest": line("HHH", 3, 4)}), shots=shots)]
    _, rows = stats.season(games, shares=SHARES)
    by_id = {r["id"]: r for r in rows}
    assert by_id["p"]["ast_pts"] == pytest.approx(0.8)
    assert by_id["p"]["paa_ast"] == pytest.approx(by_id["p"]["paa"] + 0.8)
    assert by_id["s"]["ast_pts"] == 0
    assert by_id["s"]["paa_ast"] == pytest.approx(by_id["s"]["paa"] - 0.8)
    assert by_id["rest"]["paa_ast"] == by_id["rest"]["paa"]
    assert by_id["p"]["paa_ast_pg"] == by_id["p"]["paa_ast"]  # one game


def test_with_assists_adds_up_to_the_same_league_total():
    shots = ["a|2|1|2|layup|b", "b|3|1|24|jump shot|a", "a|2|1|6|floater|c", "c|2|1|14|jump shot|b",
             "c|2|0|1|layup|", "b|2|1||dunk|a"]  # the last has no distance: not split
    games = [dict(game("202611010HHH", "AAA", "HHH", {
        "a": line("AAA", 6, 4), "b": line("AAA", 7, 3), "c": line("HHH", 2, 3)}), shots=shots)]
    _, rows = stats.season(games, shares=SHARES)
    assert sum(r["paa_ast"] for r in rows) == pytest.approx(sum(r["paa"] for r in rows))
    by_id = {r["id"]: r for r in rows}
    _, rows = stats.season(games + [game("202611020HHH", "AAA", "HHH", {"a": line("AAA", 2, 2)})], shares=SHARES)
    a = {r["id"]: r for r in rows}["a"]
    assert a["paa_ast_pg"] == pytest.approx(a["paa_ast"] / 2)
    assert by_id["a"]["ast_pts"] == pytest.approx(0.3)  # only b's three; the dunk without a distance isn't split
    assert by_id["b"]["ast_pts"] == pytest.approx(0.5 + 0.1)


def test_no_shares_no_assist_columns():
    _, rows = stats.season([game("202611010HHH", "AAA", "HHH", {"a": line("AAA", 2, 2)})])
    assert "paa_ast" not in rows[0]


def test_the_regression_finds_the_assisted_and_unassisted_fg_pct():
    # p_a = 0.8, p_u = 0.5 at the rim: attempts = assisted makes / 0.8 + unassisted makes / 0.5.
    def shots(player, assisted, unassisted, misses):
        return ([f"{player}|2|1|0|layup|x"] * assisted + [f"{player}|2|1|0|layup|"] * unassisted
                + [f"{player}|2|0|0|layup|"] * misses + [f"{player}|3|1|25|jump shot|x"])  # threes don't count
    games = [{"shots": shots("a", 8, 5, 2 + 5)}, {"shots": shots("b", 4, 10, 1 + 10)}]  # 8/.8 + 5/.5 = 20 attempts
    share = stats.regression_share([games], "rim")
    assert (share["p_a"], share["p_u"], share["f"]) == (pytest.approx(0.8), pytest.approx(0.5), pytest.approx(1 - 0.5 / 0.8))
    assert share["fga"] == 20 + 25
    assert stats.regression_share([games], "short") is None  # no shots there


def test_a_player_is_one_row_per_season_in_the_regression():
    # The same player in two seasons: two rows, not one, so each season fits on its own terms.
    one = [{"shots": ["a|2|1|0|layup|x"] * 8 + ["a|2|1|0|layup|"] * 5 + ["a|2|0|0|layup|"] * 7}]
    two = [{"shots": ["a|2|1|0|layup|x"] * 4 + ["a|2|1|0|layup|"] * 10 + ["a|2|0|0|layup|"] * 11}]
    assert stats.regression_share([one, two], "rim")["p_a"] == pytest.approx(0.8)
    assert stats.regression_share([one + two], "rim") is None  # one row: two unknowns can't be found


def test_jumpers_and_threes_come_from_tracking_pooled_over_seasons():
    tracking = [tracked((90, 100), (80, 100)), tracked((100, 100), (100, 100))]
    assert stats.tracking_share(tracking, "two")["f"] == pytest.approx(1 - 190 / 200)
    assert stats.tracking_share(tracking, "three")["f"] == pytest.approx(1 - 180 / 200)
    assert stats.tracking_share([tracked((120, 100), (1, 1))], "two")["f"] == 0  # never negative
    assert stats.tracking_share([], "two") is None


def test_no_tracking_copy_no_split():
    games = [{"shots": ["a|2|1|0|layup|x"] * 8 + ["a|2|1|0|layup|"] * 5 + ["a|2|0|0|layup|"] * 7
                       + ["b|2|1|0|layup|x"] * 4 + ["b|2|1|0|layup|"] * 10 + ["b|2|0|0|layup|"] * 11
                       + ["a|2|1|5|floater|x"] * 8 + ["a|2|1|5|floater|"] * 5 + ["a|2|0|5|floater|"] * 7
                       + ["b|2|1|5|floater|x"] * 4 + ["b|2|1|5|floater|"] * 10 + ["b|2|0|5|floater|"] * 11}]
    assert stats.assist_shares([games], []) is None
    shares = stats.assist_shares([games], [tracked((90, 100), (80, 100))])
    assert {z: round(v["f"], 3) for z, v in shares.items()} == {"rim": 0.375, "short": 0.375, "long": 0.1, "three": 0.2}


def test_the_regression_never_gives_a_negative_share_or_impossible_fg_pct():
    # p_a 0.5 under p_u 0.8: f would be negative, so it is 0.
    def shots(player, assisted, unassisted, attempts):
        return ([f"{player}|2|1|0|layup|x"] * assisted + [f"{player}|2|1|0|layup|"] * unassisted
                + [f"{player}|2|0|0|layup|"] * (attempts - assisted - unassisted))
    share = stats.regression_share([[{"shots": shots("a", 4, 8, 18) + shots("b", 6, 4, 17)}]], "rim")
    assert share["p_a"] == pytest.approx(0.5) and share["f"] == 0
    # 1 assisted make in 5 attempts, then 1 + 1 makes in 2: 1/p_a = 5 and 1/p_u = -3 fit exactly. No share.
    weird = [{"shots": ["a|2|1|0|layup|x"] + ["a|2|0|0|layup|"] * 4 + ["b|2|1|0|layup|x", "b|2|1|0|layup|"]}]
    assert stats.regression_share([weird], "rim") is None


def test_with_assists_per_game_is_over_his_games_not_his_team_s():
    games = [dict(game("202611010HHH", "AAA", "HHH", {"a": line("AAA", 2, 1), "b": line("AAA", 2, 1)}),
                  shots=["a|2|1|0|layup|b"]),
             dict(game("202611020HHH", "AAA", "HHH", {"b": line("AAA", 2, 1)}), shots=[])]
    _, rows = stats.season(games, shares=SHARES)
    a = {r["id"]: r for r in rows}["a"]
    assert (a["gp"], a["team_gp"]) == (1, 2) and a["paa_ast_pg"] == a["paa_ast"]


def test_a_night_s_lines_add_up_to_the_season_with_assists():
    # Issue #28: game lines carry PAA with assists, from the same credit as the season row.
    g1 = dict(game("202611010HHH", "AAA", "HHH", {
        "a": line("AAA", 4, 3), "b": line("AAA", 5, 3), "c": line("HHH", 2, 3)}),
        shots=["a|2|1|2|layup|b", "b|3|1|24|jump shot|a", "a|2|1|6|floater|b", "c|2|1|14|jump shot|"])
    g2 = dict(game("202611020HHH", "AAA", "HHH", {"a": line("AAA", 2, 2), "b": line("AAA", 2, 1)}),
              shots=["b|2|1|1|dunk|a", "a|2|1|3|layup|", "a|2|0|1|layup|"])
    g3 = game("202611030HHH", "AAA", "HHH", {"a": line("AAA", 4, 3), "c": line("HHH", 2, 2)})  # no shot list: no credit
    games = [g1, g2, g3]
    _, season = stats.season(games, shares=SHARES)
    nights = stats.nights(games, shares=SHARES)
    lines = [r for night in nights.values() for r in night["rows"]]
    for row in season:
        mine = [r for r in lines if r["id"] == row["id"]]
        assert sum(r["ast_pts"] for r in mine) == pytest.approx(row["ast_pts"])
        assert sum(r["paa_ast"] - r["paa"] for r in mine) == pytest.approx(row["paa_ast"] - row["paa"])
    for night in nights.values():  # each game conserves points: the split only moves them
        assert sum(r["paa_ast"] for r in night["rows"]) == pytest.approx(sum(r["paa"] for r in night["rows"]))


def test_a_passer_s_game_is_listed_with_assists_when_his_passes_reach_the_minimum():
    # 6 points and 10 assisted threes (0.1 × 3 = 0.3 each): 9 with credit, not listed;
    # 14 assisted threes: 10.2, listed with assists only.
    def night(assists):
        shots = ["s|3|1|25|jump shot|p"] * assists
        g = dict(game("202611010HHH", "AAA", "HHH", {
            "p": line("AAA", 6, 4), "s": line("AAA", 3 * assists, assists)}), shots=shots)
        return {r["id"]: r for r in stats.nights([g], shares=SHARES)["2026-11-01"]["rows"]}["p"]
    assert (night(10)["qualified"], night(10)["qualified_ast"]) == (False, False)
    assert (night(14)["qualified"], night(14)["qualified_ast"]) == (False, True)
    assert night(14)["ast_pts"] == pytest.approx(4.2)


def test_no_shares_no_assist_fields_on_a_night():
    rows = stats.nights([game("202611010HHH", "AAA", "HHH", {"a": line("AAA", 12, 6)})])["2026-11-01"]["rows"]
    assert not {"paa_ast", "ast_pts", "qualified_ast"} & rows[0].keys()


def test_a_pass_in_a_game_he_took_no_shot_in_has_no_line():
    # The one gap between the lines and the season row: no attempts, no line, so the pass's credit
    # is only in his season row, and that game's lines don't conserve points.
    g = dict(game("202611010HHH", "AAA", "HHH", {"s": line("AAA", 2, 1), "p": line("AAA", 0, 0)}),
             shots=["s|2|1|0|layup|p"])
    other = game("202611020HHH", "AAA", "HHH", {"p": line("AAA", 2, 2)})
    _, season = stats.season([g, other], shares=SHARES)
    nights = stats.nights([g, other], shares=SHARES)
    assert "p" not in {r["id"] for r in nights["2026-11-01"]["rows"]}
    assert {r["id"]: r for r in season}["p"]["ast_pts"] == pytest.approx(0.5)
    assert nights["2026-11-02"]["rows"][0]["ast_pts"] == 0


def test_exactly_the_minimum_with_credit_is_listed():
    # 8 points and 4 assisted rim twos (0.25 × 2 = 0.5 each): exactly 10.
    g = dict(game("202611010HHH", "AAA", "HHH", {"p": line("AAA", 8, 5), "s": line("AAA", 8, 4)}),
             shots=["s|2|1|0|layup|p"] * 4)
    p = {r["id"]: r for r in stats.nights([g], shares=SHARES)["2026-11-01"]["rows"]}["p"]
    assert (p["qualified"], p["qualified_ast"]) == (False, True)


def test_assists_count_every_assisted_make_even_without_a_distance():
    # p assists a layup, a three and a dunk with no distance (not split, still an assist); a miss
    # naming him doesn't count, and an unassisted make has no passer.
    shots = ["s|2|1|0|layup|p", "s|2|0|0|layup|p", "s|3|1|25|jump shot|p", "s|2|1||dunk|p", "p|2|1|15|jump shot|"]
    g = dict(game("202611010HHH", "AAA", "HHH", {
        "s": line("AAA", 7, 4), "p": line("AAA", 2, 1), "rest": line("HHH", 3, 4)}), shots=shots)
    assert stats.assists([g]) == {"p": 3}
    _, rows = stats.season([g, game("202611020HHH", "AAA", "HHH", {"p": line("AAA", 2, 2)})], shares=SHARES)
    p = {r["id"]: r for r in rows}["p"]
    assert (p["ast"], p["ast_pg"]) == (3, 1.5)
    rows = {r["id"]: r for r in stats.nights([g], shares=SHARES)["2026-11-01"]["rows"]}
    assert (rows["p"]["ast"], rows["s"]["ast"], rows["rest"]["ast"]) == (3, 0, 0)


def test_no_shares_no_assist_counts():
    g = dict(game("202611010HHH", "AAA", "HHH", {"s": line("AAA", 2, 1), "p": line("AAA", 0, 1)}), shots=["s|2|1|0|layup|p"])
    _, rows = stats.season([g])
    assert all("ast" not in r for r in rows)
    assert all("ast" not in r for r in stats.nights([g])["2026-11-01"]["rows"])


def test_points_per_attempt_is_the_old_base_for_past_research():
    games = [game("202611010HHH", "AAA", "HHH", {"a": line("AAA", 12, 8, tov=4, stl_tov=4)})]
    assert stats.points_per_attempt(games) == 1.5 and stats.league_average(games) < 1.5


def rebounding_game(gid, misses, players, periods=4):
    g = game(gid, "AAA", "HHH", players)
    g.update(misses=misses, periods=periods)
    return g


def test_offensive_rebounds_above_average_add_up_to_zero_and_use_each_team_s_rate():
    # Each team: 101 minutes (an overtime game, then a regular one); AAA missed 96 times, HHH 60.
    games = [rebounding_game("202611010HHH", {"AAA": 50, "HHH": 30}, {
                 "big": line("AAA", 4, 4, orb=6), "guard": line("AAA", 10, 10, orb=1), "hbig": line("HHH", 6, 6, orb=4)},
                 periods=5),
             rebounding_game("202611030HHH", {"AAA": 46, "HHH": 30}, {
                 "big": line("AAA", 4, 4, orb=5), "traded": line("HHH", 2, 2, orb=2), "hbig": line("HHH", 6, 6, orb=3)})]
    totals = {"big": {"mp_team": {"AAA": 60}}, "guard": {"mp_team": {"AAA": 35}}, "hbig": {"mp_team": {"HHH": 70}},
              "traded": {"mp_team": {"AAA": 10, "HHH": 20}}}
    rate = stats.misses_per_minute(games)
    assert rate == pytest.approx({"AAA": 96 / 101, "HHH": 60 / 101})
    e, chances = stats.offensive_rebounds(games, totals)
    assert chances["traded"] == pytest.approx(10 * rate["AAA"] + 20 * rate["HHH"])
    assert e == pytest.approx(21 / sum(chances.values()))
    _, rows = stats.season(games, totals=totals)
    by_id = {r["id"]: r for r in rows}
    assert by_id["big"]["orb_above_pg"] == pytest.approx((11 - e * chances["big"]) / 2)
    assert by_id["big"]["orb_pg"] == 5.5
    assert sum(r["orb_above_pg"] * r["gp"] for r in rows) == pytest.approx(0)


def test_a_player_without_minutes_gets_no_offensive_rebounds_above_average():
    games = [rebounding_game("202611010HHH", {"AAA": 50, "HHH": 30}, {
        "big": line("AAA", 4, 4, orb=6), "new": line("AAA", 4, 4, orb=1)})]
    _, rows = stats.season(games, totals={"big": {"mp_team": {"AAA": 30}}})
    by_id = {r["id"]: r for r in rows}
    assert by_id["new"]["orb_above_pg"] is None and by_id["big"]["orb_above_pg"] == pytest.approx(0)


def test_no_offensive_rebounds_without_totals_or_with_games_saved_before_misses():
    with_misses = rebounding_game("202611010HHH", {"AAA": 50, "HHH": 30}, {"big": line("AAA", 4, 4, orb=6)})
    before = game("202611030HHH", "AAA", "HHH", {"big": line("AAA", 4, 4)})
    totals = {"big": {"mp_team": {"AAA": 30}}}
    assert stats.offensive_rebounds([with_misses], None) is None
    assert stats.offensive_rebounds([with_misses, before], totals) is None
    assert stats.offensive_rebounds([with_misses], {"big": {"name": "Big"}}) is None  # totals fetched before minutes
    _, rows = stats.season([with_misses, before], totals=totals)
    assert "orb_above_pg" not in rows[0]


def test_check_compares_offensive_rebounds_too():
    games = [game("202611010HHH", "AAA", "HHH", {"big": line("AAA", 4, 4, orb=3)})]
    official = {"big": {"name": "Big", "g": 1, "fga": 4, "fta": 0, "tov": 0, "pts": 4, "orb": 2}}
    assert stats.check(games, official) == [{"id": "big", "name": "Big", "diff": {"orb": 1}}]


def test_the_third_column_adds_a_play_for_each_offensive_rebound_above_average():
    games = [rebounding_game("202611010HHH", {"AAA": 50, "HHH": 30}, {
        "big": line("AAA", 4, 4, orb=6), "guard": line("AAA", 10, 10, orb=0), "new": line("AAA", 4, 4, orb=1)})]
    totals = {"big": {"mp_team": {"AAA": 30}}, "guard": {"mp_team": {"AAA": 30}}}
    league, rows = stats.season(games, shares=SHARES, totals=totals)
    e, chances = stats.offensive_rebounds(games, totals)
    by_id = {r["id"]: r for r in rows}
    for pid in ("big", "guard"):
        above = by_id[pid]["orb"] - e * chances[pid]
        assert by_id[pid]["paa_ast_orb"] == pytest.approx(by_id[pid]["paa_ast"] + league * above)
        assert by_id[pid]["paa_ast_orb_pg"] == pytest.approx(by_id[pid]["paa_ast_orb"] / by_id[pid]["gp"])
    # Same PAA (every play at the league average), but the big beats an average player on the boards and the guard doesn't.
    assert by_id["big"]["paa_ast_orb"] > by_id["big"]["paa_ast"] == by_id["guard"]["paa_ast"] > by_id["guard"]["paa_ast_orb"]
    assert by_id["new"]["paa_ast_orb_pg"] is None  # no minutes on the totals page


def test_no_third_column_without_assist_shares():
    games = [rebounding_game("202611010HHH", {"AAA": 50, "HHH": 30}, {"big": line("AAA", 4, 4, orb=6)})]
    _, rows = stats.season(games, totals={"big": {"mp_team": {"AAA": 30}}})
    assert "orb_above_pg" in rows[0] and "paa_ast_orb_pg" not in rows[0]


def stealing_game(gid, players, periods=4):
    g = game(gid, "AAA", "HHH", players)
    g.update(misses={"AAA": 0, "HHH": 0}, periods=periods)
    return g


def test_steals_above_average_add_up_to_zero_and_use_the_opponents_plays():
    # AAA's opponents had 6 + 6 = 12 shots and turnovers in 101 minutes (an overtime game, then a regular one),
    # HHH's 14 + 4 = 18. Trips to the line can't be stolen: h's 2 trips and the turnover's play count 0 and 1.
    games = [stealing_game("202611010HHH", {"thief": line("AAA", 4, 4), "guard": line("AAA", 10, 10),
                                            "h": line("HHH", 6, 8, trips=2)}, periods=5),
             stealing_game("202611030HHH", {"thief": line("AAA", 3, 3, tov=1), "h": line("HHH", 6, 6)})]
    totals = {"thief": {"mp_team": {"AAA": 60}, "stl": 5, "g": 2}, "guard": {"mp_team": {"AAA": 30}, "stl": 0, "g": 1},
              "h": {"mp_team": {"HHH": 90}, "stl": 1, "g": 2}, "traded": {"mp_team": {"AAA": 10, "HHH": 20}, "stl": 1, "g": 2}}
    games[0]["players"]["h"]["fga"] = 6
    rate = stats.opponent_plays_per_minute(games)
    assert rate == pytest.approx({"AAA": 12 / 101, "HHH": 18 / 101})
    e, chances = stats.steals(games, totals)
    assert chances["traded"] == pytest.approx(10 * rate["AAA"] + 20 * rate["HHH"])
    assert e == pytest.approx(7 / sum(chances.values()))
    _, rows = stats.season(games, totals=totals)
    by_id = {r["id"]: r for r in rows}
    assert (by_id["thief"]["stl"], by_id["thief"]["stl_pg"]) == (5, 2.5)
    assert by_id["thief"]["stl_above_pg"] == pytest.approx((5 - e * chances["thief"]) / 2)
    assert by_id["guard"]["stl_above_pg"] < 0
    # "traded" has no row (no plays), so the rows alone don't add up to 0, but with his part they do.
    assert sum(r["stl_above_pg"] * r["gp"] for r in rows) + 1 - e * chances["traded"] == pytest.approx(0)


def test_steals_per_game_use_the_totals_page_s_games():
    # The page already has a game our saved games don't: 6 steals in 3 games, not in 2.
    games = [stealing_game("202611010HHH", {"thief": line("AAA", 4, 4), "h": line("HHH", 6, 6)}),
             stealing_game("202611030HHH", {"thief": line("AAA", 4, 4), "h": line("HHH", 6, 6)})]
    totals = {"thief": {"mp_team": {"AAA": 90}, "stl": 6, "g": 3}, "h": {"mp_team": {"HHH": 60}, "stl": 0, "g": 2}}
    e, chances = stats.steals(games, totals)
    _, rows = stats.season(games, totals=totals)
    thief = next(r for r in rows if r["id"] == "thief")
    assert thief["gp"] == 2 and thief["stl_pg"] == 2
    assert thief["stl_above_pg"] == pytest.approx((6 - e * chances["thief"]) / 3)


def test_no_steals_when_nobody_on_the_totals_page_has_any():
    games = [stealing_game("202611010HHH", {"thief": line("AAA", 4, 4), "h": line("HHH", 6, 6)})]
    assert stats.steals(games, {"thief": {"mp_team": {"AAA": 30}, "stl": 0, "g": 1}}) is None


def test_no_steals_without_them_on_the_totals_page_or_without_minutes():
    games = [stealing_game("202611010HHH", {"thief": line("AAA", 4, 4), "new": line("AAA", 4, 4), "h": line("HHH", 6, 6)})]
    assert stats.steals(games, {"thief": {"mp_team": {"AAA": 30}}}) is None  # fetched before steals were read
    assert stats.steals(games, None) is None
    assert stats.steals([game("202611010HHH", "AAA", "HHH", {"thief": line("AAA", 4, 4)})],
                        {"thief": {"mp_team": {"AAA": 30}, "stl": 2}}) is None  # saved before periods were read
    _, rows = stats.season(games, totals={"thief": {"mp_team": {"AAA": 30}, "stl": 2, "g": 1}})
    by_id = {r["id"]: r for r in rows}
    assert by_id["new"]["stl_above_pg"] is None and by_id["thief"]["stl_above_pg"] == pytest.approx(0)
    assert "stl_above_pg" not in stats.season(games)[1][0]


def test_the_fourth_column_adds_a_play_for_each_steal_above_average():
    games = [stealing_game("202611010HHH", {
        "thief": line("AAA", 4, 4, orb=1), "guard": line("AAA", 10, 10, orb=1), "new": line("AAA", 4, 4), "h": line("HHH", 6, 6)})]
    games[0]["misses"] = {"AAA": 20, "HHH": 20}
    totals = {"thief": {"mp_team": {"AAA": 30}, "stl": 3, "g": 1}, "guard": {"mp_team": {"AAA": 30}, "stl": 0, "g": 1},
              "h": {"mp_team": {"HHH": 30}, "stl": 0, "g": 1}}
    league, rows = stats.season(games, shares=SHARES, totals=totals)
    e, chances = stats.steals(games, totals)
    by_id = {r["id"]: r for r in rows}
    for pid in ("thief", "guard"):
        above = by_id[pid]["stl"] - e * chances[pid]
        assert by_id[pid]["paa_ast_orb_stl_pg"] == pytest.approx(by_id[pid]["paa_ast_orb_pg"] + league * above)
    # Same third number (same plays, same boards), but the thief beats an average player on steals and the guard doesn't.
    assert by_id["thief"]["paa_ast_orb_pg"] == by_id["guard"]["paa_ast_orb_pg"]
    assert by_id["thief"]["paa_ast_orb_stl_pg"] > by_id["thief"]["paa_ast_orb_pg"] > by_id["guard"]["paa_ast_orb_stl_pg"]
    assert by_id["new"]["paa_ast_orb_stl_pg"] is None  # no minutes on the totals page


def test_no_fourth_column_without_assist_shares():
    games = [stealing_game("202611010HHH", {"thief": line("AAA", 4, 4), "h": line("HHH", 6, 6)})]
    _, rows = stats.season(games, totals={"thief": {"mp_team": {"AAA": 30}, "stl": 2, "g": 1}, "h": {"mp_team": {"HHH": 30}, "stl": 0, "g": 1}})
    assert "stl_above_pg" in rows[0] and "paa_ast_orb_stl_pg" not in rows[0]


def test_check_compares_steals_once_every_game_has_them():
    official = {"t": {"name": "T", "g": 2, "fga": 8, "fta": 0, "tov": 0, "pts": 8, "orb": 0, "stl": 1}}
    both = [game("202611010HHH", "AAA", "HHH", {"t": line("AAA", 4, 4, stl=2)}),
            game("202611030HHH", "AAA", "HHH", {"t": line("AAA", 4, 4, stl=1)})]
    assert stats.check(both, official) == [{"id": "t", "name": "T", "diff": {"stl": 2}}]
    old = {k: v for k, v in line("AAA", 4, 4).items() if k != "stl"}
    assert stats.check([both[0], game("202611030HHH", "AAA", "HHH", {"t": old})], official) == []
