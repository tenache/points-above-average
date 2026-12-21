import pytest

from paa import parse
from tests.pages import pbp_page, player, totals_page

A, B, H = "aaaa01", "bbbb01", "hhhh01"


def counts(plays, game_id="202611220HHH"):
    return parse.game(pbp_page(plays), game_id)["players"]


def test_field_goals():
    p = counts([
        (1, "11:00.0", "away", f"{player(A)} makes 2-pt jump shot from 8 ft"),
        (1, "10:00.0", "away", f"{player(A)} misses 3-pt jump shot from 25 ft (block by {player(H)})"),
        (1, "9:00.0", "away", f"{player(A)} makes 3-pt jump shot from 25 ft (assist by {player(B)})"),
    ])[A]
    assert (p["pts"], p["att"], p["fga"], p["fgm2"], p["fgm3"]) == (5, 3, 3, 1, 1)


def test_two_shot_trip_is_one_attempt():
    p = counts([
        (1, "5:00.0", "home", f"{player(H)} makes free throw 1 of 2"),
        (1, "5:00.0", "home", f"{player(H)} makes free throw 2 of 2"),
    ])[H]
    assert (p["pts"], p["att"], p["trips"], p["fta"]) == (2, 1, 1, 2)


def test_three_shot_trip_is_one_attempt():
    p = counts([(1, "5:00.0", "home", f"{player(H)} misses free throw {n} of 3") for n in (1, 2, 3)])[H]
    assert (p["pts"], p["att"], p["trips"], p["fta"]) == (0, 1, 1, 3)


def test_and_one_adds_a_point_not_an_attempt():
    p = counts([
        (2, "3:10.0", "away", f"{player(A)} makes 2-pt layup at rim"),
        (2, "3:10.0", "home", f"Shooting foul by {player(H)} (drawn by {player(A)})"),
        (2, "3:10.0", "away", f"{player(A)} makes free throw 1 of 1"),
    ])[A]
    assert (p["pts"], p["att"], p["trips"], p["fta"]) == (3, 1, 0, 1)


def test_and_one_logged_a_second_later_is_still_an_and_one():
    p = counts([
        (1, "4:13.0", "away", f"{player(A)} makes 2-pt layup at rim"),
        (1, "4:12.0", "home", f"Shooting foul by {player(H)} (drawn by {player(A)})"),
        (1, "4:12.0", "away", f"{player(A)} makes free throw 1 of 1"),
    ])[A]
    assert (p["pts"], p["att"], p["trips"]) == (3, 1, 0)


def test_lone_free_throw_without_a_foul_on_his_make_is_left_out():
    # A make, then 26 seconds later a lone free throw with no foul drawn on the shot: not an and-one,
    # so the team picked the shooter (technical, delay of game, take foul...).
    p = counts([
        (2, "3:10.0", "away", f"{player(A)} makes 2-pt layup at rim"),
        (2, "2:44.0", "away", f"Delay tech foul by Team"),
        (2, "2:44.0", "away", f"{player(A)} makes free throw 1 of 1"),
    ])[A]
    assert (p["pts"], p["att"], p["fta"], p["other_fta"], p["other_ftm"]) == (2, 1, 0, 1, 1)


@pytest.mark.parametrize("foul", [
    "Def 3 sec tech foul by Team",
    f"Technical foul by {player(H)}",
    f"Personal take foul by {player(H)} (drawn by {player(A)})",
    f"Away from play foul by {player(H)} (drawn by {player(B)})",
])
def test_lone_free_throw_after_a_technical_or_take_foul_is_left_out(foul):
    p = counts([
        (3, "6:00.0", "home", f"{player(H)} misses 2-pt layup at rim"),
        (3, "0:11.0", "away", foul),
        (3, "0:11.0", "away", f"{player(A)} makes free throw 1 of 1"),
    ])[A]
    assert (p["pts"], p["att"], p["fta"], p["other_fta"], p["other_ftm"]) == (0, 0, 0, 1, 1)


def test_a_foul_drawn_by_someone_else_is_not_an_and_one():
    p = counts([
        (3, "1:00.0", "away", f"{player(A)} makes 3-pt jump shot from 25 ft"),
        (3, "0:58.0", "away", f"Personal foul by {player(H)} (drawn by {player(B)})"),
        (3, "0:58.0", "away", f"{player(A)} makes free throw 1 of 1"),
    ])[A]
    assert (p["pts"], p["att"], p["other_ftm"]) == (3, 1, 1)


