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
        self.fresh = set()  # paths asked for with use_cache=False

    def get(self, path, use_cache=True):
        self.requests_made += 1
        if not use_cache:
            self.fresh.add(path)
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
    assert page["league_ppp"] == 1 and page["last_night"] == "2026-11-01"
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


def test_build_warns_about_games_without_turnovers(data):
    game = saved_game(data)
    for p in game["players"].values():
        del p["tov"]
    (data / "games" / f"{GOOD}.json").write_text(json.dumps(game), encoding="utf-8")
    lines = []
    update.build(log=lines.append)
    assert any("1 games have no turnovers" in line for line in lines)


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
    assert len(failed) == 1 and "at 82 games" in failed[0]  # one game is not a season
    assert json.loads((data / "seasons" / "2026.json").read_text())["regular_season"] == [old]
    assert update.load_games() == []  # this season's pages never see it
    before = fetcher.requests_made
    update.fetch_past_season(fetcher, 2026)
    assert fetcher.requests_made - before == 7  # the schedule again, no game page twice
    assert set(months) <= fetcher.fresh  # schedule pages never from the cache: one cached mid-season is short
    with pytest.raises(SystemExit):
        update.fetch_past_season(fetcher, update.SEASON_END_YEAR)


def test_a_past_season_needs_every_team_at_82_games_of_its_own(data):
    games = data / "games"
    games.mkdir(parents=True)
    teams = [f"T{i:02}" for i in range(30)]
    ids = []
    for day in range(82):  # circle method: every team plays once a day
        ring = teams[:1] + (teams[1:] * 2)[day % 29:day % 29 + 29]
        for k in range(15):
            gid = f"2025{day:04}{k}{ring[k]}"
            ids.append(gid)
            (games / f"{gid}.json").write_text(json.dumps({"away": ring[k], "home": ring[29 - k]}))
    (data / "seasons").mkdir()
    (data / "seasons" / "2026.json").write_text(json.dumps({"season": "2025-26", "regular_season": ids}))
    (games / f"{GOOD}.json").write_text(json.dumps({"away": "T00", "home": "T01"}))  # this season's: not counted
    assert update.check_past_season(2026) == []
    (games / "202512160T00.json").write_text(json.dumps({"away": "T00", "home": "T01"}))
    assert update.check_past_season(2026) == []  # not in the season's list: not counted
    (data / "seasons" / "2026.json").write_text(json.dumps({"season": "2025-26", "regular_season": ids + ["202512160T00"]}))
    assert "83" in update.check_past_season(2026)[0]  # a Cup final left in
    (data / "seasons" / "2026.json").write_text(json.dumps({"season": "2025-26", "regular_season": ids}))
    (games / f"{ids[0]}.json").unlink()
    assert "2 teams" not in (problem := update.check_past_season(2026)[0]) and "81" in problem
    for path in games.glob("2025*.json"):  # a team with no games saved at all
        if "T29" in path.read_text():
            path.unlink()
    assert "29 teams" in update.check_past_season(2026)[0]
    (data / "seasons" / "2026.json").write_text(json.dumps({"season": "2025-26", "regular_season": []}))
    assert "0 teams" in update.check_past_season(2026)[0]  # no team off 82 is not a season either
    (data / "seasons" / "2026.json").unlink()
    assert "run --past-season 2026" in update.check_past_season(2026)[0]


def test_reparse_parses_past_seasons_too(data, tmp_path):
    past = "202601100HHH"
    page = pbp_page([(1, "11:00.0", "away", f"{player('aaaa01')} makes 2-pt jump shot from 8 ft")])
    (data / "games").mkdir(parents=True)
    update.save_game(FakeFetcher({fetch.pbp_path(past): page}), past)
    game = json.loads((data / "games" / f"{past}.json").read_text())
    del game["shots"]
    (data / "games" / f"{past}.json").write_text(json.dumps(game))
    lines = []
    update.reparse(tmp_path / "cache", log=lines.append, fetcher=FakeFetcher({fetch.pbp_path(past): page}))
    assert "shots" in json.loads((data / "games" / f"{past}.json").read_text())
    assert lines[-1] == "parsed 1 of 1 saved games again"
    (data / "games" / f"{GOOD}.json").write_text("{}")  # its page is missing: a 404
    failed = update.reparse(tmp_path / "cache", log=lines.append,
                            fetcher=FakeFetcher({fetch.pbp_path(past): page, fetch.pbp_path(GOOD): 404}))
    assert len(failed) == 1 and lines[-1] == "parsed 1 of 2 saved games again"


