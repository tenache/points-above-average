import json
import sys

import pytest
import requests

from paa import euroleague, fetch, update
from tests.pages import pbp_page, player
from tests.test_update import FakeFetcher, pages as nba_pages

GID = "20261125-olympiakos"
quiet = {"log": lambda *_: None}


def team_link(slug, name):
    return f'<a href="/international/teams/{slug}/2027.html">{name}</a>'


def box_table(table_id, lines, totals=None):
    """lines: (slug, name, minutes csk, fga, fta, pts), with turnovers as a 7th value (0 if left out).
    Shipped inside a comment, as on the site. The team's turnovers are its players' plus 2 team turnovers."""
    rows = "".join(
        f'<tr><th data-stat="player"><a href="/international/players/{slug}.html">{name}</a></th>'
        f'<td data-stat="mp" csk="{csk}">x</td><td data-stat="fga">{fga}</td>'
        f'<td data-stat="fta">{fta}</td><td data-stat="tov">{tov[0] if tov else 0}</td><td data-stat="pts">{pts}</td></tr>'
        for slug, name, csk, fga, fta, pts, *tov in lines)
    fga, fta, pts = totals or [sum(line[i] for line in lines) for i in (3, 4, 5)]
    team_tov = sum(line[6] for line in lines if len(line) > 6) + 2
    foot = (f'<tfoot><tr><th data-stat="player">Team Totals</th><td data-stat="fga">{fga}</td>'
            f'<td data-stat="fta">{fta}</td><td data-stat="tov">{team_tov}</td><td data-stat="pts">{pts}</td></tr></tfoot>')
    return f'<!--<table id="{table_id}"><tbody>{rows}</tbody>{foot}</table>-->'


def box_page(away_lines, home_lines, away=("hapoel-tel-aviv", "Hapoel Tel Aviv B.C."),
             home=("olympiakos", "Olympiacos B.C."), scores=None, home_totals=None):
    scores = scores or (sum(x[5] for x in away_lines), (home_totals or [0, 0, sum(x[5] for x in home_lines)])[2])
    return (f'<html><body><div class="scorebox">'
            f'<div><strong>{team_link(*away)}</strong><div class="score">{scores[0]}</div>'
            f'<a href="/international/boxscores/2026-11-19-paris-basket.html">Prev Game</a></div>'
            f'<div><strong>{team_link(*home)}</strong><div class="score">{scores[1]}</div></div></div>'
            f'<div id="all_box-score-visitor">{box_table("box-score-visitor", away_lines)}</div>'
            f'<div id="all_box-score-home">{box_table("box-score-home", home_lines, home_totals)}</div>'
            "</body></html>")


def bench(prefix, n):
    return [(f"{prefix}-bench-{i}", f"{prefix} bench {i}", 600, 1, 0, 0) for i in range(n)]


# Hapoel: fga 12, fta 5, pts 16. Olympiacos: fga 20, fta 8, pts 25.
AWAY = [("vasilije-micic-1", "Vasilije Micic", 1789, 8, 5, 16), ("tomer-ginat-1", "Tomer Ginat", 0, 0, 0, 0)] + bench("a", 4)
HOME = [("evan-fournier-1", "Evan Fournier", 1908, 16, 8, 23), ("plays-no-minutes-1", "Ghost", "", 1, 0, 2)] + bench("h", 3)


def test_attempts_are_estimated_from_free_throws():
    game = euroleague.game(box_page(AWAY, HOME), GID)
    micic = game["players"]["vasilije-micic-1"]
    assert micic["team"] == "hapoel-tel-aviv" and micic["pts"] == 16
    assert micic["att"] == pytest.approx(8 + 0.44 * 5)
    assert game["away"] == "hapoel-tel-aviv" and game["home"] == "olympiakos"
    assert game["teams"] == {"hapoel-tel-aviv": "Hapoel", "olympiakos": "Olympiacos"}
    assert game["missing"] == {}


def test_turnovers_are_read_and_not_checked_against_the_team_totals():
    # The team totals hold 2 team turnovers more than the players' lines: nothing is missing.
    away = [AWAY[0][:6] + (3,)] + AWAY[1:]
    game = euroleague.game(box_page(away, HOME), GID)
    assert game["players"]["vasilije-micic-1"]["tov"] == 3
    assert game["players"]["a-bench-0"]["tov"] == 0 and "stl_tov" not in game["players"]["a-bench-0"]
    assert game["missing"] == {}