def test_two_shot_trip_after_a_technical_still_counts():
    p = counts([
        (3, "0:11.0", "away", f"Technical foul by {player(H)}"),
        (3, "0:11.0", "away", f"{player(A)} makes technical free throw"),
        (3, "0:11.0", "away", f"{player(A)} makes free throw 1 of 2"),
        (3, "0:11.0", "away", f"{player(A)} makes free throw 2 of 2"),
    ])[A]
    assert (p["pts"], p["att"], p["other_ftm"]) == (2, 1, 1)


def test_and_one_check_looks_at_the_period_too():
    p = counts([
        (1, "0:01.0", "away", f"{player(A)} makes 2-pt layup at rim"),
        (2, "12:00.0", "home", f"Shooting foul by {player(H)} (drawn by {player(A)})"),
        (2, "12:00.0", "away", f"{player(A)} makes free throw 1 of 1"),
    ])[A]
    assert (p["att"], p["other_fta"]) == (1, 1)


def test_a_foul_drawn_after_a_turnover_is_not_an_and_one():
    p = counts([
        (1, "4:17.0", "away", f"{player(A)} makes 2-pt layup at rim"),
        (1, "4:00.0", "home", f"Turnover by {player(H)} (bad pass)"),
        (1, "3:43.0", "away", f"Personal foul by {player(H)} (drawn by {player(A)})"),
        (1, "3:43.0", "away", f"{player(A)} makes free throw 1 of 1"),
    ])[A]
    assert (p["att"], p["other_ftm"]) == (1, 1)


def test_a_teammate_s_turnover_doesnt_cancel_an_and_one_already_drawn():
    p = counts([
        (3, "0:21.0", "away", f"{player(A)} makes 2-pt layup at rim"),
        (3, "0:21.0", "home", f"Shooting foul by {player(H)} (drawn by {player(A)})"),
        (3, "0:21.0", "away", f"Turnover by {player(B)} (offensive foul)"),
        (3, "0:21.0", "away", f"{player(A)} makes free throw 1 of 1"),
    ])[A]
    assert (p["pts"], p["att"], p["other_ftm"]) == (3, 1, 0)


def test_a_fouled_miss_doesnt_leave_an_and_one_behind():
    p = counts([
        (1, "5:00.0", "away", f"{player(A)} makes 2-pt layup at rim"),
        (1, "5:00.0", "home", f"Shooting foul by {player(H)} (drawn by {player(A)})"),
        (1, "5:00.0", "away", f"{player(A)} makes free throw 1 of 2"),
        (1, "5:00.0", "away", f"{player(A)} makes free throw 2 of 2"),
        (1, "4:30.0", "away", f"{player(A)} makes free throw 1 of 1"),
    ])[A]
    assert (p["att"], p["other_ftm"]) == (2, 1)


def test_lone_free_throw_after_a_loose_ball_foul_is_his_own():
    p = counts([
        (1, "6:00.0", "away", f"{player(B)} makes 2-pt layup at rim"),
        (1, "6:00.0", "home", f"Loose ball foul by {player(H)} (drawn by {player(A)})"),
        (1, "6:00.0", "away", f"{player(A)} makes free throw 1 of 1"),
    ])[A]
    assert (p["pts"], p["att"], p["trips"], p["other_fta"]) == (1, 1, 1, 0)


def test_an_ejection_is_not_a_game_played():
    p = counts([
        (1, "4:00.0", "away", f"{player(A)} misses 2-pt layup at rim"),
        (2, "6:00.0", "home", f"{player(H)} ejected from game"),
    ])
    assert H not in p


def test_plays_must_add_up_to_the_final_score():
    page = pbp_page([(1, "11:00.0", "away", f"{player(A)} makes 2-pt jump shot from 8 ft")])
    good = page.replace('</div>', '<div class="score">2</div><div class="score">0</div></div>', 1)
    assert parse.game(good, "202611220HHH")["players"][A]["pts"] == 2
    with pytest.raises(ValueError, match="final score"):
        parse.game(page.replace('</div>', '<div class="score">4</div><div class="score">0</div></div>', 1), "202611220HHH")


