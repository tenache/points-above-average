import json

import pytest

from paa import tracking

# What a Ctrl+A copy of NBA.com looks like: menus, a header whose cells break over lines, tab-separated rows.
MENU = "NBA\nGames\nStats\nPlayers\tTeams\n\nSeason\n2026-27\n"
PASSING_HEADER = "Team\tGP\tW\tL\tMIN\tPasses\nMade\tPasses\nReceived\tAST\tSecondary\nAST\tPotential\nAST\tAST PTS\nCreated\tAST\nAdj\tAST To\nPass%\tAST To\nPass% Adj\n"
PLAYER_HEADER = "PLAYER\tTEAM\tGP\tMIN\tPTS\tFGM\tFGA\tFG%\t3PM\t3PA\t3P%\teFG%\n"


def passing_text(teams=30, ast=10, pot=20):
    rows = "".join(f"Team {i}\t20\t10\t10\t4800\t6000\t6000\t{ast}\t80\t{pot}\t1500\t700\t9.0\t11.0\n"
                   for i in range(teams))
    return MENU + PASSING_HEADER + rows + "Copyright NBA\n"


def player_row(name, fgm, fga, m3, a3):
    return f"{name}\tAAA\t20\t500\t{2 * fgm + m3}\t{fgm}\t{fga}\t0.0\t{m3}\t{a3}\t0.0\t0.0\n"


def players_text(rows):
    return MENU + PLAYER_HEADER + "".join(rows)


def filler(n, prefix="Filler"):
    return [player_row(f"{prefix} {i}", 0, 1, 0, 1) for i in range(n)]


def test_team_passing_joins_a_header_broken_over_lines_and_skips_the_menus():
    result = tracking.team_passing(passing_text(ast=11, pot=20))
    assert result == {"teams": 30, "team_games": 600, "ast": 330, "potential_ast": 600}


def test_team_passing_needs_all_thirty_teams():
    with pytest.raises(tracking.PasteError, match="30"):
        tracking.team_passing(passing_text(teams=29))


def test_page_one_only_is_refused():
    with pytest.raises(tracking.PasteError, match="page 1"):
        tracking.players(players_text(filler(50)), "x")


def test_too_few_players_is_refused():
    with pytest.raises(tracking.PasteError, match="All"):
        tracking.players(players_text(filler(120)), "x")


def test_a_dash_means_no_attempts():
    row = "Dash Player\tAAA\t3\t13\t0\t0\t0\t-\t-\t-\t-\t-\n"
    table = tracking.players(players_text(filler(250) + [row]), "x")
    assert table["Dash Player"] == {"two": (0, 0), "three": (0, 0)}


def test_pages_pasted_one_after_another_count_each_player_once():
    rows = filler(250)
    text = MENU + PLAYER_HEADER + "".join(rows[:125]) + "\nPage 2 of 2\n" + PLAYER_HEADER + "".join(rows[125:])
    assert len(tracking.players(text, "x")) == 250


def test_a_page_pasted_twice_is_refused():
    rows = filler(250)
    with pytest.raises(tracking.PasteError, match="twice"):
        tracking.players(players_text(rows + rows[:10]), "x")


def test_impossible_numbers_are_refused():
    bad = player_row("Bad", 5, 4, 0, 0)
    with pytest.raises(tracking.PasteError, match="impossible"):
        tracking.players(players_text(filler(250) + [bad]), "x")


def test_twos_are_field_goals_minus_threes():
    table = tracking.players(players_text(filler(250) + [player_row("P", 10, 25, 4, 12)]), "x")
    assert table["P"] == {"two": (6, 13), "three": (4, 12)}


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
    raw_pull = (400 + 24) / 1100
    raw_catch = (50 + 300) / 1100
    assert raw_pull > raw_catch


def write_season(folder, passing, catch, pull):
    folder.mkdir(parents=True)
    (folder / "team-passing.txt").write_text(passing, encoding="utf-8")
    (folder / "player-catch-shoot.txt").write_text(catch, encoding="utf-8")
    (folder / "player-pull-up.txt").write_text(pull, encoding="utf-8")


def test_main_writes_the_season_file(tmp_path):
    rows = filler(250) + [player_row("Bogoljub Marković", 10, 25, 4, 12)]
    write_season(tmp_path / "raw" / "2026-27", passing_text(), players_text(rows), players_text(rows))
    assert tracking.main(["2026-27", "--raw", str(tmp_path / "raw"), "--out", str(tmp_path / "out")]) == 0
    saved = json.loads((tmp_path / "out" / "2026-27.json").read_text(encoding="utf-8"))
    assert saved["season"] == "2026-27" and saved["passing"]["ast"] == 300
    assert saved["catch_shoot"]["players"] == 251
    assert saved["within_player"]["two"]["players"] == 1


def test_main_saves_nothing_when_a_table_is_missing(tmp_path, capsys):
    folder = tmp_path / "raw" / "2026-27"
    write_season(folder, passing_text(), players_text(filler(250)), "")
    assert tracking.main(["2026-27", "--raw", str(tmp_path / "raw"), "--out", str(tmp_path / "out")]) == 1
    assert "player-pull-up.txt" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()
