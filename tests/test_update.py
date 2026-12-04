import json
import sys

import pytest
import requests

from paa import fetch, parse, update
from tests.pages import pbp_page, player, totals_page

GOOD, BAD = "202611010HHH", "202611020HHH"


class FakeFetcher:
    def __init__(self, pages):
        self.pages = pages
        self.requests_made = 0

    def get(self, path, use_cache=True):
        self.requests_made += 1
        page = self.pages[path]
        if isinstance(page, int):
            response = requests.Response()
            response.status_code = page
            raise requests.HTTPError(f"{page}", response=response)
        return page


def schedule(*ids):
    return '<table id="schedule">' + "".join(
        f'<tr><td><a href="/boxscores/{gid}.html">Box Score</a></td></tr>' for gid in ids) + "</table>"


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(update, "DATA", tmp_path / "data")
    monkeypatch.setattr(update, "SITE", tmp_path / "site")
    monkeypatch.setattr(update, "months_to_check", lambda today: ["november"])
    return tmp_path / "data"


def pages(schedule_ids, games):
    out = {fetch.schedule_path(update.SEASON_END_YEAR, "november"): schedule(*schedule_ids),
           fetch.totals_path(update.SEASON_END_YEAR): totals_page([("aaaa01", "Ann A", "AAA", 1, 1, 0, 2)])}
    out.update({fetch.pbp_path(gid): html for gid, html in games.items()})
    return out


def test_a_bad_game_is_skipped_and_the_others_are_saved(data):
    good = pbp_page([(1, "11:00.0", "away", f"{player('aaaa01')} makes 2-pt jump shot from 8 ft")])
    failed = update.fetch_new(FakeFetcher(pages([BAD, GOOD], {BAD: "<html></html>", GOOD: good})), 10)
    assert len(failed) == 1 and failed[0].startswith(BAD)
    assert sorted(p.stem for p in (data / "games").glob("*.json")) == [GOOD]
    assert json.loads((data / "players.json").read_text(encoding="utf-8")) == {"aaaa01": "Ann A"}
    assert not list(data.rglob("*.tmp"))


def test_a_missing_page_is_skipped_but_a_refusal_stops_the_run(data):
    good = pbp_page([(1, "11:00.0", "away", f"{player('aaaa01')} makes 2-pt jump shot from 8 ft")])
    failed = update.fetch_new(FakeFetcher(pages([BAD, GOOD], {BAD: 404, GOOD: good})), 10)
    assert len(failed) == 1 and (data / "games" / f"{GOOD}.json").exists()
    fetcher = FakeFetcher(pages([GOOD, "202611030HHH", "202611040HHH"], {"202611030HHH": 403, "202611040HHH": good}))
    with pytest.raises(requests.HTTPError):
        update.fetch_new(fetcher, 10)
    assert fetcher.requests_made == 2  # the schedule, then the refused game: nothing more


