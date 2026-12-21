"""Fetch the games played since the last run (NBA, then EuroLeague), then rebuild the page's data.

    python -m paa.update              # fetch what's new, then build site/data.json
    python -m paa.update --no-fetch   # build from data/ only
    python -m paa.update --no-fetch --reparse --cache cache   # parse saved games again, from cached pages
    python -m paa.update --no-fetch --reparse --fetch-missing --cache cache   # same, fetching pages not cached
    python -m paa.update --no-fetch --past-season 2026 --cache cache   # a finished season's regular season, once
"""

import argparse
import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

from . import euroleague, fetch, parse, stats
from .tracking import SEASON_GAMES

SEASON_END_YEAR = 2027
SEASON_LABEL = f"{SEASON_END_YEAR - 1}-{str(SEASON_END_YEAR)[2:]}"  # "2026-27"
MONTHS = ["october", "november", "december", "january", "february", "march", "april", "may", "june"]
MONTH_NUMBERS = [10, 11, 12, 1, 2, 3, 4, 5, 6]
TEAMS = 30
FIRST_PAST_SEASON = 2022  # 2021-22: the first 82-game season with an April play-in (see fetch_past_season)
STALE_TRACKING_DAYS = 45  # the tracking tables are copied by hand about monthly
# EuroLeague games score about 0.7 times the NBA's (40 minutes, slower), so its minimums are scaled down.
EURO_MIN_PTS_PER_TEAM_GAME = 4
EURO_MIN_NIGHT_PTS = 7

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SITE = ROOT / "site"


def months_to_check(today):
    """Every schedule page of the season so far (October through this month, at most nine),
    so a game that failed in an earlier month is still tried again."""
    first, last = (SEASON_END_YEAR - 1, 10), (SEASON_END_YEAR, 6)
    end = min((today.year, today.month), last)
    months = []
    year, month = first
    while (year, month) <= end:
        months.append(MONTHS[MONTH_NUMBERS.index(month)])
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return months


def write_json(path, value, **options):
    """Write to a temporary file, then rename, so a crash never leaves half a file."""
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, **options), encoding="utf-8")
    os.replace(temporary, path)


def load_games():
    """This season's saved games (an earlier season's files are left alone)."""
    return [json.loads(p.read_text(encoding="utf-8"))
            for p in sorted((DATA / "games").glob("*.json")) if this_season(p.stem)]


def season_label(end_year):
    return f"{end_year - 1}-{str(end_year)[2:]}"


def load_past_season(end_year, log=print):
    """A past season's regular-season games, from its list in data/seasons/; [] if it isn't saved.
    A listed game whose file is missing (it failed when the season was fetched) is left out, with a line."""
    listed = DATA / "seasons" / f"{end_year}.json"
    if not listed.exists():
        return []
    ids = json.loads(listed.read_text(encoding="utf-8"))["regular_season"]
    paths = [DATA / "games" / f"{gid}.json" for gid in ids]
    missing = [path.stem for path in paths if not path.exists()]
    if missing:
        log(f"{season_label(end_year)}: {len(missing)} listed games aren't saved, e.g. {missing[0]}: "
            f"run --past-season {end_year} again")
    return [json.loads(path.read_text(encoding="utf-8")) for path in paths if path.exists()]