def test_technical_and_flagrant_free_throws_are_left_out():
    p = counts([
        (1, "8:00.0", "home", f"{player(H)} makes technical free throw"),
        (1, "7:00.0", "home", f"{player(H)} makes flagrant free throw 1 of 2"),
        (1, "7:00.0", "home", f"{player(H)} misses flagrant free throw 2 of 2"),
    ])[H]
    assert (p["pts"], p["att"], p["fta"]) == (0, 0, 0)
    assert (p["other_fta"], p["other_ftm"]) == (3, 2)


def test_teams_come_from_the_column():
    p = counts([
        (1, "11:00.0", "away", f"{player(A)} makes 2-pt jump shot from 8 ft"),
        (1, "10:00.0", "home", f"{player(H)} misses 2-pt jump shot from 8 ft"),
    ])
    assert p[A]["team"] == "AAA" and p[H]["team"] == "HHH"


def test_players_who_never_shoot_still_played():
    p = counts([
        (1, "6:00.0", "away", f"{player(B)} enters the game for {player(A)}"),
        (1, "5:00.0", "home", f"Defensive rebound by {player(H)}"),
        (1, "4:00.0", "home", f"{player(H)} misses 2-pt layup (block by {player('zzzz01')})"),
    ])
    assert set(p) == {A, B, H}
    assert p[A]["team"] == p[B]["team"] == "AAA" and p[A]["att"] == 0


def test_fouls_dont_decide_teams():
    # Shooting and personal fouls sit in the fouled team's column; offensive, loose-ball and
    # technical fouls in the fouler's. Either way the team comes from his other plays.
    p = counts([
        (1, "4:00.0", "home", f"Shooting foul by {player(A)} (drawn by {player(H)})"),
        (1, "4:00.0", "home", f"{player(H)} makes free throw 1 of 2"),
        (1, "3:50.0", "away", f"Offensive foul by {player(A)} (drawn by {player(H)})"),
        (1, "3:30.0", "away", f"{player(A)} misses 2-pt layup at rim"),
    ])
    assert p[H]["team"] == "HHH" and p[A]["team"] == "AAA"


def test_a_technical_from_the_bench_is_not_a_game_played():
    p = counts([
        (1, "4:00.0", "away", f"{player(A)} misses 2-pt layup at rim"),
        (2, "6:00.0", "home", f"Technical foul by {player(H)}"),
    ])
    assert H not in p


def test_home_team_must_match_the_game_id():
    with pytest.raises(ValueError):
        parse.game(pbp_page([], home="XXX"), "202611220HHH")


def test_schedule_lists_only_played_games():
    html = ('<table id="schedule"><tr><td><a href="/boxscores/202611220ATL.html">Box Score</a></td></tr>'
            '<tr><td><a href="/teams/ATL/2027.html">ATL</a></td></tr>'
            '<tr><td><a href="/boxscores/202611220ATL.html">again</a></td></tr></table>')
    assert parse.game_ids(html) == ["202611220ATL"]


def test_traded_players_keep_the_combined_row_and_the_latest_team():
    html = totals_page([(A, "Ann A", "2TM", 10, 100, 20, 120, 7), (A, "Ann A", "BOS", 6, 60, 10, 70),
                        (A, "Ann A", "NYK", 4, 40, 10, 50), (B, "Bo B", "MIA", 3, 9, 0, 8)])
    totals = parse.season_totals(html)
    assert totals[A] == {"name": "Ann A", "team": "NYK", "g": 10, "fga": 100, "fta": 20, "tov": 7, "pts": 120,
                         "orb": 0, "stl": 0, "mp": 0, "mp_team": {"BOS": 0, "NYK": 0}}
    assert totals[B]["team"] == "MIA"


def test_minutes_are_split_by_team_for_traded_players():
    html = totals_page([(A, "Ann A", "2TM", 10, 100, 20, 120, 7, 300, 9), (A, "Ann A", "BOS", 6, 60, 10, 70, 4, 180, 5),
                        (A, "Ann A", "NYK", 4, 40, 10, 50, 3, 120, 4), (B, "Bo B", "MIA", 3, 9, 0, 8, 0, 40, 1)])
    totals = parse.season_totals(html)
    assert (totals[A]["mp"], totals[A]["orb"], totals[A]["mp_team"]) == (300, 9, {"BOS": 180, "NYK": 120})
    assert totals[B]["mp_team"] == {"MIA": 40}


