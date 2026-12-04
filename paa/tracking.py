"""Read NBA.com tracking tables copied by hand (docs/nba-tracking-tables.md) into league numbers.

    python -m paa.tracking 2026-27    # data/tracking/raw/2026-27/*.txt -> data/tracking/2026-27.json

The pasted tables stay out of git (they're NBA.com's); only the league-level sums written here are committed.
A wrong copy (another page, another season, a missing page, a stale file) is refused, never saved.
"""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "tracking" / "raw"
OUT = ROOT / "data" / "tracking"

TEAMS = 30
SEASON_GAMES = 82
# NBA.com shows 50 rows a page; a table of exactly 50 players is almost surely page 1 only.
PAGE_ROWS = 50
MIN_PLAYERS = 200
# The three tables are copied in one sitting; files further apart than this mean one wasn't copied again.
MAX_DAYS_APART = 3
# NBA.com can be a day or two ahead of the saved games, or a little short of their players.
GAMES_AHEAD = 2
PLAYER_SHARE = 0.95

# The full header of each table, so a table pasted into the wrong file is refused.
# Pull-up has W and L; catch & shoot doesn't.
HEADERS = {
    "team-passing.txt": ["Team", "GP", "W", "L", "MIN", "Passes Made", "Passes Received", "AST", "Secondary AST",
                         "Potential AST", "AST PTS Created", "AST Adj", "AST To Pass%", "AST To Pass% Adj"],
    "player-catch-shoot.txt": ["PLAYER", "TEAM", "GP", "MIN", "PTS", "FGM", "FGA", "FG%", "3PM", "3PA", "3P%", "eFG%"],
    "player-pull-up.txt": ["PLAYER", "TEAM", "GP", "W", "L", "MIN", "PTS", "FGM", "FGA", "FG%", "3PM", "3PA", "3P%",
                           "eFG%"],
}


class PasteError(Exception):
    pass


def read_table(text, name):
    """The table in `text`, as a list of dicts keyed by column name; its header must be HEADERS[name].

    A copied header cell can break over several lines ("Potential" / "AST"), so every line from the header
    to the first row is joined. Menus and other text copied with Ctrl+A, blank lines and repeated headers
    (one page pasted after another) are skipped."""
    expected = HEADERS[name]
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    # A header line starts with the first column's name and has more columns after it (a lone "Team"
    # is a filter label, not the header).
    starts = [i for i, l in enumerate(lines) if "\t" in l and l.split("\t")[0].strip() == expected[0]]
    if not starts:
        raise PasteError(f"{name}: no table found (no line starts with '{expected[0]}'). Copy the page again.")
    first = next((j for j in range(starts[0] + 1, len(lines)) if _is_row(lines[j])), None)
    if first is None:
        raise PasteError(f"{name}: a header but no rows. Copy the page again.")
    start = max(i for i in starts if i < first)
    header = [" ".join(c.split()) for c in " ".join(lines[start:first]).split("\t")]
    if header != expected:
        raise PasteError(f"{name}: the columns are {header}, expected {expected}. Is it the right page? "
                         "(If NBA.com changed its columns, update HEADERS in paa/tracking.py.)")
    rows = []
    for line in lines[first:]:
        cells = [c.strip() for c in line.split("\t")]
        if len(cells) == len(header) and _is_row(line):
            rows.append(dict(zip(header, cells)))
    return rows


def _is_row(line):
    """A table row: a name, then at least three numbers."""
    cells = [c.strip() for c in line.split("\t")]
    return cells[0] != "" and sum(_number(c) is not None for c in cells[1:]) >= 3


def _number(cell):
    try:
        return float(cell.replace(",", ""))
    except ValueError:
        return None


def _int(row, column, name):
    # NBA.com shows "-" instead of 0 for a player with no attempts of that kind.
    cell = row.get(column, "")
    value = 0 if cell == "-" else _number(cell)
    if value is None or value != int(value):
        raise PasteError(f"{name}: '{column}' isn't a whole number for {row.get('PLAYER') or row.get('Team')}.")
    return int(value)


def team_passing(text):
    name = "team-passing.txt"
    rows = read_table(text, name)
    teams = [r["Team"] for r in rows]
    if len(teams) != TEAMS or len(set(teams)) != TEAMS:
        raise PasteError(f"{name}: {len(set(teams))} different teams in {len(teams)} rows, expected {TEAMS}.")
    games = [_int(r, "GP", name) for r in rows]
    return {
        "teams": TEAMS,
        "team_games": sum(games),
        "most_games": max(games),
        "fewest_games": min(games),
        "ast": sum(_int(r, "AST", name) for r in rows),
        "potential_ast": sum(_int(r, "Potential AST", name) for r in rows),
    }


