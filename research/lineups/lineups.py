"""Who's on the floor for every play (#54), for #52: rebuilt from the play-by-play's substitutions,
with each quarter's starters from the box score's quarter tables, and checked against their minutes.

A player with minutes in a quarter (or overtime) who has no substitution row there started it, and so
did a player whose first substitution row there takes him out (with 0 seconds if that was at the
quarter's first second). Each "X enters the game for Y" row then swaps one player.

python -m research.lineups.lineups   (the check over every cached game; writes out/check.json)
"""

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).parent / "out"
PLAYER_HREF = re.compile(r"^/players/\w/(\w+)\.html$")
TEAM_HREF = re.compile(r"^/teams/([A-Z]{3})/\d{4}\.html$")
TABLE = re.compile(r'<table[^>]*id="box-([A-Z]{3})-(q[1-4]|ot\d+)-basic"(.*?)</table>', re.S)
ROW_PLAYER = re.compile(r'data-append-csv="([^"]+)"')
ROW_SECONDS = re.compile(r'data-stat="mp"[^>]*csk="(\d+)"')
SUB = "enters the game for"
TOLERANCE = 30  # seconds per player and quarter, fixed in #54 before the run
SHARE = 0.99  # of player-quarters within the tolerance


def period_length(period):
    return 720 if period <= 4 else 300


def _seconds(clock):
    minutes, seconds = clock.split(":")
    return int(minutes) * 60 + float(seconds)


def quarter_minutes(box_html):
    """{(team, period): {player: seconds}} from the box score's quarter and overtime tables (periods 5+
    are overtimes). Players who didn't play that quarter are left out."""
    out = {}
    for team, part, body in TABLE.findall(box_html):
        period = int(part[1]) if part.startswith("q") else 4 + int(part[2:])
        seconds = {}
        for row in body.split("<tr")[1:]:
            pid, mp = ROW_PLAYER.search(row), ROW_SECONDS.search(row)
            if pid and mp and int(mp.group(1)) > 0:
                seconds[pid.group(1)] = int(mp.group(1))
        out[(team, period)] = seconds
    return out


def page_rows(pbp_html):
    """(away, home) and the play-by-play's rows in page order: (period, seconds left, team, text, players
    named in it, in order)."""
    soup = BeautifulSoup(pbp_html, "html.parser")
    teams = []
    for link in (soup.select_one("div.scorebox") or soup).select("a[href]"):
        match = TEAM_HREF.match(link["href"])
        if match and match.group(1) not in teams:
            teams.append(match.group(1))
        if len(teams) == 2:
            break
    away, home = teams
    rows, period, top = [], 0, 0
    for row in soup.find("table", id="pbp").find_all("tr"):
        if "thead" in (row.get("class") or []):
            # A period's header row has its number in its id (q1... q5 for the first overtime). Some
            # pages reopen a finished period for a late row (#55), so it's read, not counted.
            if (row.get("id") or "").startswith("q"):
                period = int(row["id"][1:])
                top = max(top, period)
            continue
        cells = row.find_all("td")
        if len(cells) != 6:
            continue
        left = _seconds(cells[0].get_text(strip=True))
        # In a reopened period only its end (0:00) is late; anything else belongs to the current one.
        here = period if period == top or left == 0 else top
        for index, team in ((1, away), (5, home)):
            text = cells[index].get_text(" ", strip=True)
            if text:
                ids = [PLAYER_HREF.match(a["href"]).group(1) for a in cells[index].find_all("a", href=PLAYER_HREF)]
                rows.append((here, left, team, text, ids))
    return (away, home), rows