def test_steals_are_read_from_the_combined_row():
    html = totals_page([(A, "Ann A", "2TM", 10, 100, 20, 120, 7, 300, 9, 14), (A, "Ann A", "BOS", 6, 60, 10, 70, 4, 180, 5, 8),
                        (A, "Ann A", "NYK", 4, 40, 10, 50, 3, 120, 4, 6)])
    assert parse.season_totals(html)[A]["stl"] == 14


def shots(plays, game_id="202611220HHH"):
    return parse.game(pbp_page(plays), game_id)["shots"]


def test_each_field_goal_attempt_is_kept_with_distance_kind_and_passer():
    assert shots([
        (1, "11:00.0", "away", f"{player(A)} makes 3-pt jump shot from 25 ft (assist by {player(B)})"),
        (1, "10:00.0", "away", f"{player(A)} makes 2-pt jump shot from 17 ft"),
        (1, "9:00.0", "away", f"{player(A)} misses 2-pt layup from 3 ft"),
    ]) == [f"{A}|3|1|25|jump shot|{B}", f"{A}|2|1|17|jump shot|", f"{A}|2|0|3|layup|"]


def test_a_missed_two_and_a_missed_three_from_the_same_distance_stay_apart():
    assert shots([
        (1, "11:00.0", "away", f"{player(A)} misses 2-pt jump shot from 23 ft"),
        (1, "10:00.0", "away", f"{player(A)} misses 3-pt jump shot from 23 ft"),
    ]) == [f"{A}|2|0|23|jump shot|", f"{A}|3|0|23|jump shot|"]


def test_at_rim_is_distance_zero():
    assert shots([(1, "11:00.0", "home", f"{player(H)} makes 2-pt dunk at rim")]) == [f"{H}|2|1|0|dunk|"]


def test_a_blocker_is_not_a_passer():
    assert shots([
        (1, "11:00.0", "away", f"{player(A)} misses 2-pt layup at rim (block by {player(H)})"),
        (1, "10:00.0", "away", f"{player(A)} misses 3-pt jump shot from 24 ft (block by {player(H)})"),
    ]) == [f"{A}|2|0|0|layup|", f"{A}|3|0|24|jump shot|"]


def test_an_assisted_and_one_keeps_the_field_goal_s_points_and_the_passer():
    plays = [
        (2, "3:10.0", "away", f"{player(A)} makes 2-pt layup from 2 ft (assist by {player(B)})"),
        (2, "3:10.0", "home", f"Shooting foul by {player(H)} (drawn by {player(A)})"),
        (2, "3:10.0", "away", f"{player(A)} makes free throw 1 of 1"),
    ]
    assert shots(plays) == [f"{A}|2|1|2|layup|{B}"]
    assert counts(plays)[A]["pts"] == 3


def test_free_throws_are_not_shots():
    assert shots([(1, "5:00.0", "home", f"{player(H)} makes free throw 1 of 2")]) == []


def test_regular_season_stops_at_the_play_in_and_leaves_out_the_cup_final():
    games = [("20251021a", ""), ("20251210qf", "NBA Cup"), ("20251216final", "NBA Cup"), ("20260101b", ""),
             ("20260412c", ""), ("20260414p1", "Play-In Game"), ("20260415d", ""), ("20260416p2", "Play-In Game"),
             ("20260418e", "")]
    assert parse.regular_season(games) == ["20251021a", "20251210qf", "20260101b", "20260412c"]
    assert parse.regular_season(games[::-1]) == parse.regular_season(games)  # by date, not page order
    assert parse.regular_season([("20251021a", ""), ("20251022b", "")]) == ["20251021a", "20251022b"]
    assert parse.regular_season([("20231209f", "In-Season Tournament"), ("20231210a", "")]) == ["20231210a"]


def test_schedule_notes_reads_the_notes_column():
    page = ('<table id="schedule"><tbody>'
            '<tr><td><a href="/boxscores/202604140ORL.html">Box Score</a></td><td data-stat="game_remarks">Play-In Game</td></tr>'
            '<tr><td><a href="/boxscores/202604120ATL.html">Box Score</a></td><td data-stat="game_remarks"></td></tr>'
            '<tr><td>not played yet</td><td data-stat="game_remarks"></td></tr>'
            '</tbody></table>')
    assert parse.schedule_notes(page) == [("202604140ORL", "Play-In Game"), ("202604120ATL", "")]


