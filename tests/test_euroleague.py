import json

import pytest

from paa import euroleague, update
from tests.test_update import FakeFetcher

GID = "20261125-olympiakos"


def team_link(slug, name):
    return f'<a href="/international/teams/{slug}/2027.html">{name}</a>'


def box_table(table_id, lines, totals=None, commented=True):
    """lines: (slug, name, minutes csk, fga, fta, pts)."""
    rows = "".join(
        f'<tr><th data-stat="player"><a href="/international/players/{slug}.html">{name}</a></th>'
        f'<td data-stat="mp" csk="{csk}">x</td><td data-stat="fga">{fga}</td>'
        f'<td data-stat="fta">{fta}</td><td data-stat="pts">{pts}</td></tr>'
        for slug, name, csk, fga, fta, pts in lines)
    fga, fta, pts = totals or [sum(line[i] for line in lines) for i in (3, 4, 5)]
    foot = (f'<tfoot><tr><th data-stat="player">Team Totals</th><td data-stat="fga">{fga}</td>'
            f'<td data-stat="fta">{fta}</td><td data-stat="pts">{pts}</td></tr></tfoot>')
    table = f'<table id="{table_id}"><tbody>{rows}</tbody>{foot}</table>'
    return f"<!--{table}-->" if commented else table


def box_page(away_lines, home_lines, away=("hapoel-tel-aviv", "Hapoel Tel Aviv B.C."),
             home=("olympiakos", "Olympiacos B.C."), scores=None, home_totals=None):
    scores = scores or (sum(x[5] for x in away_lines), sum(x[5] for x in home_lines))
    return (f'<html><body><div class="scorebox">'
            f'<div><strong>{team_link(*away)}</strong><div class="score">{scores[0]}</div>'
            f'<a href="/international/boxscores/2026-11-19-paris-basket.html">Prev Game</a></div>'
            f'<div><strong>{team_link(*home)}</strong><div class="score">{scores[1]}</div></div></div>'
            f'<div id="all_box-score-visitor">{box_table("box-score-visitor", away_lines)}</div>'
            f'<div id="all_box-score-home">{box_table("box-score-home", home_lines, home_totals)}</div>'
            "</body></html>")


AWAY = [("vasilije-micic-1", "Vasilije Micic", 1789, 8, 5, 16), ("tomer-ginat-1", "Tomer Ginat", 0, 0, 0, 0)]
HOME = [("evan-fournier-1", "Evan Fournier", 1908, 16, 8, 23), ("plays-no-minutes-1", "Ghost", 0, 1, 0, 2)]


def test_attempts_are_estimated_from_free_throws():
    game = euroleague.game(box_page(AWAY, HOME), GID)
    micic = game["players"]["vasilije-micic-1"]
    assert micic["team"] == "hapoel-tel-aviv" and micic["pts"] == 16
    assert micic["att"] == pytest.approx(8 + 0.44 * 5)
    assert game["away"] == "hapoel-tel-aviv" and game["home"] == "olympiakos"
    assert game["teams"] == {"hapoel-tel-aviv": "Hapoel", "olympiakos": "Olympiacos"}


def test_a_player_on_the_bench_all_game_has_not_played():
    game = euroleague.game(box_page(AWAY, HOME), GID)
    assert "tomer-ginat-1" not in game["players"]
    # No minutes written down, but he shot: he played (the minutes are sometimes missing).
    assert game["players"]["plays-no-minutes-1"]["pts"] == 2


def test_a_box_score_missing_players_keeps_the_others_and_says_what_is_missing():
    # Basketball-Reference left players out: the lines add up to less than the team totals.
    game = euroleague.game(box_page(AWAY, HOME, scores=(16, 104), home_totals=(70, 22, 104)), GID)
    assert game["missing"] == {"olympiakos": {"fga": 53, "fta": 14, "pts": 79}}
    assert game["players"]["evan-fournier-1"]["pts"] == 23
    assert euroleague.game(box_page(AWAY, HOME), GID)["missing"] == {}


def test_team_totals_that_miss_the_final_score_are_refused():
    with pytest.raises(ValueError, match="final score"):
        euroleague.game(box_page(AWAY, HOME, scores=(16, 99)), GID)


