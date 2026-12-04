import json
import os

import pytest

from paa import tracking, update

# What a Ctrl+A copy of NBA.com looks like: menus, a header whose cells break over lines, tab-separated rows.
MENU = "NBA\nGames\nStats\nPlayers\tTeams\n\nSeason\n2026-27\n"
PASSING_HEADER = ("Team\tGP\tW\tL\tMIN\tPasses\nMade\tPasses\nReceived\tAST\tSecondary\nAST\tPotential\nAST\tAST PTS\n"
                  "Created\tAST\nAdj\tAST To\nPass%\tAST To\nPass% Adj\n")
CATCH_HEADER = "PLAYER\tTEAM\tGP\tMIN\tPTS\tFGM\tFGA\tFG%\t3PM\t3PA\t3P%\teFG%\n"
PULL_HEADER = "PLAYER\tTEAM\tGP\tW\tL\tMIN\tPTS\tFGM\tFGA\tFG%\t3PM\t3PA\t3P%\teFG%\n"
CATCH, PULL = "player-catch-shoot.txt", "player-pull-up.txt"


def passing_text(teams=30, gp=20, ast=10, pot=20, names=None):
    names = names or [f"Team {i}" for i in range(teams)]
    rows = "".join(f"{n}\t{gp}\t10\t10\t4800\t6000\t6000\t{ast}\t80\t{pot}\t1500\t700\t9.0\t11.0\n" for n in names)
    return MENU + PASSING_HEADER + rows + "Copyright NBA\n"


def player_row(name, fgm, fga, m3, a3, gp=20, pull=False):
    wl = "\t10\t10" if pull else ""
    return f"{name}\tAAA\t{gp}{wl}\t500\t{2 * fgm + m3}\t{fgm}\t{fga}\t0.0\t{m3}\t{a3}\t0.0\t0.0\n"


def players_text(rows, pull=False):
    return MENU + (PULL_HEADER if pull else CATCH_HEADER) + "".join(rows)


def filler(n, pull=False, catch_threes=True):
    """n players; catch & shoot mostly threes, pull-ups mostly twos, as in the real tables."""
    if pull:
        return [player_row(f"Player {i}", 2, 5, 0, 0, pull=True) for i in range(n)]
    return [player_row(f"Player {i}", 2, 5, 2, 4 if catch_threes else 1) for i in range(n)]


def test_team_passing_joins_a_header_broken_over_lines_and_skips_the_menus():
    result = tracking.team_passing(passing_text(ast=11, pot=20))
    assert result == {"teams": 30, "team_games": 600, "most_games": 20, "fewest_games": 20,
                      "ast": 330, "potential_ast": 600}


def test_team_passing_needs_all_thirty_teams():
    with pytest.raises(tracking.PasteError, match="30"):
        tracking.team_passing(passing_text(teams=29))


def test_team_passing_needs_thirty_different_teams():
    names = [f"Team {i}" for i in range(29)] + ["Team 0"]
    with pytest.raises(tracking.PasteError, match="29 different teams"):
        tracking.team_passing(passing_text(names=names))


def test_a_table_pasted_into_the_wrong_file_is_refused():
    with pytest.raises(tracking.PasteError, match="right page"):
        tracking.players(players_text(filler(250, pull=True), pull=True), CATCH)
    with pytest.raises(tracking.PasteError, match="right page"):
        tracking.players(players_text(filler(250)), PULL)


def test_a_lone_header_word_before_the_table_is_not_the_header():
    text = "Team\nAll Teams\n" + passing_text()
    assert tracking.team_passing(text)["teams"] == 30
    text = "PLAYER\nSearch\n" + players_text(filler(250))
    assert len(tracking.players(text, CATCH)) == 250


def test_page_one_only_is_refused():
    with pytest.raises(tracking.PasteError, match="page 1"):
        tracking.players(players_text(filler(50)), CATCH)


def test_too_few_players_is_refused():
    with pytest.raises(tracking.PasteError, match="All"):
        tracking.players(players_text(filler(120)), CATCH)


