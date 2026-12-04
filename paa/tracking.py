"""Read NBA.com tracking tables copied by hand (docs/nba-tracking-tables.md) into league numbers.

    python -m paa.tracking 2026-27    # data/tracking/raw/2026-27/*.txt -> data/tracking/2026-27.json

The pasted tables stay out of git (they're NBA.com's); only the league-level sums written here are committed.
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
# NBA.com shows 50 rows a page; a table of exactly 50 players is almost surely page 1 only.
PAGE_ROWS = 50
MIN_PLAYERS = 200


class PasteError(Exception):
    pass


def read_table(text, first_header, name):
    """The table that starts with `first_header`, as a list of dicts keyed by column name.

    A copied header cell can break over several lines ("Potential" / "AST"), so every line from the header
    to the first row is joined. Menus and other text copied with Ctrl+A, blank lines and repeated headers
    (one page pasted after another) are skipped."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    start = next((i for i, l in enumerate(lines) if l.split("\t")[0].strip() == first_header), None)
    if start is None:
        raise PasteError(f"{name}: no table found (no line starts with '{first_header}'). Copy the page again.")
    # The header ends where the first row starts; its line breaks are inside cells.
    first = next((j for j in range(start + 1, len(lines)) if _is_row(lines[j])), None)
    if first is None:
        raise PasteError(f"{name}: a header but no rows. Copy the page again.")
    header = [" ".join(c.split()) for c in " ".join(lines[start:first]).split("\t")]
    rows = []
    for line in lines[first:]:
        cells = [c.strip() for c in line.split("\t")]
        if len(cells) == len(header) and cells[0] != first_header and _is_row(line):
            rows.append(dict(zip(header, cells)))
    if not rows:
        raise PasteError(f"{name}: the rows don't have the header's {len(header)} columns. Copy the page again.")
    return header, rows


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


def _need(header, columns, name):
    missing = [c for c in columns if c not in header]
    if missing:
        raise PasteError(f"{name}: columns {missing} not found (found {header}). Is it the right page?")


def team_passing(text):
    name = "team-passing.txt"
    header, rows = read_table(text, "Team", name)
    _need(header, ["Team", "GP", "AST", "Potential AST"], name)
    teams = [r["Team"] for r in rows]
    if len(teams) != TEAMS or len(set(teams)) != TEAMS:
        raise PasteError(f"{name}: {len(set(teams))} different teams in {len(teams)} rows, expected {TEAMS}.")
    return {
        "teams": TEAMS,
        "team_games": sum(_int(r, "GP", name) for r in rows),
        "ast": sum(_int(r, "AST", name) for r in rows),
        "potential_ast": sum(_int(r, "Potential AST", name) for r in rows),
    }


def players(text, name):
    """{player: {"two": (made, attempts), "three": (made, attempts)}} from a catch & shoot or pull-up table."""
    header, rows = read_table(text, "PLAYER", name)
    _need(header, ["PLAYER", "TEAM", "FGM", "FGA", "3PM", "3PA"], name)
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
        if not (0 <= m3 <= fgm <= fga and 0 <= m3 <= a3 <= fga and fgm - m3 <= fga - a3):
            raise PasteError(f"{name}: impossible numbers for {r['PLAYER']} (FGM {fgm}, FGA {fga}, 3PM {m3}, 3PA {a3}).")
        out[r["PLAYER"]] = {"two": (fgm - m3, fga - a3), "three": (m3, a3)}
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


def build(folder, season, copied):
    def text(file):
        path = folder / file
        if not path.exists() or path.stat().st_size == 0:
            raise PasteError(f"{file}: missing or empty in {folder}. Copy that table (guide step 3).")
        return path.read_text(encoding="utf-8-sig")

    passing = team_passing(text("team-passing.txt"))
    catch = players(text("player-catch-shoot.txt"), "player-catch-shoot.txt")
    pull = players(text("player-pull-up.txt"), "player-pull-up.txt")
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
             f"  Players: {c['players']} catch & shoot, {u['players']} pull-up"]
    for kind in ("two", "three"):
        ratio = w[kind]["num"] / w[kind]["den"] if w[kind]["den"] else float("nan")
        lines.append(f"  {kind:5}: catch & shoot {pct(c[kind]['fgm'], c[kind]['fga'])} ({c[kind]['fga']} FGA),"
                     f" pull-up {pct(u[kind]['fgm'], u[kind]['fga'])} ({u[kind]['fga']} FGA);"
                     f" within player, pull-up / catch = {ratio:.3f}, f = {1 - ratio:.3f} ({w[kind]['players']} players)")
    return "\n".join(lines)


def copied_date(folder):
    """The day the newest paste was saved, so a late run doesn't move the date."""
    newest = max((f.stat().st_mtime for f in folder.glob("*.txt")), default=None)
    return date.fromtimestamp(newest).isoformat() if newest else date.today().isoformat()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("season", help="for example 2026-27")
    ap.add_argument("--raw", type=Path, default=RAW, help="folder holding one subfolder per season")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    folder = args.raw / args.season
    try:
        result = build(folder, args.season, copied_date(folder))
    except PasteError as e:
        print(f"Not saved. {e}", file=sys.stderr)
        return 1
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"{args.season}.json"
    path.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(summary(result))
    print(f"Saved {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