def assist_split(games, log=print):
    """The passer's share of an assisted make per zone (stats.assist_shares), from this season and last
    season: their games and their NBA.com tracking copies (docs/nba-tracking-tables.md). For the page:
    the shares and where they came from, or None when a zone can't be worked out yet."""
    last = SEASON_END_YEAR - 1
    past = load_past_season(last, log)
    if not past:  # this season alone is too few games early on: the split waits for last season's
        log(f"no assist split: last season's games aren't saved (run --past-season {last})")
        return None
    seasons = {season_label(SEASON_END_YEAR): games, season_label(last): past}
    tracking = [json.loads(path.read_text(encoding="utf-8"))
                for path in (DATA / "tracking" / f"{label}.json" for label in seasons) if path.exists()]
    for copy in tracking:
        played = seasons.get(copy["season"])
        if not played:
            continue
        through = stats.game_date(max(g["id"] for g in played))
        if copy["season"] == season_label(last) and copy["copied"] < through:
            log(f"the {copy['season']} tracking copy is from {copy['copied']}, before its last game ({through}): "
                "copy it again (docs/nba-tracking-tables.md)")
        # Copied after the regular season. A season with a game never made up (a team at 81) would warn all
        # summer; paa/tracking.py assumes full seasons too (SEASON_GAMES).
        final = copy.get("passing", {}).get("fewest_games") == SEASON_GAMES
        if copy["season"] == season_label(SEASON_END_YEAR) and not final and date.fromisoformat(through) - date.fromisoformat(
                copy["copied"]) > timedelta(days=STALE_TRACKING_DAYS):
            log(f"the {copy['season']} tracking copy is from {copy['copied']}, more than {STALE_TRACKING_DAYS} days "
                f"before the latest game ({through}): time for this month's copy (docs/nba-tracking-tables.md)")
    shares = stats.assist_shares(list(seasons.values()), tracking)
    if shares is None:
        log("no assist split: a zone can't be worked out (is there an NBA.com tracking copy in data/tracking/?)")
        return None
    log("assist split, passer's share: " + ", ".join(f"{z} {v['f']:.3f}" for z, v in shares.items()))
    return {"zones": shares, "games": {label: len(g) for label, g in seasons.items() if g},
            "tracking_copied": {t["season"]: t["copied"] for t in tracking}}


def save_game(fetcher, gid):
    game = parse.game(fetcher.get(fetch.pbp_path(gid)), gid)
    if game["unparsed"]:
        print(f"{gid}: free throws without 'n of m': {game['unparsed']}")
    write_json(DATA / "games" / f"{gid}.json", game, indent=1, sort_keys=True, ensure_ascii=False)


def this_season(game_id):
    return f"{SEASON_END_YEAR - 1}1001" <= game_id[:8] < f"{SEASON_END_YEAR}1001"


def skippable(error):
    """A page that can't be parsed, or is missing (404), is one bad game: skip it and go on.
    Anything else (refused, rate limited, timing out, a server error) stops the run."""
    if isinstance(error, ValueError):
        return True
    response = getattr(error, "response", None)
    return response is not None and response.status_code == 404


def fetch_new(fetcher, max_games, log=print):
    """Fetch the games played since the last run. A game that fails is skipped and
    tried again next run; the others are still saved, and the run fails at the end."""
    games_dir = DATA / "games"
    games_dir.mkdir(parents=True, exist_ok=True)
    saved = {p.stem for p in games_dir.glob("*.json") if this_season(p.stem)}
    today = datetime.now(timezone.utc).date()
    played = []
    for month in months_to_check(today):
        played += parse.game_ids(fetcher.get(fetch.schedule_path(SEASON_END_YEAR, month), use_cache=False))
    missing = saved - set(played)
    if missing:
        # Every month is checked, so a working parser must list every saved game.
        raise RuntimeError(f"the schedule pages don't list {len(missing)} saved games, e.g. {min(missing)}: "
                           "has Basketball-Reference's layout changed?")
    new = [gid for gid in played if gid not in saved]
    log(f"{len(played)} games played so far, {len(new)} new")
    failed = []
    for gid in new[:max_games]:
        try:
            save_game(fetcher, gid)
        except Exception as error:  # noqa: BLE001 - one bad page mustn't block the rest
            if not skippable(error):
                raise
            failed.append(f"{gid}: {error}")
    if len(new) > max_games:
        log(f"stopped after {max_games} games; run again for the remaining {len(new) - max_games}")
    totals = parse.season_totals(fetcher.get(fetch.totals_path(SEASON_END_YEAR), use_cache=False))
    names = {pid: t["name"] for pid, t in totals.items()}
    write_json(DATA / "players.json", names, indent=1, sort_keys=True, ensure_ascii=False)
    write_json(DATA / "totals.json", totals, indent=1, sort_keys=True, ensure_ascii=False)
    return failed