def test_reparse_never_goes_online(data, tmp_path, monkeypatch):
    (data / "games").mkdir(parents=True)
    (data / "games" / f"{GOOD}.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(requests.Session, "get", lambda *a, **k: pytest.fail("went online"))
    failed = update.reparse(tmp_path / "empty-cache")
    assert len(failed) == 1 and "cache" in failed[0]


def test_a_schedule_that_no_longer_lists_saved_games_fails_loudly(data):
    (data / "games").mkdir(parents=True)
    (data / "games" / f"{GOOD}.json").write_text("{}", encoding="utf-8")
    with pytest.raises(RuntimeError, match="layout"):
        update.fetch_new(FakeFetcher(pages([], {})), 10)


def test_build_refuses_to_publish_an_empty_page(data):
    with pytest.raises(SystemExit):
        update.build()


def test_build_writes_the_page_data(data):
    good = pbp_page([(1, "11:00.0", "away", f"{player('aaaa01')} makes 2-pt jump shot from 8 ft"),
                     (1, "10:00.0", "home", f"{player('hhhh01')} misses 2-pt jump shot from 8 ft")])
    update.fetch_new(FakeFetcher(pages([GOOD], {GOOD: good})), 10)
    page = update.build(log=lambda *_: None)
    assert page["league_ppa"] == 1 and page["last_night"] == "2026-11-01"
    assert [r["name"] for r in page["players"]] == ["Ann A", "hhhh01"]


def test_reparse_can_fetch_the_pages_it_doesnt_have(data, tmp_path, monkeypatch):
    (data / "games").mkdir(parents=True)
    for gid in (GOOD, BAD):
        (data / "games" / f"{gid}.json").write_text("{}", encoding="utf-8")
    page = pbp_page([(1, "11:00.0", "away", f"{player('aaaa01')} makes 2-pt jump shot from 8 ft")])
    online = FakeFetcher({fetch.pbp_path(GOOD): page, fetch.pbp_path(BAD): 404})
    monkeypatch.setattr(requests.Session, "get", lambda *a, **k: pytest.fail("went online on its own"))
    failed = update.reparse(tmp_path / "cache", fetcher=online)
    assert len(failed) == 1 and failed[0].startswith(BAD)
    saved = json.loads((data / "games" / f"{GOOD}.json").read_text(encoding="utf-8"))
    assert saved["shots"] == ["aaaa01|2|1|8|jump shot|"]
    (data / "games" / f"{GOOD}.json").write_text("{}", encoding="utf-8")
    refusing = FakeFetcher({fetch.pbp_path(BAD): 403, fetch.pbp_path(GOOD): page})
    with pytest.raises(requests.HTTPError):
        update.reparse(tmp_path / "cache", fetcher=refusing)
    # Games before the refusal are kept; a refusal leaves the rest as they were.
    assert "shots" in json.loads((data / "games" / f"{GOOD}.json").read_text(encoding="utf-8"))
    assert (data / "games" / f"{BAD}.json").read_text(encoding="utf-8") == "{}"


def test_reparse_counts_only_its_own_fetches(data, tmp_path):
    (data / "games").mkdir(parents=True)
    (data / "games" / f"{GOOD}.json").write_text("{}", encoding="utf-8")
    page = pbp_page([(1, "11:00.0", "away", f"{player('aaaa01')} makes 2-pt jump shot from 8 ft")])
    online = FakeFetcher({fetch.pbp_path(GOOD): page})
    online.requests_made = 5  # the run fetched other pages before
    lines = []
    update.reparse(tmp_path / "cache", log=lines.append, fetcher=online)
    assert "fetched 1 pages that weren't cached" in lines


def saved_game(data):
    (data / "games").mkdir(parents=True)
    game = parse.game(pbp_page([(1, "11:00.0", "away", f"{player('aaaa01')} makes 2-pt jump shot from 8 ft")]), GOOD)
    (data / "games" / f"{GOOD}.json").write_text(json.dumps(game), encoding="utf-8")
    return game


def test_plain_reparse_from_the_command_line_never_goes_online(data, tmp_path, monkeypatch):
    saved_game(data)
    monkeypatch.setattr(requests.Session, "get", lambda *a, **k: pytest.fail("went online"))
    monkeypatch.setattr(sys, "argv", ["update", "--no-fetch", "--reparse", "--cache", str(tmp_path / "empty")])
    with pytest.raises(SystemExit, match=GOOD):
        update.main()


def test_fetch_missing_needs_reparse(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["update", "--no-fetch", "--fetch-missing", "--cache", "cache"])
    with pytest.raises(SystemExit):
        update.main()


def test_build_warns_about_games_without_shots(data):
    game = saved_game(data)
    del game["shots"]
    (data / "games" / f"{GOOD}.json").write_text(json.dumps(game), encoding="utf-8")
    lines = []
    update.build(log=lines.append)
    assert any("1 games have no shot list" in line for line in lines)


def test_a_past_season_is_fetched_once_kept_apart_and_checked(data, monkeypatch):
    old, play_in = "202604120HHH", "202604150HHH"
    months = {fetch.schedule_path(2026, m): '<table id="schedule"><tbody></tbody></table>' for m in update.MONTHS[:7]}
    months[fetch.schedule_path(2026, "april")] = (
        '<table id="schedule"><tbody>'
        f'<tr><td><a href="/boxscores/{old}.html">Box Score</a></td><td data-stat="game_remarks"></td></tr>'
        f'<tr><td><a href="/boxscores/{play_in}.html">Box Score</a></td><td data-stat="game_remarks">Play-In Game</td></tr>'
        '</tbody></table>')
    page = pbp_page([(1, "11:00.0", "away", f"{player('aaaa01')} makes 2-pt jump shot from 8 ft")])
    fetcher = FakeFetcher({**months, fetch.pbp_path(old): page})
    failed = update.fetch_past_season(fetcher, 2026)
    assert (data / "games" / f"{old}.json").exists() and not (data / "games" / f"{play_in}.json").exists()
    assert len(failed) == 1 and "not at 82" in failed[0]  # one game is not a season
    assert update.load_games() == []  # this season's pages never see it
    before = fetcher.requests_made
    update.fetch_past_season(fetcher, 2026)
    assert fetcher.requests_made - before == 7  # the schedule again, no game page twice
    with pytest.raises(SystemExit):
        update.fetch_past_season(fetcher, update.SEASON_END_YEAR)