def test_a_dash_means_no_attempts():
    row = "Dash Player\tAAA\t3\t13\t0\t0\t0\t-\t-\t-\t-\t-\n"
    table = tracking.players(players_text(filler(250) + [row]), CATCH)
    assert table["Dash Player"] == {"gp": 3, "two": (0, 0), "three": (0, 0)}


def test_pages_pasted_one_after_another_count_each_player_once():
    rows = filler(250)
    text = MENU + CATCH_HEADER + "".join(rows[:125]) + "\nPage 2 of 2\n" + CATCH_HEADER + "".join(rows[125:])
    assert len(tracking.players(text, CATCH)) == 250


def test_a_page_pasted_twice_is_refused():
    rows = filler(250)
    with pytest.raises(tracking.PasteError, match="twice"):
        tracking.players(players_text(rows + rows[:10]), CATCH)


@pytest.mark.parametrize("fgm, fga, m3, a3", [
    (5, 4, 0, 0),   # more makes than attempts
    (2, 5, 3, 4),   # more threes made than field goals
    (3, 5, 3, 2),   # more threes made than threes tried
    (2, 5, 0, 6),   # more threes tried than field goals
    (4, 5, 0, 3),   # 4 twos made on 2 twos tried
])
def test_impossible_numbers_are_refused(fgm, fga, m3, a3):
    with pytest.raises(tracking.PasteError, match="impossible"):
        tracking.players(players_text(filler(250) + [player_row("Bad", fgm, fga, m3, a3)]), CATCH)


def test_twos_are_field_goals_minus_threes():
    table = tracking.players(players_text(filler(250) + [player_row("P", 10, 25, 4, 12)]), CATCH)
    assert table["P"] == {"gp": 20, "two": (6, 13), "three": (4, 12)}


def test_totals_add_makes_and_attempts():
    table = {"A": {"two": (1, 3), "three": (2, 7)}, "B": {"two": (4, 9), "three": (0, 1)}}
    assert tracking.totals(table) == {"two": {"fgm": 5, "fga": 12}, "three": {"fgm": 2, "fga": 8}}


def test_within_player_compares_each_player_with_himself():
    # A: catch 5/10, pull-up 4/10 -> n = 20.  B: catch 1/2, pull-up 6/18 -> n = 20.
    catch = {"A": {"two": (5, 10), "three": (0, 0)}, "B": {"two": (1, 2), "three": (0, 0)},
             "only catch": {"two": (9, 10), "three": (0, 0)}}
    pull = {"A": {"two": (4, 10), "three": (0, 0)}, "B": {"two": (6, 18), "three": (0, 0)}}
    w = tracking.within_player(catch, pull)
    # num = 4*10/20 + 6*2/20 = 2.6; den = 5*10/20 + 1*18/20 = 3.4
    assert w["two"] == {"num": 2.6, "den": 3.4, "players": 2}
    assert w["three"] == {"num": 0, "den": 0, "players": 0}


def test_within_player_is_not_fooled_by_who_shoots_pull_ups():
    # Every player makes pull-ups at 0.8 times his catch-and-shoot rate, but the good shooter takes the
    # pull-ups: the raw league rates say pull-ups are better, the within-player ratio says 0.8.
    catch = {"good": {"two": (50, 100), "three": (0, 0)}, "poor": {"two": (300, 1000), "three": (0, 0)}}
    pull = {"good": {"two": (400, 1000), "three": (0, 0)}, "poor": {"two": (24, 100), "three": (0, 0)}}
    w = tracking.within_player(catch, pull)["two"]
    assert w["num"] / w["den"] == pytest.approx(0.8)
    assert (400 + 24) / 1100 > (50 + 300) / 1100


def tables(n=250, gp=20):
    passing = tracking.team_passing(passing_text(gp=gp))
    catch = tracking.players(players_text([player_row(f"Player {i}", 2, 5, 2, 4, gp=gp) for i in range(n)]), CATCH)
    pull = tracking.players(players_text(filler(n, pull=True), pull=True), PULL)
    return passing, catch, pull