def test_a_player_on_the_bench_all_game_has_not_played():
    game = euroleague.game(box_page(AWAY, HOME), GID)
    assert "tomer-ginat-1" not in game["players"]
    # No minutes written down, but he shot: he played (the minutes are sometimes missing).
    assert game["players"]["plays-no-minutes-1"]["pts"] == 2


def test_a_box_score_missing_a_player_keeps_the_others_and_says_what_is_missing():
    game = euroleague.game(box_page(AWAY, HOME, home_totals=(30, 10, 40)), GID)
    assert game["missing"] == {"olympiakos": {"fga": 10, "fta": 2, "pts": 15}}
    assert game["players"]["evan-fournier-1"]["pts"] == 23


def test_a_box_score_missing_too_much_is_refused():
    # Rows that stopped being read (a layout change) look like a huge gap: refused, tried again.
    # Olympiacos's lines: fga 20, fta 8, pts 25. Each cap on its own, just over and just at it.
    for totals in ((46, 8, 25), (20, 29, 25), (20, 8, 66)):
        with pytest.raises(ValueError, match="missing too much"):
            euroleague.game(box_page(AWAY, HOME, home_totals=totals), GID)
    assert euroleague.game(box_page(AWAY, HOME, home_totals=(45, 28, 65)), GID)["missing"] == {
        "olympiakos": {"fga": 25, "fta": 20, "pts": 40}}
    with pytest.raises(ValueError, match="only 2 players"):
        euroleague.game(box_page(AWAY, HOME[:2]), GID)


def test_a_player_listed_twice_under_two_names_counts_once():
    # Seen on 2026-11-20: "Eli John Ndiaye" and "Eli Ndiaye", same minutes, same line.
    twice = HOME + [("evan-j-fournier-1", "Evan J. Fournier", 1908, 16, 8, 23)]
    game = euroleague.game(box_page(AWAY, twice, home_totals=(20, 8, 25)), GID)
    assert "evan-j-fournier-1" not in game["players"] and game["missing"] == {}
    # The same numbers with other minutes is another player: refused, not dropped.
    other = HOME + [("evan-j-fournier-1", "Evan J. Fournier", 1500, 16, 8, 23)]
    with pytest.raises(ValueError, match="more than its team totals"):
        euroleague.game(box_page(AWAY, other, home_totals=(20, 8, 25)), GID)
    # More than the totals with no repeated line: misread, refused.
    with pytest.raises(ValueError, match="more than its team totals"):
        euroleague.game(box_page(AWAY, HOME, home_totals=(20, 8, 24)), GID)


def test_team_totals_that_miss_the_final_score_are_refused():
    with pytest.raises(ValueError, match="final score"):
        euroleague.game(box_page(AWAY, HOME, scores=(16, 99)), GID)


def test_the_home_team_must_match_the_game_id():
    with pytest.raises(ValueError, match="home team"):
        euroleague.game(box_page(AWAY, HOME), "20261125-real-madrid")
    assert euroleague.game(box_page(AWAY, HOME), GID + "-1")["home"] == "olympiakos"
    assert euroleague.box_path(GID + "-1") == "/international/boxscores/2026-11-25-olympiakos-1.html"


def test_game_ids_and_paths():
    schedule = ('<table id="regular-season-games">'
                '<tr><th><a href="/international/boxscores/2026-09-24-barcelona.html">Thu, Sep 24, 2026</a></th>'
                '<td><a href="/international/teams/anadolu-efes/2027.html">Anadolu Efes</a></td></tr>'
                '<tr><th>Fri, Apr 16, 2027</th></tr>'  # still to come: no box score link
                '<tr><th><a href="/international/boxscores/2026-11-25-olympiakos.html">Wed, Nov 25, 2026</a></th></tr>'
                "</table>"
                '<!--<table id="playoff-games"><tr><th><a href="/international/boxscores/2027-04-28-real-madrid.html">'
                "x</a></th></tr></table>-->")
    assert euroleague.game_ids(schedule) == ["20260924-barcelona", GID, "20270428-real-madrid"]
    assert euroleague.box_path(GID) == "/international/boxscores/2026-11-25-olympiakos.html"
    assert euroleague.schedule_path(2027) == "/international/euroleague/2027-schedule.html"


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(update, "DATA", tmp_path / "data")
    monkeypatch.setattr(update, "SITE", tmp_path / "site")
    monkeypatch.setattr(update, "months_to_check", lambda today: ["november"])
    return tmp_path / "data"


def site(data, name):
    return json.loads((data.parent / "site" / name).read_text(encoding="utf-8"))