def test_the_assist_split_uses_this_season_and_last_and_both_tracking_copies(data, monkeypatch):
    game = saved_game(data)
    past = dict(game, id="202601100HHH")
    (data / "games" / "202601100HHH.json").write_text(json.dumps(past))
    (data / "games" / "202504200HHH.json").write_text(json.dumps(dict(game, id="202504200HHH")))  # not listed: playoffs
    (data / "seasons").mkdir()
    (data / "seasons" / "2026.json").write_text(json.dumps({"season": "2025-26", "regular_season": ["202601100HHH"]}))
    lines = []
    page = update.build(log=lines.append)
    assert page["assist"] is None and "paa_ast" not in page["players"][0]  # no tracking copy yet
    assert any("no assist split" in line for line in lines)
    (data / "tracking").mkdir()
    for season, copied in (("2026-27", "2026-12-04"), ("2025-26", "2026-12-01"), ("2024-25", "2026-12-01")):
        (data / "tracking" / f"{season}.json").write_text(json.dumps({"season": season, "copied": copied}))
    seen = {}
    zones = {z: {"f": 0.1} for z in ("rim", "short", "long", "three")}
    monkeypatch.setattr(update.stats, "assist_shares", lambda seasons, tracking: seen.update(
        seasons=[[g["id"] for g in s] for s in seasons], tracking=[t["season"] for t in tracking]) or zones)
    page = update.build(log=lines.append)
    assert seen == {"seasons": [[GOOD], ["202601100HHH"]], "tracking": ["2026-27", "2025-26"]}
    assert page["assist"] == {"zones": zones, "games": {"2026-27": 1, "2025-26": 1},
                              "tracking_copied": {"2026-27": "2026-12-04", "2025-26": "2026-12-01"}}
    assert "paa_ast" in page["players"][0]


def test_the_assist_split_waits_for_last_season_and_skips_its_missing_games(data, monkeypatch):
    game = saved_game(data)
    lines = []
    assert update.assist_split([game], lines.append) is None
    assert "run --past-season 2026" in lines[-1]
    (data / "games" / "202601100HHH.json").write_text(json.dumps(dict(game, id="202601100HHH")))
    (data / "seasons").mkdir()
    (data / "seasons" / "2026.json").write_text(json.dumps(
        {"season": "2025-26", "regular_season": ["202601100HHH", "202601110HHH"]}))  # the second failed
    seen = {}
    monkeypatch.setattr(update.stats, "assist_shares", lambda seasons, tracking: seen.update(n=[len(s) for s in seasons]))
    update.assist_split([game], lines.append)
    assert seen["n"] == [1, 1] and any("1 listed games aren't saved, e.g. 202601110HHH" in line for line in lines)


def test_old_tracking_copies_are_flagged(data, monkeypatch):
    game = saved_game(data)  # 2026-11-01
    (data / "games" / "202604120HHH.json").write_text(json.dumps(dict(game, id="202604120HHH")))
    (data / "seasons").mkdir()
    (data / "seasons" / "2026.json").write_text(json.dumps({"season": "2025-26", "regular_season": ["202604120HHH"]}))
    (data / "tracking").mkdir()
    monkeypatch.setattr(update.stats, "assist_shares", lambda seasons, tracking: None)

    def flagged(this_copied, last_copied):
        (data / "tracking" / "2026-27.json").write_text(json.dumps({"season": "2026-27", "copied": this_copied}))
        (data / "tracking" / "2025-26.json").write_text(json.dumps({"season": "2025-26", "copied": last_copied}))
        lines = []
        update.assist_split([game], lines.append)
        return [line.split(" tracking copy")[0] for line in lines if line.startswith("the ")]
    assert flagged("2026-11-01", "2026-04-12") == []
    assert flagged("2026-09-17", "2026-04-12") == []  # 45 days
    assert flagged("2026-09-16", "2026-03-01") == ["the 2026-27", "the 2025-26"]  # 46 days; copied mid-season
    for fewest, warned in ((19, True), (82, False)):  # a mid-season copy warns; the final one doesn't
        (data / "tracking" / "2026-27.json").write_text(json.dumps(
            {"season": "2026-27", "copied": "2027-04-20", "passing": {"fewest_games": fewest}}))
        lines = []
        update.assist_split([dict(game, id="202706150HHH")], lines.append)  # the Finals, two months on
        assert any(line.startswith("the 2026-27") for line in lines) == warned
    lines = []
    update.assist_split([], lines.append)  # no games of this season yet, a copy already there: no crash


def test_build_keeps_a_game_line_for_the_with_assists_view(data, monkeypatch):
    # Issue #28: a 6-point game whose passes bring it to 10 is kept (for the with-assists view only),
    # a 6-point game without them isn't.
    game = saved_game(data)
    p = lambda team, pts, att: dict(parse.new_player(), team=team, pts=pts, att=att, fga=att, name="")
    game["players"] = {"pass": p("AAA", 6, 4), "shoot": p("AAA", 30, 10), "quiet": p("HHH", 6, 4)}
    game["shots"] = ["shoot|3|1|25|jump shot|pass"] * 10
    (data / "games" / f"{GOOD}.json").write_text(json.dumps(game), encoding="utf-8")
    zones = {z: {"f": 0.2} for z in ("rim", "short", "long", "three")}
    monkeypatch.setattr(update, "assist_split", lambda games, log=print: {"zones": zones})
    page = update.build(log=lambda *_: None)
    rows = {r["id"]: r for r in page["nights"]["2026-11-01"]["rows"]}
    assert set(rows) == {"pass", "shoot"}
    assert (rows["pass"]["qualified"], rows["pass"]["qualified_ast"]) == (False, True)
    assert rows["pass"]["paa_ast"] == pytest.approx(rows["pass"]["paa"] + 6)


def test_a_past_season_before_the_play_in_era_is_refused(data):
    # Issue #31: without an April play-in, the regular season can't be told apart from the playoffs.
    with pytest.raises(SystemExit, match="aren't supported"):
        update.fetch_past_season(object(), 2021, log=lambda *_: None)
