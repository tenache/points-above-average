"""EuroLeague, from Basketball-Reference's international box scores.

There's no play-by-play for the EuroLeague there, so free-throw trips can't be counted:
an attempt is estimated as FGA + 0.44 × FTA, the estimate Basketball-Reference uses for
true shooting. Technical free throws can't be told apart either, so they count as the
shooter's own. Box scores don't say which turnovers were steals, so every turnover costs the
same (stats.STEAL_EXTRA is the NBA's alone). The stats themselves are the NBA's (paa/stats.py).
"""

import re

from bs4 import BeautifulSoup, Comment

TRIPS_PER_FTA = 0.44
# The players a box score leaves out are a bench player or two (up to 27 points so far). A gap
# bigger than this, or too few players, means the page was misread: refused, tried again next run.
MAX_GAP = {"fga": 25, "fta": 20, "pts": 40}
MIN_PLAYERS = 5
GAME_HREF = re.compile(r"^/international/boxscores/(\d{4})-(\d\d)-(\d\d)-([a-z0-9-]+)\.html$")
TEAM_HREF = re.compile(r"^/international/teams/([a-z0-9-]+)/\d{4}\.html$")
PLAYER_HREF = re.compile(r"^/international/players/([a-z0-9-]+)\.html$")
# Short names for the page (the official ones run long: "EA7 Emporio Armani Milano").
# A team not listed here shows its name from the box score.
SHORT_NAMES = {
    "anadolu-efes": "Efes", "barcelona": "Barcelona", "bayern-muenchen": "Bayern",
    "besiktas": "Beşiktaş", "dubai": "Dubai", "hapoel-tel-aviv": "Hapoel",
    "maccabi-tel-aviv": "Maccabi", "milano": "Milano", "olympiakos": "Olympiacos",
    "panathinaikos": "Panathinaikos", "paris-basket": "Paris", "partizan": "Partizan",
    "real-madrid": "Real Madrid", "red-star": "Red Star", "ulker-fenerbahce": "Fenerbahçe",
    "valencia": "Valencia", "villeurbanne": "ASVEL", "virtus-bologna": "Virtus",
    "vitoria": "Baskonia", "zalgiris": "Žalgiris",
}


def schedule_path(season_end_year):
    return f"/international/euroleague/{season_end_year}-schedule.html"


def box_path(game_id):
    """Game ids are kept as YYYYMMDD-hometeam, so the date comes first as in the NBA's."""
    return f"/international/boxscores/{game_id[:4]}-{game_id[4:6]}-{game_id[6:8]}-{game_id[9:]}.html"


def game_ids(schedule_html):
    """Ids of the games already played, in page order: only played games link a box score.
    Tables Basketball-Reference ships inside comments (play-offs, say) are read too."""
    soup = BeautifulSoup(schedule_html, "html.parser")
    links = soup.select("table a[href]")
    for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
        if "<table" in comment:
            links += BeautifulSoup(comment, "html.parser").select("table a[href]")
    ids = []
    for link in links:
        match = GAME_HREF.match(link["href"])
        if match:
            gid = "{}{}{}-{}".format(*match.groups())
            if gid not in ids:
                ids.append(gid)
    return ids


def _number(row, stat):
    cell = row.find(attrs={"data-stat": stat})
    text = cell.get_text(strip=True) if cell else ""
    return int(text) if text.isdigit() else 0


def _table(soup, table_id):
    """Basketball-Reference ships the box-score tables inside HTML comments."""
    table = soup.find("table", id=table_id)
    if table is not None:
        return table
    for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
        if f'id="{table_id}"' in comment:
            return BeautifulSoup(comment, "html.parser").find("table", id=table_id)
    return None