def rebuild(pbp_html, box_html):
    """Each team's five through the game: (teams, rows, stints, problems).

    rows: the page's rows, each with the lineups on the floor when it happened ({team: frozenset}).
    stints: (period, seconds left at the start, at the end, {team: frozenset}) between substitutions.
    problems: starters that aren't five, and substitutions that bring in a player already on the floor
    or take out one who isn't."""
    (away, home), page = page_rows(pbp_html)
    minutes = quarter_minutes(box_html)
    rows, stints, problems = [], [], []
    for period in sorted({p for p, *_ in page}):
        these = [r for r in page if r[0] == period]
        floor = {}
        for team in (away, home):
            first = {}  # his first substitution row this period: ("in" or "out", seconds left)
            for _, left, t, text, ids in these:
                if t == team and SUB in text and len(ids) >= 2:
                    first.setdefault(ids[0], ("in", left))
                    first.setdefault(ids[1], ("out", left))
            # A player taken out at the quarter's first second (before play) started it with 0 seconds.
            played = minutes.get((team, period), {})
            opening = ("out", period_length(period))
            floor[team] = frozenset(p for p in set(played) | set(first)
                                    if (p in played and first.get(p, ("out",))[0] == "out") or first.get(p) == opening)
            if len(floor[team]) != 5:
                problems.append({"period": period, "team": team, "problem": "starters", "players": sorted(floor[team])})
        start = period_length(period)
        for row in these:
            _, left, team, text, ids = row
            if SUB in text and len(ids) >= 2:
                if left < start:
                    stints.append((period, start, left, dict(floor)))
                    start = left
                incoming, outgoing = ids[0], ids[1]
                if outgoing not in floor[team] or incoming in floor[team]:
                    problems.append({"period": period, "left": left, "team": team, "problem": "substitution", "text": text})
                floor[team] = (floor[team] - {outgoing}) | {incoming}
            rows.append((*row, dict(floor)))
        if start > 0:
            stints.append((period, start, 0, dict(floor)))
    return (away, home), rows, stints, problems


def rebuilt_minutes(stints):
    """{(team, period): {player: seconds}} on the floor, from the stints."""
    out = defaultdict(lambda: defaultdict(float))
    for period, start, end, floor in stints:
        for team, five in floor.items():
            for pid in five:
                out[(team, period)][pid] += start - end
    return out


def check_game(pbp_html, box_html):
    """Player-quarters within the tolerance and not, the misses, and the rebuild's problems."""
    _, _, stints, problems = rebuild(pbp_html, box_html)
    box, mine = quarter_minutes(box_html), rebuilt_minutes(stints)
    within, misses = 0, []
    for key in set(box) | set(mine):
        theirs, ours = box.get(key, {}), mine.get(key, {})
        for pid in set(theirs) | set(ours):
            gap = ours.get(pid, 0) - theirs.get(pid, 0)
            if abs(gap) <= TOLERANCE:
                within += 1
            else:
                misses.append({"team": key[0], "period": key[1], "player": pid, "gap": round(gap)})
    return within, misses, problems


def run():
    within = 0
    misses, problems, games = [], [], 0
    for page in sorted((ROOT / "cache").glob("boxscores_pbp_*.html")):
        game_id = page.stem.rsplit("_", 1)[1]
        box = (ROOT / "cache" / f"boxscores_{game_id}.html").read_text(encoding="utf-8")
        w, m, p = check_game(page.read_text(encoding="utf-8"), box)
        within += w
        misses += [{"game": game_id, **x} for x in m]
        problems += [{"game": game_id, **x} for x in p]
        games += 1
    total = within + len(misses)
    # What #52 leaves out (#57 review): every game-quarter, for both teams, with a problem or a
    # player-quarter beyond the tolerance. Each quarter is rebuilt from its own table, so the rest stay.
    excluded = sorted({(x["game"], x["period"]) for x in problems + misses})
    return {"games": games, "player_quarters": total, "within": within, "share_within": within / total,
            "excluded_quarters": [list(q) for q in excluded],
            "tolerance_seconds": TOLERANCE, "passes": within / total >= SHARE and not problems,
            "problems_by_kind": Counter(p["problem"] for p in problems),
            "games_with_problems": len({p["game"] for p in problems}),
            "games_with_misses": len({m["game"] for m in misses}),
            "problems": problems, "misses": misses}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    OUT.mkdir(exist_ok=True)
    result = run()
    (OUT / "check.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k not in ("problems", "misses", "excluded_quarters")}, indent=1))
    print("game-quarters left out:", len(result["excluded_quarters"]))
    print("first problems:", result["problems"][:5])
    print("first misses:", result["misses"][:5])