def euro_pages(ids, games):
    out = {euroleague.schedule_path(update.SEASON_END_YEAR): "<table>" + "".join(
        f'<tr><th><a href="{euroleague.box_path(gid)}">x</a></th></tr>' for gid in ids) + "</table>"}
    out.update({euroleague.box_path(gid): html for gid, html in games.items()})
    return out


def test_a_refused_game_is_skipped_and_tried_again(data):
    bad = "20261126-olympiakos"
    pages = euro_pages([GID, bad], {GID: box_page(AWAY, HOME), bad: box_page(AWAY, HOME, scores=(1, 2))})
    failed = update.fetch_euroleague(FakeFetcher(pages), 10, **quiet)
    assert len(failed) == 1 and failed[0].startswith(bad)
    assert [p.stem for p in (data / "euroleague" / "games").glob("*.json")] == [GID]
    fetcher = FakeFetcher(pages)
    update.fetch_euroleague(fetcher, 10, **quiet)
    assert fetcher.requests_made == 2  # the schedule and the refused game, not the saved one


def test_a_schedule_that_no_longer_lists_saved_games_fails_loudly(data):
    update.fetch_euroleague(FakeFetcher(euro_pages([GID], {GID: box_page(AWAY, HOME)})), 10, **quiet)
    with pytest.raises(RuntimeError, match="layout"):
        update.fetch_euroleague(FakeFetcher(euro_pages([], {})), 10, **quiet)


def save(data, gid, away, home, lines, missing=None):
    """A saved game: lines are (pid, team, pts, att)."""
    folder = data / "euroleague" / "games"
    folder.mkdir(parents=True, exist_ok=True)
    players = {pid: {"team": team, "name": pid, "pts": pts, "att": att, "fga": att, "fta": 0}
               for pid, team, pts, att in lines}
    game = {"id": gid, "away": away, "home": home, "players": players, "missing": missing or {},
            "teams": {away: away.title(), home: home.title()}}
    (folder / f"{gid}.json").write_text(json.dumps(game), encoding="utf-8")


def test_build_writes_euroleague_json_with_team_names(data):
    update.fetch_euroleague(FakeFetcher(euro_pages([GID], {GID: box_page(AWAY, HOME)})), 10, **quiet)
    page = update.build_euroleague(**quiet)
    saved = site(data, "euroleague.json")
    assert saved["games"] == 1 and saved["last_night"] == "2026-11-25"
    teams = {r["id"]: r["team"] for r in saved["players"]}
    assert teams["vasilije-micic-1"] == "Hapoel" and teams["evan-fournier-1"] == "Olympiacos"
    night = saved["nights"]["2026-11-25"]["rows"]
    assert {(r["team"], r["opp"]) for r in night} == {("Hapoel", "Olympiacos"), ("Olympiacos", "Hapoel")}
    assert page["league_ppp"] == pytest.approx(41 / (12 + 0.44 * 5 + 20 + 0.44 * 8))
    assert saved["check"] == {"players_checked": 0, "mismatches": [], "team_games": 2, "incomplete": 0, "missing_pts": 0}


def test_the_euroleague_minimums_are_its_own(data):
    # 9 points in one of his team's 2 games: 4.5 per team game (on at 4, off at the NBA's 5),
    # and a 9-point game (in at 7, out at the NBA's 10).
    save(data, "20261001-bbb", "aaa", "bbb", [("p", "aaa", 9, 9), ("q", "aaa", 30, 30), ("r", "bbb", 30, 30)])
    save(data, "20261002-bbb", "aaa", "bbb", [("q", "aaa", 30, 30), ("r", "bbb", 30, 30)],
         missing={"aaa": {"fga": 3, "fta": 0, "pts": 4}})
    update.build_euroleague(**quiet)
    saved = site(data, "euroleague.json")
    assert (saved["min_pts_per_team_game"], saved["min_night_pts"]) == (4, 7)
    assert {r["id"]: r["qualified"] for r in saved["players"]}["p"] is True
    assert {r["id"]: r["qualified"] for r in saved["teammates"]}["p"] is True
    assert "p" in [r["id"] for r in saved["nights"]["2026-10-01"]["rows"]]
    assert saved["check"]["incomplete"] == 1 and saved["check"]["missing_pts"] == 4