def players(text, name):
    """{player: {"gp": games, "two": (made, attempts), "three": (made, attempts)}} from a player table."""
    rows = read_table(text, name)
    if len(rows) == PAGE_ROWS:
        raise PasteError(f"{name}: exactly {PAGE_ROWS} players, so probably only page 1. "
                         "Set the page selector below the table to All and copy again.")
    if len(rows) < MIN_PLAYERS:
        raise PasteError(f"{name}: only {len(rows)} players. Set the page selector to All and copy again.")
    out = {}
    for r in rows:
        if r["PLAYER"] in out:
            raise PasteError(f"{name}: {r['PLAYER']} appears twice. Was a page pasted twice?")
        fgm, fga, m3, a3 = (_int(r, c, name) for c in ("FGM", "FGA", "3PM", "3PA"))
        if not (0 <= m3 <= fgm <= fga and m3 <= a3 <= fga and fgm - m3 <= fga - a3):
            raise PasteError(f"{name}: impossible numbers for {r['PLAYER']} (FGM {fgm}, FGA {fga}, 3PM {m3}, 3PA {a3}).")
        out[r["PLAYER"]] = {"gp": _int(r, "GP", name), "two": (fgm - m3, fga - a3), "three": (m3, a3)}
    return out


def within_player(catch, pull):
    """Pull-up FG% over catch-and-shoot FG%, comparing each player only with himself (Mantel-Haenszel).

    Each player who took both kinds of shot is one stratum. With c and u his catch-and-shoot and pull-up
    attempts, n = c + u, the ratio is sum(pull-up makes x c / n) / sum(catch makes x u / n). The sums are
    kept, not the ratio, so seasons pool by adding them."""
    out = {}
    for kind in ("two", "three"):
        num = den = 0.0
        used = 0
        for player, c in catch.items():
            u = pull.get(player)
            if u is None:
                continue
            (cm, ca), (um, ua) = c[kind], u[kind]
            if ca == 0 or ua == 0:
                continue
            n = ca + ua
            num += um * ca / n
            den += cm * ua / n
            used += 1
        out[kind] = {"num": round(num, 6), "den": round(den, 6), "players": used}
    return out


def totals(table):
    return {kind: {"fgm": sum(p[kind][0] for p in table.values()), "fga": sum(p[kind][1] for p in table.values())}
            for kind in ("two", "three")}


def check_tables(passing, catch, pull):
    """The two player tables must be the same season's catch & shoot and pull-up, copied together."""
    if set(catch) != set(pull):
        only = len(set(catch) ^ set(pull))
        raise PasteError(f"catch & shoot and pull-up list different players ({only} in only one of them). "
                         "Copy both again, from the same season (a game may have finished between the two copies).")
    c, u = totals(catch), totals(pull)
    share = {name: t["three"]["fga"] / max(1, t["two"]["fga"] + t["three"]["fga"]) for name, t in (("c", c), ("u", u))}
    if share["c"] <= share["u"]:
        raise PasteError("the catch & shoot table has fewer threes than the pull-up one: "
                         "were the two tables pasted into each other's files?")
    most = max(p["gp"] for p in catch.values())
    if not passing["most_games"] - 3 <= most <= passing["most_games"] + 4:
        raise PasteError(f"the player tables' most games played ({most}) doesn't fit the team table's "
                         f"({passing['most_games']}): are they from the same season?")