def test_turnovers_are_his_and_steals_are_marked():
    p = counts([
        (1, "11:00.0", "away", f"Turnover by {player(A)} (bad pass; steal by {player(H)})"),
        (1, "10:00.0", "away", f"Turnover by {player(A)} (offensive foul)"),
        (1, "9:00.0", "away", f"Turnover by {player(B)} (lost ball; steal by {player(H)})"),
        (1, "8:00.0", "away", "Turnover by Team (shot clock)"),
        (1, "7:00.0", "home", f"{player(H)} makes 2-pt layup at rim"),
    ])
    assert (p[A]["tov"], p[A]["stl_tov"], p[A]["att"], p[A]["team"]) == (2, 1, 0, "AAA")
    assert (p[B]["tov"], p[B]["stl_tov"]) == (1, 1)
    assert (p[H]["tov"], p[H]["stl_tov"]) == (0, 0)  # the stealer isn't charged
    assert sum(x["tov"] for x in p.values()) == 3  # the team turnover belongs to no player


def test_the_stealer_gets_the_steal_for_the_other_team():
    p = counts([
        (1, "11:00.0", "away", f"Turnover by {player(A)} (bad pass; steal by {player(H)})"),
        (1, "10:00.0", "home", f"Turnover by {player(H)} (lost ball; steal by {player(B)})"),
        (1, "9:00.0", "away", f"Turnover by {player(B)} (lost ball; steal by {player(H)})"),
        (1, "8:00.0", "away", f"Turnover by {player(A)} (offensive foul)"),
    ])
    assert (p[H]["stl"], p[H]["team"], p[H]["stl_tov"], p[H]["tov"]) == (2, "HHH", 1, 1)
    assert (p[B]["stl"], p[B]["team"]) == (1, "AAA")
    assert p[A]["stl"] == 0
    assert sum(x["stl"] for x in p.values()) == sum(x["stl_tov"] for x in p.values()) == 3


def test_a_team_turnover_s_stealer_gets_only_the_steal():
    p = counts([
        (1, "11:00.0", "away", f"Turnover by Team (bad pass; steal by {player(H)})"),
        (1, "10:00.0", "away", f"{player(A)} makes 2-pt layup at rim"),
    ])
    assert (p[H]["team"], p[H]["stl"], p[H]["tov"], p[H]["stl_tov"]) == ("HHH", 1, 0, 0)


def test_a_totals_page_without_steals_has_none():
    html = totals_page([(A, "Ann A", "BOS", 6, 60, 10, 70)]).replace('<td data-stat="stl">0</td>', "")
    assert "stl" not in parse.season_totals(html)[A]


def test_a_player_who_only_steals_played_for_the_defense():
    p = counts([
        (1, "11:00.0", "away", f"Turnover by {player(A)} (bad pass; steal by {player(H)})"),
        (1, "10:00.0", "away", f"{player(A)} makes 2-pt layup at rim"),
    ])
    assert (p[H]["team"], p[H]["stl"], p[H]["att"]) == ("HHH", 1, 0)


def test_offensive_rebounds_are_counted_and_every_live_miss_is_a_chance():
    g = parse.game(pbp_page([
        (1, "11:00.0", "away", f"{player(A)} misses 2-pt jump shot from 8 ft"),
        (1, "10:58.0", "away", f"Offensive rebound by {player(B)}"),
        (1, "10:50.0", "away", f"{player(B)} misses 2-pt layup at rim"),
        (1, "10:49.0", "home", f"Defensive rebound by {player(H)}"),
        (1, "10:30.0", "home", f"{player(H)} misses free throw 1 of 2"),
        (1, "10:30.0", "home", "Offensive rebound by Team"),  # the formality: the ball stays with the shooter
        (1, "10:30.0", "home", f"{player(H)} misses free throw 2 of 2"),
        (1, "10:28.0", "away", "Defensive rebound by Team"),
        (2, "10:00.0", "away", f"{player(A)} misses 3-pt jump shot from 25 ft"),
        (2, "9:58.0", "away", "Offensive rebound by Team"),  # out off a defender: a chance, nobody's board
    ]), "202611220HHH")
    assert g["misses"] == {"AAA": 3, "HHH": 1}
    assert {pid: p["orb"] for pid, p in g["players"].items()} == {A: 0, B: 1, H: 0}
    assert g["periods"] == 2