def test_the_player_tables_must_list_the_same_players():
    passing, catch, pull = tables()
    del pull["Player 0"]
    with pytest.raises(tracking.PasteError, match="different players"):
        tracking.check_tables(passing, catch, pull)


def test_catch_and_shoot_must_have_more_threes_than_pull_ups():
    passing, catch, pull = tables()
    tracking.check_tables(passing, catch, pull)
    with pytest.raises(tracking.PasteError, match="each other's files"):
        tracking.check_tables(passing, pull, catch)


def test_player_and_team_tables_must_be_the_same_season():
    passing, catch, pull = tables()
    for p in catch.values():
        p["gp"] = 82
    with pytest.raises(tracking.PasteError, match="same season"):
        tracking.check_tables(passing, catch, pull)


def saved_games(teams_games=20, players=250):
    names = [f"p{i}" for i in range(players)]
    return [{"away": "AAA", "home": f"T{g}", "players": {n: {} for n in names}} for g in range(teams_games)]


def test_this_seasons_tables_must_fit_the_saved_games():
    passing, catch, _ = tables(gp=20)
    tracking.check_season("2026-27", "2026-27", passing, catch, saved_games(20))
    tracking.check_season("2026-27", "2026-27", passing, catch, saved_games(18))  # NBA.com a little ahead
    with pytest.raises(tracking.PasteError, match="is it 2026-27"):
        tracking.check_season("2026-27", "2026-27", passing, catch, saved_games(17))
    with pytest.raises(tracking.PasteError, match="page missing"):
        tracking.check_season("2026-27", "2026-27", passing, catch, saved_games(20, players=300))


def test_a_finished_season_needs_82_games_and_a_future_one_is_refused():
    passing, catch, _ = tables(gp=20)
    with pytest.raises(tracking.PasteError, match="82"):
        tracking.check_season("2025-26", "2026-27", passing, catch)
    passing, catch, _ = tables(gp=82)
    tracking.check_season("2025-26", "2026-27", passing, catch)
    with pytest.raises(tracking.PasteError, match="SEASON_LABEL"):
        tracking.check_season("2027-28", "2026-27", passing, catch)


def test_a_copy_older_or_smaller_than_the_saved_one_is_refused():
    passing, catch, _ = tables(gp=82)
    previous = {"copied": "2026-04-20", "passing": {"team_games": 2460}, "catch_shoot": {"players": 250}}
    tracking.check_season("2025-26", "2026-27", passing, catch, previous=previous)
    with pytest.raises(tracking.PasteError, match="page missing"):
        tracking.check_season("2025-26", "2026-27", passing, catch, previous={**previous, "catch_shoot": {"players": 260}})
    passing, catch, _ = tables(gp=20)
    with pytest.raises(tracking.PasteError, match="old table"):
        tracking.check_season("2026-27", "2026-27", passing, catch, saved_games(20),
                              previous={**previous, "passing": {"team_games": 700}})


def test_utf16_and_a_bom_are_read_and_other_encodings_refused(tmp_path):
    path = tmp_path / "x.txt"
    path.write_bytes("Bogoljub Marković".encode("utf-16"))
    assert tracking.read_paste(path) == "Bogoljub Marković"
    path.write_bytes("﻿Bogoljub Marković".encode("utf-8"))
    assert tracking.read_paste(path) == "Bogoljub Marković"
    path.write_bytes("Nikola Jokić".encode("utf-8").replace(b"\xc4\x87", b"\xe6"))
    with pytest.raises(tracking.PasteError, match="UTF-8"):
        tracking.read_paste(path)


def write_season(folder, passing, catch, pull):
    folder.mkdir(parents=True)
    (folder / "team-passing.txt").write_text(passing, encoding="utf-8")
    (folder / CATCH).write_text(catch, encoding="utf-8")
    (folder / PULL).write_text(pull, encoding="utf-8")


def test_the_copy_date_is_the_newest_file_and_a_stale_file_is_refused(tmp_path):
    folder = tmp_path / "2026-27"
    write_season(folder, "a", "b", "c")
    day = 86400
    for name, t in (("team-passing.txt", 1_780_000_000), (CATCH, 1_780_000_000 + day), (PULL, 1_780_000_000)):
        os.utime(folder / name, (t, t))
    assert tracking.copied_date(folder) == "2026-05-29"
    os.utime(folder / PULL, (1_780_000_000 - 10 * day,) * 2)
    with pytest.raises(tracking.PasteError, match=PULL):
        tracking.copied_date(folder)