def check_season(season, current, passing, catch, games=(), previous=None):
    """Refuse another season's tables, or a copy older or smaller than the one already saved."""
    if season > current:
        raise PasteError(f"{season} is after the season the app follows ({current}): update SEASON_LABEL first.")
    if season < current:
        if passing["fewest_games"] != SEASON_GAMES or passing["most_games"] != SEASON_GAMES:
            raise PasteError(f"{season} is finished, so every team should have {SEASON_GAMES} games; these have "
                             f"{passing['fewest_games']}–{passing['most_games']}. Is it the right season? (For a season "
                             "shorter than 82 games, a lockout say, change SEASON_GAMES in paa/tracking.py.)")
    else:
        played = {}
        names = set()
        for g in games:
            for team in (g["away"], g["home"]):
                played[team] = played.get(team, 0) + 1
            names |= set(g["players"])
        saved_most = max(played.values(), default=0)
        if saved_most == 0:
            raise PasteError(f"no {season} games are saved in data/games yet. Run git pull; if they're still missing, "
                             "check the daily update is on for this season (README, Running it).")
        if passing["most_games"] > saved_most + GAMES_AHEAD:
            raise PasteError(f"a team has {passing['most_games']} games in the table but at most {saved_most} "
                             f"in data/games: is it {season}?")
        if len(catch) < PLAYER_SHARE * len(names):
            raise PasteError(f"{len(catch)} players in the tables but {len(names)} in data/games: "
                             "is a page missing? Set the page selector to All and copy again.")
    if previous:
        if passing["team_games"] < previous["passing"]["team_games"]:
            raise PasteError(f"fewer team games ({passing['team_games']}) than the copy saved on "
                             f"{previous['copied']} ({previous['passing']['team_games']}): an old table?")
        if len(catch) < previous["catch_shoot"]["players"]:
            raise PasteError(f"fewer players ({len(catch)}) than the copy saved on {previous['copied']} "
                             f"({previous['catch_shoot']['players']}): is a page missing?")


def read_paste(path):
    """A pasted file's text. Notepad saves UTF-8 by default; UTF-16 (one of its *Save as* options) is read too."""
    if not path.exists() or path.stat().st_size == 0:
        raise PasteError(f"{path.name}: missing or empty in {path.parent}. Copy that table (guide step 3).")
    data = path.read_bytes()
    try:
        if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
            return data.decode("utf-16")
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise PasteError(f"{path.name}: not saved as UTF-8. Open it, choose Save as, set Encoding to UTF-8, and save.")


def copied_date(folder):
    """The day the tables were copied (the newest file), refusing a set where one file is much older."""
    times = [(folder / name).stat().st_mtime for name in HEADERS]
    if max(times) - min(times) > MAX_DAYS_APART * 86400:
        oldest = min(HEADERS, key=lambda name: (folder / name).stat().st_mtime)
        raise PasteError(f"{oldest} is more than {MAX_DAYS_APART} days older than the others: copy it again.")
    return date.fromtimestamp(max(times)).isoformat()


def build(folder, season, current, games=(), previous=None):
    texts = {name: read_paste(folder / name) for name in HEADERS}
    copied = copied_date(folder)
    passing = team_passing(texts["team-passing.txt"])
    catch = players(texts["player-catch-shoot.txt"], "player-catch-shoot.txt")
    pull = players(texts["player-pull-up.txt"], "player-pull-up.txt")
    check_tables(passing, catch, pull)
    check_season(season, current, passing, catch, games, previous)
    return {
        "season": season,
        "copied": copied,
        "source": "NBA.com stats (tracking), copied by hand; see docs/nba-tracking-tables.md",
        "passing": passing,
        "catch_shoot": {"players": len(catch), **totals(catch)},
        "pull_up": {"players": len(pull), **totals(pull)},
        "within_player": within_player(catch, pull),
    }


def summary(result):
    def pct(m, a):
        return f"{m / a:.3f}" if a else "-"
    p, c, u, w = result["passing"], result["catch_shoot"], result["pull_up"], result["within_player"]
    lines = [f"{result['season']}, copied {result['copied']}",
             f"  Assisted FG% (assists / potential assists): {pct(p['ast'], p['potential_ast'])}"
             f" ({p['ast']} / {p['potential_ast']}, {p['team_games']} team games)",
             f"  Players: {c['players']}"]
    for kind in ("two", "three"):
        ratio = w[kind]["num"] / w[kind]["den"] if w[kind]["den"] else float("nan")
        lines.append(f"  {kind:5}: catch & shoot {pct(c[kind]['fgm'], c[kind]['fga'])} ({c[kind]['fga']} FGA),"
                     f" pull-up {pct(u[kind]['fgm'], u[kind]['fga'])} ({u[kind]['fga']} FGA);"
                     f" within player, pull-up / catch = {ratio:.3f}, f = {1 - ratio:.3f} ({w[kind]['players']} players)")
    return "\n".join(lines)


def main(argv=None):
    from . import update

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("season", help="for example 2026-27")
    ap.add_argument("--raw", type=Path, default=RAW, help="folder holding one subfolder per season")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    path = args.out / f"{args.season}.json"
    previous = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    games = update.load_games() if args.season == update.SEASON_LABEL else ()
    try:
        result = build(args.raw / args.season, args.season, update.SEASON_LABEL, games, previous)
    except PasteError as e:
        print(f"Not saved. {e}", file=sys.stderr)
        return 1
    args.out.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(summary(result))
    print(f"Saved {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