@pytest.mark.parametrize("throw", ["misses technical free throw", "misses flagrant free throw 2 of 2",
                                   "misses clear path free throw 2 of 2"])
def test_the_rebound_after_a_special_missed_free_throw_is_a_formality(throw):
    g = parse.game(pbp_page([
        (1, "5:00.0", "home", f"{player(H)} {throw}"),
        (1, "5:00.0", "home", "Offensive rebound by Team"),
    ]), "202611220HHH")
    assert g["misses"] == {"AAA": 0, "HHH": 0}


def test_a_turnover_ends_the_formality():
    # 202602070OKC: a double lane violation on a missed free throw, a turnover, then a team rebound.
    g = parse.game(pbp_page([
        (1, "5:00.0", "home", f"{player(H)} misses free throw 1 of 2"),
        (1, "5:00.0", "home", f"Turnover by {player(H)} (lane violation)"),
        (1, "5:00.0", "home", "Offensive rebound by Team"),
    ]), "202611220HHH")
    assert g["misses"] == {"AAA": 0, "HHH": 1}


def test_a_shot_ends_the_formality():
    g = parse.game(pbp_page([
        (1, "5:00.0", "home", f"{player(H)} misses free throw 1 of 2"),
        (1, "4:40.0", "away", f"{player(A)} misses 2-pt jump shot from 8 ft"),
        (1, "4:38.0", "away", "Offensive rebound by Team"),
    ]), "202611220HHH")
    assert g["misses"] == {"AAA": 1, "HHH": 0}


def test_a_player_who_only_rebounds_still_played():
    p = counts([
        (1, "11:00.0", "away", f"{player(A)} misses 2-pt jump shot from 8 ft"),
        (1, "10:58.0", "away", f"Offensive rebound by {player(B)}"),
        (1, "10:30.0", "home", f"{player(H)} misses 2-pt jump shot from 8 ft"),
        (1, "10:28.0", "away", f"Defensive rebound by {player('cccc01')}"),
    ])
    assert (p[B]["team"], p[B]["orb"], p["cccc01"]["team"], p["cccc01"]["orb"]) == ("AAA", 1, "AAA", 0)


def test_a_formality_written_as_the_other_team_s_defensive_rebound_is_no_chance():
    # 202510220CHO: a missed technical free throw, then the other team's "Defensive rebound by Team".
    g = parse.game(pbp_page([
        (1, "5:00.0", "home", f"{player(H)} misses technical free throw"),
        (1, "5:00.0", "away", "Defensive rebound by Team"),
        (1, "4:00.0", "home", f"{player(H)} misses free throw 1 of 2"),
        (1, "4:00.0", "away", "Defensive rebound by Team"),
    ]), "202611220HHH")
    assert g["misses"] == {"AAA": 0, "HHH": 0}


def test_a_page_that_reopens_a_period_for_a_late_row_keeps_the_real_periods():
    # 202601080CHO: after "Start of 2nd quarter", a q1 header with one late first-quarter row, then q2 again.
    html = pbp_page([
        (1, "11:00.0", "away", f"{player(A)} misses 2-pt jump shot from 8 ft"),
        (2, "11:30.0", "away", f"{player(A)} misses 2-pt jump shot from 8 ft"),
    ])
    late = ('<tr class="thead" id="q1"><th colspan="6">1 Q</th></tr>'
            '<tr><td>0:00.0</td><td>Instant Replay (Request: Ruling Stands)</td><td>&nbsp;</td><td>0-0</td>'
            '<td>&nbsp;</td><td>&nbsp;</td></tr><tr class="thead" id="q2"><th colspan="6">2 Q</th></tr>')
    html = html.replace('<tr class="thead"><th>Time</th>', late + '<tr class="thead"><th>Time</th>', 2)
    html = html.replace(late, "", 1)  # only after the second quarter's header
    assert html.count('id="q1"') == 2 and html.count('id="q2"') == 2
    assert parse.game(html, "202611220HHH")["periods"] == 2


def test_a_header_row_s_period_is_read_from_its_id():
    from bs4 import BeautifulSoup
    rows = BeautifulSoup('<tr class="thead" id="q3"><th>3 Q</th></tr><tr class="thead" id="q5"><th>1 OT</th></tr>'
                         '<tr class="thead"><th>Time</th></tr>', "html.parser").find_all("tr")
    assert [parse.header_period(row) for row in rows] == [3, 5, None]