def fetch_past_season(fetcher, end_year, log=print):
    """Fetch a finished season's regular-season games, once (with --cache, the cache keeps every page),
    for the averages that top up with last season (issue #21). Saved in data/games/ next to this
    season's, which is all load_games reads; the season's regular-season ids are listed in
    data/seasons/<end year>.json, since data/games/ also holds play-in and playoff games of a season
    that was this season's while it was played."""
    if end_year >= SEASON_END_YEAR:
        raise SystemExit(f"--past-season {end_year}: only a season before {SEASON_END_YEAR} is finished")
    if end_year < FIRST_PAST_SEASON:
        # Before 2021-22 there was no April play-in to end the regular season by (2020-21: 72 games and a
        # May play-in; earlier: none), so April playoff games would be listed as regular season.
        raise SystemExit(f"--past-season {end_year}: seasons before {season_label(FIRST_PAST_SEASON)} aren't supported")
    games = []
    for month in MONTHS[:7]:  # October to April; play-in and playoffs start in April
        # Never from the cache: a schedule page cached while the season was played misses its later games.
        games += parse.schedule_notes(fetcher.get(fetch.schedule_path(end_year, month), use_cache=False))
    ids = parse.regular_season(games)
    label = season_label(end_year)
    log(f"{label}: {len(ids)} regular-season games")
    games_dir = DATA / "games"
    games_dir.mkdir(parents=True, exist_ok=True)
    failed = []
    for gid in ids:
        if (games_dir / f"{gid}.json").exists():
            continue
        try:
            save_game(fetcher, gid)
        except Exception as error:  # noqa: BLE001 - one bad page mustn't block the rest
            if not skippable(error):
                raise
            failed.append(f"{gid}: {error}")
    (DATA / "seasons").mkdir(exist_ok=True)
    write_json(DATA / "seasons" / f"{end_year}.json", {"season": label, "regular_season": ids}, indent=1)
    return failed + check_past_season(end_year)


def check_past_season(end_year):
    """Every team of a past season has its full regular season saved, counted from the season's id list."""
    listed = DATA / "seasons" / f"{end_year}.json"
    if not listed.exists():
        return [f"{end_year}: no regular-season list yet; run --past-season {end_year} once"]
    ids = json.loads(listed.read_text(encoding="utf-8"))["regular_season"]
    played = {}
    for gid in ids:
        path = DATA / "games" / f"{gid}.json"
        if path.exists():
            game = json.loads(path.read_text(encoding="utf-8"))
            for team in (game["away"], game["home"]):
                played[team] = played.get(team, 0) + 1
    off = {team: n for team, n in played.items() if n != SEASON_GAMES}
    if off or len(played) != TEAMS:
        return [f"{end_year}: {len(played)} teams saved, not all {TEAMS} at {SEASON_GAMES} games: {off}"]
    return []


def reparse(cache_dir, log=print, fetcher=None):
    """Parse every saved game again, past seasons too (after a parser fix), from cached pages. Never online, unless given
    an online `fetcher` (the run's own, so its delay holds across everything it fetches): then a page
    not in the cache is fetched politely and cached, as for a new game."""
    fetch_missing = fetcher is not None
    fetcher = fetcher or fetch.Fetcher(cache_dir=cache_dir, offline=True)
    before = fetcher.requests_made
    failed = []
    paths = sorted((DATA / "games").glob("*.json"))
    for path in paths:
        try:
            save_game(fetcher, path.stem)
        except (ValueError, FileNotFoundError) as error:
            failed.append(f"{path.stem}: {error}")
        except Exception as error:  # noqa: BLE001 - a 404 is one bad game; a refusal stops the run
            if not skippable(error):
                raise
            failed.append(f"{path.stem}: {error}")
    if fetch_missing:
        log(f"fetched {fetcher.requests_made - before} pages that weren't cached")
    log(f"parsed {len(paths) - len(failed)} of {len(paths)} saved games again")
    return failed