def run_main(tmp_path, monkeypatch, rows=250, gp=20):
    monkeypatch.setattr(update, "load_games", lambda: saved_games(gp, players=rows))
    return tracking.main(["2026-27", "--raw", str(tmp_path / "raw"), "--out", str(tmp_path / "out")])


def test_main_writes_the_season_file(tmp_path, monkeypatch, capsys):
    catch = [player_row(f"Player {i}", 2, 5, 2, 4) for i in range(250)] + [player_row("Bogoljub Marković", 10, 25, 4, 12)]
    pull = filler(250, pull=True) + [player_row("Bogoljub Marković", 3, 10, 1, 2, pull=True)]
    write_season(tmp_path / "raw" / "2026-27", passing_text(), players_text(catch), players_text(pull, pull=True))
    assert run_main(tmp_path, monkeypatch) == 0
    saved = json.loads((tmp_path / "out" / "2026-27.json").read_text(encoding="utf-8"))
    assert saved["season"] == "2026-27" and saved["passing"]["ast"] == 300
    assert saved["catch_shoot"] == {"players": 251, "two": {"fgm": 6, "fga": 263}, "three": {"fgm": 504, "fga": 1012}}
    assert saved["pull_up"] == {"players": 251, "two": {"fgm": 502, "fga": 1258}, "three": {"fgm": 1, "fga": 2}}
    assert saved["within_player"]["two"]["players"] == 251
    out = capsys.readouterr().out
    assert "Assisted FG% (assists / potential assists): 0.500" in out
    # Marković is the only player with catch-and-shoot threes and pull-up threes: 4/12 against 1/2.
    assert "pull-up / catch = 1.500, f = -0.500 (1 players)" in out


def test_main_saves_nothing_when_a_table_is_missing(tmp_path, monkeypatch, capsys):
    write_season(tmp_path / "raw" / "2026-27", passing_text(), players_text(filler(250)), "")
    assert run_main(tmp_path, monkeypatch) == 1
    assert PULL in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_a_traded_player_may_have_played_more_games_than_any_team():
    passing, catch, pull = tables()
    catch["Player 0"]["gp"] = 24
    tracking.check_tables(passing, catch, pull)
    catch["Player 0"]["gp"] = 25
    with pytest.raises(tracking.PasteError, match="same season"):
        tracking.check_tables(passing, catch, pull)


def test_a_finished_season_with_one_team_short_is_refused():
    passing, catch, _ = tables(gp=82)
    with pytest.raises(tracking.PasteError, match="81–82"):
        tracking.check_season("2025-26", "2026-27", {**passing, "fewest_games": 81}, catch)


def test_no_saved_games_points_to_the_daily_update_not_the_copy():
    passing, catch, _ = tables(gp=7)
    with pytest.raises(tracking.PasteError, match="daily update"):
        tracking.check_season("2026-27", "2026-27", passing, catch, [])


def test_a_header_like_menu_line_with_tabs_is_skipped():
    text = "Team\tPlayers\tStandings\n" + passing_text()
    assert tracking.team_passing(text)["teams"] == 30


def test_main_compares_with_the_copy_already_saved(tmp_path, monkeypatch, capsys):
    write_season(tmp_path / "raw" / "2026-27", passing_text(),
                 players_text([player_row(f"Player {i}", 2, 5, 2, 4) for i in range(250)]),
                 players_text(filler(250, pull=True), pull=True))
    out = tmp_path / "out"
    out.mkdir()
    (out / "2026-27.json").write_text(json.dumps(
        {"copied": "2026-11-01", "passing": {"team_games": 600}, "catch_shoot": {"players": 300}}), encoding="utf-8")
    assert run_main(tmp_path, monkeypatch) == 1
    assert "fewer players (250)" in capsys.readouterr().err