def test_the_home_team_must_match_the_game_id():
    with pytest.raises(ValueError, match="home team"):
        euroleague.game(box_page(AWAY, HOME), "20261125-real-madrid")
    # A second game at the same arena that day gets "-1".
    assert euroleague.game(box_page(AWAY, HOME), GID + "-1")["home"] == "olympiakos"
    assert euroleague.box_path(GID + "-1") == "/international/boxscores/2026-11-25-olympiakos-1.html"


def test_game_ids_and_paths():
    schedule = ('<table id="regular-season-games">'
                '<tr><th><a href="/international/boxscores/2026-09-24-barcelona.html">Thu, Sep 24, 2026</a></th>'
                '<td><a href="/international/teams/anadolu-efes/2027.html">Anadolu Efes</a></td></tr>'
                '<tr><th>Fri, Apr 16, 2027</th></tr>'  # still to come: no box score link
                '<tr><th><a href="/international/boxscores/2026-11-25-olympiakos.html">Wed, Nov 25, 2026</a></th></tr>'
                "</table>")
    assert euroleague.game_ids(schedule) == ["20260924-barcelona", GID]
    assert euroleague.box_path(GID) == "/international/boxscores/2026-11-25-olympiakos.html"
    assert euroleague.schedule_path(2027) == "/international/euroleague/2027-schedule.html"


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(update, "DATA", tmp_path / "data")
    monkeypatch.setattr(update, "SITE", tmp_path / "site")
    return tmp_path / "data"


def euro_pages(ids, games):
    out = {euroleague.schedule_path(update.SEASON_END_YEAR): '<table>' + "".join(
        f'<tr><th><a href="{euroleague.box_path(gid)}">x</a></th></tr>' for gid in ids) + "</table>"}
    out.update({euroleague.box_path(gid): html for gid, html in games.items()})
    return out


def test_a_refused_game_is_skipped_and_tried_again(data):
    bad = "20261126-olympiakos"
    pages = euro_pages([GID, bad], {GID: box_page(AWAY, HOME), bad: box_page(AWAY, HOME, scores=(1, 2))})
    failed = update.fetch_euroleague(FakeFetcher(pages), 10, log=lambda *_: None)
    assert len(failed) == 1 and failed[0].startswith(bad)
    assert [p.stem for p in (data / "euroleague" / "games").glob("*.json")] == [GID]
    fetcher = FakeFetcher(pages)
    update.fetch_euroleague(fetcher, 10, log=lambda *_: None)
    assert fetcher.requests_made == 2  # the schedule and the refused game, not the saved one


def test_a_schedule_that_no_longer_lists_saved_games_fails_loudly(data):
    update.fetch_euroleague(FakeFetcher(euro_pages([GID], {GID: box_page(AWAY, HOME)})), 10, log=lambda *_: None)
    with pytest.raises(RuntimeError, match="layout"):
        update.fetch_euroleague(FakeFetcher(euro_pages([], {})), 10, log=lambda *_: None)


def test_build_writes_euroleague_json_with_team_names(data):
    update.fetch_euroleague(FakeFetcher(euro_pages([GID], {GID: box_page(AWAY, HOME)})), 10, log=lambda *_: None)
    page = update.build_euroleague(log=lambda *_: None)
    saved = json.loads((data.parent / "site" / "euroleague.json").read_text(encoding="utf-8"))
    assert saved["games"] == 1 and saved["last_night"] == "2026-11-25"
    assert saved["min_pts_per_team_game"] == update.EURO_MIN_PTS_PER_TEAM_GAME
    teams = {r["id"]: r["team"] for r in saved["players"]}
    assert teams == {"vasilije-micic-1": "Hapoel", "evan-fournier-1": "Olympiacos", "plays-no-minutes-1": "Olympiacos"}
    night = saved["nights"]["2026-11-25"]["rows"]
    assert {(r["team"], r["opp"]) for r in night} == {("Hapoel", "Olympiacos"), ("Olympiacos", "Hapoel")}
    assert page["league_ppa"] == pytest.approx(41 / (8 + 0.44 * 5 + 16 + 0.44 * 8 + 1))
    assert saved["check"] == {"players_checked": 0, "mismatches": [], "team_games": 2, "incomplete": 0, "missing_pts": 0}


def test_build_without_euroleague_games_writes_nothing(data):
    assert update.build_euroleague(log=lambda *_: None) is None
    assert not (data.parent / "site" / "euroleague.json").exists()