def rounded(value):
    if isinstance(value, float):
        return round(value, 6)  # enough that the page rounds the true value, not a rounded one
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    if isinstance(value, list):
        return [rounded(v) for v in value]
    return value


def build(log=print):
    games = load_games()
    if not games:
        raise SystemExit("no games in data/: nothing to publish")
    without_shots = [g["id"] for g in games if "shots" not in g]
    if without_shots:
        log(f"{len(without_shots)} games have no shot list (parsed before shots were kept), e.g. {without_shots[0]}: "
            "run --reparse --fetch-missing --cache cache")
    without_turnovers = [g["id"] for g in games if any("tov" not in p for p in g["players"].values())]
    if without_turnovers:
        log(f"{len(without_turnovers)} games have no turnovers (parsed before they were read), e.g. "
            f"{without_turnovers[0]}: run --reparse --fetch-missing --cache cache")
    without_misses = [g["id"] for g in games if "misses" not in g]
    if without_misses:
        log(f"{len(without_misses)} games have no rebounds (parsed before they were read), e.g. "
            f"{without_misses[0]}: run --reparse --fetch-missing --cache cache. Offensive rebounds are left off until then")
    names_file, totals_file = DATA / "players.json", DATA / "totals.json"
    names = json.loads(names_file.read_text(encoding="utf-8")) if names_file.exists() else {}
    totals = json.loads(totals_file.read_text(encoding="utf-8")) if totals_file.exists() else {}
    rebounds = stats.offensive_rebounds(games, totals)
    if totals and not without_misses and rebounds is None:
        log("the saved season totals have no minutes (fetched before they were read): offensive rebounds are left off "
            "until the next fetch")
    without_steals = sum(any("stl" not in p for p in g["players"].values()) for g in games)
    if without_steals:
        log(f"{without_steals} games have no stealers (parsed before they were read): the steals check is off until "
            "they're parsed again (--reparse --fetch-missing --cache cache). The steals columns don't need them")
    thefts = stats.steals(games, totals)
    if totals and not without_misses and thefts is None:
        log("the saved season totals have no steals (fetched before they were read): steals are left off until the next fetch")
    assist = assist_split(games, log)
    league, season_rows = stats.season(games, names, shares=assist and assist["zones"], totals=totals)
    nights = stats.nights(games, names, shares=assist and assist["zones"])
    for night in nights.values():
        # A line is kept for either view: 10+ points, or 10+ counting his passes' credit (with assists).
        night["rows"] = [r for r in night["rows"] if r["qualified"] or r.get("qualified_ast")]
    problems = stats.check(games, totals) if totals else []
    if problems:
        log(f"{len(problems)} players differ from the official totals, first ones: {problems[:5]}")
    page = {
        "updated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "season": SEASON_LABEL,
        "games": len(games),
        "last_night": max(nights),
        "league_ppp": league,
        "steal_extra": stats.STEAL_EXTRA,
        "min_pts_per_team_game": stats.SEASON_MIN_PTS_PER_TEAM_GAME,
        "min_night_pts": stats.NIGHT_MIN_PTS,
        "players": season_rows,
        "teammates": stats.versus_teammates(games, names),
        "nights": nights,
        "check": {"players_checked": len(totals), "mismatches": problems},
        "assist": assist,
        "orb_per_chance": rebounds and rebounds[0],
        "stl_per_chance": thefts and thefts[0],
    }
    SITE.mkdir(exist_ok=True)
    write_json(SITE / "data.json", rounded(page), ensure_ascii=False, separators=(",", ":"))
    log(f"built site/data.json: {len(games)} games, league {league:.4f} points per play")
    return page


# EuroLeague: box scores only (see paa/euroleague.py), saved in data/euroleague/games/ and
# published as site/euroleague.json. Fetched after the NBA's, with the same fetcher and delay.