def game(box_html, game_id):
    """Per-player counts for one game, from its box score.

    Basketball-Reference often leaves players out of a EuroLeague box score (about one team in
    ten). The lines it has are kept, and what's missing from each team (its totals minus its
    players' lines) is saved under "missing", so the page can say how much isn't counted.
    It sometimes lists a player twice under two names, with the same line: the copy is dropped.
    A page whose team totals don't match the final score, or whose gap is too big to be a
    player or two, is refused: it was misread."""
    soup = BeautifulSoup(box_html, "html.parser")
    scorebox = soup.select_one("div.scorebox")
    if scorebox is None:
        raise ValueError(f"{game_id}: no scorebox")
    teams, names = [], {}
    for link in scorebox.select("strong a[href]"):
        match = TEAM_HREF.match(link["href"])
        if match and match.group(1) not in teams:
            teams.append(match.group(1))
            names[match.group(1)] = link.get_text(strip=True)
    if len(teams) != 2:
        raise ValueError(f"{game_id}: couldn't find the two teams")
    away, home = teams
    # Some box-score addresses have "-1" after the team (2026-10-02-besiktas-1).
    if not re.fullmatch(re.escape(home) + r"(-\d+)?", game_id[9:]):
        raise ValueError(f"{game_id}: home team {home} doesn't match the game id")
    scores = [s.get_text(strip=True) for s in scorebox.select("div.score")]

    players, missing = {}, {}
    for team, table_id, score in ((away, "box-score-visitor", scores[:1]), (home, "box-score-home", scores[1:2])):
        table = _table(soup, table_id)
        if table is None:
            raise ValueError(f"{game_id}: no box score for {team}")
        lines = []  # (pid, name, minutes, {fga, fta, pts}, turnovers)
        for row in table.select("tbody tr"):
            link = row.find("a", href=PLAYER_HREF)
            if link is None:
                continue
            line = {stat: _number(row, stat) for stat in ("fga", "fta", "pts")}
            # Turnovers aren't checked against the team totals, which also hold team turnovers.
            tov = _number(row, "tov")
            cell = row.find(attrs={"data-stat": "mp"})
            minutes = cell.get("csk", "") if cell is not None else ""
            lines.append((PLAYER_HREF.match(link["href"]).group(1), link.get_text(strip=True), minutes, line, tov))
        totals_row = table.select_one("tfoot tr")
        if totals_row is None:
            raise ValueError(f"{game_id}: no team totals for {team}")
        official = {stat: _number(totals_row, stat) for stat in ("fga", "fta", "pts")}
        if not (score and score[0].isdigit() and int(score[0]) == official["pts"]):
            raise ValueError(f"{game_id}: {team}'s team totals say {official['pts']} points, "
                             f"the final score says {score[0] if score else None}")

        def gap_of(kept):
            return {stat: official[stat] - sum(line[stat] for _, _, _, line, _ in kept) for stat in official}

        gap = gap_of(lines)
        if any(v < 0 for v in gap.values()):
            # More than the team totals: a line that repeats an earlier one (same minutes and
            # numbers, another name) and is exactly the excess is the same player listed twice.
            excess = {stat: -v for stat, v in gap.items()}
            seen = set()
            for i, entry in enumerate(lines):
                key = (entry[2], tuple(sorted(entry[3].items())))
                if key in seen and entry[3] == excess:
                    lines = lines[:i] + lines[i + 1:]
                    gap = gap_of(lines)
                    break
                seen.add(key)
        if any(v < 0 for v in gap.values()):
            raise ValueError(f"{game_id}: {team}'s players add up to more than its team totals ({gap})")
        if any(gap[stat] > MAX_GAP[stat] for stat in gap):
            raise ValueError(f"{game_id}: {team}'s box score is missing too much to be a player or two ({gap})")
        if any(gap.values()):
            missing[team] = gap
        played = 0
        for pid, name, minutes, line, tov in lines:
            if minutes in ("", "0") and not any(line.values()):
                continue  # on the bench all game: not a game played
            played += 1
            players[pid] = {"team": team, "name": name, **line, "tov": tov,
                            "att": line["fga"] + TRIPS_PER_FTA * line["fta"]}
        if played < MIN_PLAYERS:
            raise ValueError(f"{game_id}: only {played} players read for {team}")
    return {"id": game_id, "away": away, "home": home, "players": players, "missing": missing,
            "teams": {team: SHORT_NAMES.get(team, names[team]) for team in teams}}