def test_the_euroleague_season_starts_before_the_nbas(data):
    save(data, "20260920-bbb", "aaa", "bbb", [("q", "aaa", 30, 30), ("r", "bbb", 30, 30)])
    save(data, "20260620-bbb", "aaa", "bbb", [("old", "aaa", 30, 30), ("r", "bbb", 30, 30)])  # last season
    assert not update.this_season("20260920") and update.euro_season("20260920-bbb")
    assert update.euro_season("20260701-bbb") and not update.euro_season("20260630-bbb")
    assert update.euro_season("20270630-bbb") and not update.euro_season("20270701-bbb")
    update.build_euroleague(**quiet)
    saved = site(data, "euroleague.json")
    assert saved["games"] == 1 and "old" not in [r["id"] for r in saved["players"]]


def test_with_no_games_a_league_gets_an_empty_page(data):
    assert update.build_euroleague(**quiet) is None
    assert site(data, "euroleague.json")["games"] == 0


def test_build_both_publishes_the_euroleague_before_the_nba_starts(data):
    save(data, "20260924-bbb", "aaa", "bbb", [("q", "aaa", 30, 30), ("r", "bbb", 30, 30)])
    update.build_both(**quiet)
    assert site(data, "data.json")["games"] == 0 and site(data, "euroleague.json")["games"] == 1
    for path in (data / "euroleague" / "games").glob("*.json"):
        path.unlink()
    with pytest.raises(SystemExit, match="either league"):
        update.build_both(**quiet)


NBA_GAME = "202611010HHH"


def both_pages(nba_ids=(NBA_GAME,)):
    nba = pbp_page([(1, "11:00.0", "away", f"{player('aaaa01')} makes 2-pt jump shot from 8 ft")])
    out = nba_pages(list(nba_ids), {gid: nba for gid in nba_ids})
    out.update(euro_pages([GID], {GID: box_page(AWAY, HOME)}))
    return out


def run_main(monkeypatch, fetcher, *args):
    monkeypatch.setattr(fetch, "Fetcher", lambda **_: fetcher)
    monkeypatch.setattr(sys, "argv", ["update", *args])
    update.main()


def test_main_fetches_and_builds_both_leagues(data, monkeypatch):
    run_main(monkeypatch, FakeFetcher(both_pages()))
    assert site(data, "data.json")["games"] == 1 and site(data, "euroleague.json")["games"] == 1


def test_one_league_failing_doesnt_stop_the_other(data, monkeypatch):
    # The NBA's schedule no longer lists a saved game (a layout change): the EuroLeague is still
    # fetched and built, and the run fails at the end.
    run_main(monkeypatch, FakeFetcher(both_pages()))
    later = "20261127-olympiakos"
    pages = both_pages(nba_ids=())
    pages.update(euro_pages([GID, later], {later: box_page(AWAY, HOME)}))
    with pytest.raises(SystemExit, match="NBA: the schedule pages"):
        run_main(monkeypatch, FakeFetcher(pages))
    assert (data / "euroleague" / "games" / f"{later}.json").exists()
    assert site(data, "euroleague.json")["games"] == 2 and site(data, "data.json")["games"] == 1


class RaisingFetcher(FakeFetcher):
    """A page can be an exception to raise (a timeout, a rate limit)."""

    def get(self, path, use_cache=True):
        if isinstance(self.pages.get(path), Exception):
            self.requests_made += 1
            raise self.pages[path]
        return super().get(path, use_cache)


@pytest.mark.parametrize("refusal, error", [
    (403, requests.HTTPError),
    (requests.Timeout("no answer"), requests.Timeout),
    (fetch.RateLimited("429"), fetch.RateLimited),
])
def test_a_refusal_stops_both_leagues(data, monkeypatch, refusal, error):
    pages = both_pages()
    pages[fetch.pbp_path(NBA_GAME)] = refusal
    fetcher = RaisingFetcher(pages)
    with pytest.raises(error):
        run_main(monkeypatch, fetcher)
    assert fetcher.requests_made == 2  # the NBA schedule and the refused game: no EuroLeague request


def test_the_fetcher_says_rate_limited(tmp_path):
    class Answer:
        status_code = 429

    class Session:
        headers = {}

        def get(self, *args, **kwargs):
            return Answer()

    with pytest.raises(fetch.RateLimited):
        fetch.Fetcher(session=Session(), delay=0).get("/x")


def test_a_missing_nba_page_doesnt_stop_the_euroleague(data, monkeypatch):
    # Before the NBA season its totals page may not be up yet (404): the EuroLeague still runs.
    pages = both_pages()
    pages[fetch.totals_path(update.SEASON_END_YEAR)] = 404
    with pytest.raises(SystemExit, match="NBA: 404"):
        run_main(monkeypatch, FakeFetcher(pages))
    assert (data / "euroleague" / "games" / f"{GID}.json").exists()
    assert site(data, "euroleague.json")["games"] == 1