def euro_dir():
    return DATA / "euroleague" / "games"


def euro_season(game_id):
    return f"{SEASON_END_YEAR - 1}0701" <= game_id[:8] < f"{SEASON_END_YEAR}0701"


def save_euro_game(fetcher, gid):
    game = euroleague.game(fetcher.get(euroleague.box_path(gid)), gid)
    write_json(euro_dir() / f"{gid}.json", game, indent=1, sort_keys=True, ensure_ascii=False)


def fetch_euroleague(fetcher, max_games, log=print):
    """Like fetch_new: a game that fails is skipped and tried again next run."""
    euro_dir().mkdir(parents=True, exist_ok=True)
    saved = {p.stem for p in euro_dir().glob("*.json") if euro_season(p.stem)}
    played = euroleague.game_ids(fetcher.get(euroleague.schedule_path(SEASON_END_YEAR), use_cache=False))
    missing = saved - set(played)
    if missing:
        raise RuntimeError(f"the EuroLeague schedule doesn't list {len(missing)} saved games, e.g. {min(missing)}: "
                           "has Basketball-Reference's layout changed?")
    new = [gid for gid in played if gid not in saved]
    log(f"EuroLeague: {len(played)} games played so far, {len(new)} new")
    failed = []
    for gid in new[:max_games]:
        try:
            save_euro_game(fetcher, gid)
        except Exception as error:  # noqa: BLE001 - one bad page mustn't block the rest
            if not skippable(error):
                raise
            failed.append(f"{gid}: {error}")
    if len(new) > max_games:
        log(f"EuroLeague: stopped after {max_games} games; run again for the remaining {len(new) - max_games}")
    return failed


def reparse_euroleague(cache_dir, log=print):
    fetcher = fetch.Fetcher(cache_dir=cache_dir, offline=True)
    failed = []
    paths = [p for p in sorted(euro_dir().glob("*.json")) if euro_season(p.stem)]
    for path in paths:
        try:
            save_euro_game(fetcher, path.stem)
        except (ValueError, FileNotFoundError) as error:
            failed.append(f"{path.stem}: {error}")
    log(f"parsed {len(paths)} saved EuroLeague games again")
    return failed


def write_empty(name, log=print):
    """A league with no games yet this season (the EuroLeague starts weeks before the NBA):
    its page says "no games yet" instead of failing to load."""
    SITE.mkdir(exist_ok=True)
    write_json(SITE / name, {"updated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
                             "season": SEASON_LABEL, "games": 0, "league_ppp": None})
    log(f"no games yet: wrote an empty site/{name}")


def build_euroleague(log=print):
    """site/euroleague.json. Teams are saved by their Basketball-Reference slug and shown by name.
    Returns None, after writing an empty file, when no EuroLeague game is saved this season."""
    games = [json.loads(p.read_text(encoding="utf-8"))
             for p in sorted(euro_dir().glob("*.json")) if euro_season(p.stem)]
    if not games:
        write_empty("euroleague.json", log)
        return None
    names = {slug: name for g in games for slug, name in g["teams"].items()}
    league, season_rows = stats.season(games, min_pts=EURO_MIN_PTS_PER_TEAM_GAME)
    nights = stats.nights(games, min_pts=EURO_MIN_NIGHT_PTS)
    for night in nights.values():
        night["rows"] = [r for r in night["rows"] if r["qualified"]]
    teammates = stats.versus_teammates(games, min_pts=EURO_MIN_PTS_PER_TEAM_GAME)
    for row in season_rows + teammates + [r for n in nights.values() for r in n["rows"]]:
        row["team"] = names.get(row["team"], row["team"])
        if "opp" in row:
            row["opp"] = names.get(row["opp"], row["opp"])
    page = {
        "updated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "season": SEASON_LABEL,
        "games": len(games),
        "last_night": max(nights),
        "league_ppp": league,
        "steal_extra": 0,
        "min_pts_per_team_game": EURO_MIN_PTS_PER_TEAM_GAME,
        "min_night_pts": EURO_MIN_NIGHT_PTS,
        "trips_per_fta": euroleague.TRIPS_PER_FTA,
        "players": season_rows,
        "teammates": teammates,
        "nights": nights,
        # Team box scores Basketball-Reference left players out of, and the points they lost.
        "check": {"players_checked": 0, "mismatches": [], "team_games": 2 * len(games),
                  "incomplete": sum(len(g["missing"]) for g in games),
                  "missing_pts": sum(m["pts"] for g in games for m in g["missing"].values())},
    }
    SITE.mkdir(exist_ok=True)
    write_json(SITE / "euroleague.json", rounded(page), ensure_ascii=False, separators=(",", ":"))
    log(f"built site/euroleague.json: {len(games)} games, league {league:.4f} points per play")
    return page


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--no-fetch", action="store_true", help="build from data/ only")
    parser.add_argument("--max-games", type=int, default=400, help="new games to fetch in one run")
    parser.add_argument("--reparse", action="store_true", help="parse every saved game again")
    parser.add_argument("--fetch-missing", action="store_true",
                        help="with --reparse: fetch the pages that aren't cached (politely) instead of skipping them")
    parser.add_argument("--past-season", type=int, metavar="END_YEAR",
                        help="fetch a finished season's regular-season games once (2026 for 2025-26)")
    parser.add_argument("--cache", help="folder that keeps fetched pages between runs")
    args = parser.parse_args()
    if args.reparse and not args.cache:
        parser.error("--reparse needs --cache: it reads the pages there (and with --fetch-missing, keeps new ones)")
    if args.fetch_missing and not args.reparse:
        parser.error("--fetch-missing only works with --reparse")
    fetcher = fetch.Fetcher(cache_dir=args.cache)
    failed = []
    if args.past_season:
        failed += fetch_past_season(fetcher, args.past_season)
    if args.reparse:
        failed += reparse(args.cache, fetcher=fetcher if args.fetch_missing else None)
        failed += reparse_euroleague(args.cache)
    if not args.no_fetch:
        failed += fetch_both(fetcher, args.max_games)
    if fetcher.requests_made:
        print(f"{fetcher.requests_made} requests to Basketball-Reference")
    build_both()
    if failed:
        raise SystemExit(f"{len(failed)} problems (a game that failed is tried again next run): {failed}")


def site_refused(error):
    """Basketball-Reference refusing, rate limiting or not answering: stop asking it anything,
    for either league. A missing page (404) or a layout change is one league's problem."""
    if isinstance(error, requests.RequestException):
        response = getattr(error, "response", None)
        return response is None or response.status_code != 404
    return isinstance(error, fetch.RateLimited)


def fetch_both(fetcher, max_games, log=print):
    """Each league's fetch on its own: one failing (a layout change, the NBA's pages not up yet
    when the EuroLeague has started) doesn't stop the other. The failures fail the run at the end."""
    failed = []
    for name, fetch_league in (("NBA", fetch_new), ("EuroLeague", fetch_euroleague)):
        try:
            failed += fetch_league(fetcher, max_games, log=log)
        except Exception as error:  # noqa: BLE001 - the other league still runs, the run still fails
            if site_refused(error):
                raise
            log(f"{name}: {error}")
            failed.append(f"{name}: {error}")
    return failed


def build_both(log=print):
    """Both leagues' page data. A league with no games this season gets an empty file; with
    neither, there's nothing to publish. Any other error fails the build, so the page that's
    live stays up for both leagues until it's fixed."""
    try:
        nba = build(log=log)
    except SystemExit:  # no NBA games this season (yet)
        write_empty("data.json", log)
        nba = None
    euro = build_euroleague(log=log)
    if nba is None and euro is None:
        raise SystemExit("no games in data/ for either league: nothing to publish")


if __name__ == "__main__":
    main()
