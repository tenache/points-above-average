"""Read Basketball-Reference pages into plain counts."""

import re

from bs4 import BeautifulSoup, Comment

PLAYER_HREF = re.compile(r"^/players/\w/(\w+)\.html$")
GAME_HREF = re.compile(r"^/boxscores/(\d{9}[A-Z]{3})\.html$")
TEAM_HREF = re.compile(r"^/teams/([A-Z]{3})/\d{4}\.html$")
FIELD_GOAL = re.compile(r"^(makes|misses) ([23])-pt\b")
SHOT_DETAIL = re.compile(r"^(?:makes|misses) [23]-pt (.*?)(?: (?:at rim|from (\d+) ft))?(?: \(|$)")
FREE_THROW = re.compile(r"^(makes|misses) ([a-z ]*?)free throw(?: (\d) of (\d))?")
# Free throws that aren't the shooter's own scoring chance: left out, points included.
NOT_OWN_SHOT = ("technical", "flagrant")


def game_ids(schedule_html):
    """Ids of the games already played on a month's schedule page, in page order.

    Only played games have a box-score link, so games still to come are skipped.
    """
    soup = BeautifulSoup(schedule_html, "html.parser")
    ids = []
    for link in soup.select("table#schedule a[href]"):
        match = GAME_HREF.match(link["href"])
        if match and match.group(1) not in ids:
            ids.append(match.group(1))
    return ids


def schedule_notes(schedule_html):
    """(game id, notes) for each played game on a month's schedule page, in page order.
    Notes say "Play-In Game" or "NBA Cup" for those games, and are empty otherwise."""
    soup = BeautifulSoup(schedule_html, "html.parser")
    out = []
    for row in soup.select("table#schedule tbody tr"):
        link = next((a for a in row.find_all("a", href=True) if GAME_HREF.match(a["href"])), None)
        if link is None:
            continue
        notes = row.find(attrs={"data-stat": "game_remarks"})
        out.append((GAME_HREF.match(link["href"]).group(1), notes.get_text(strip=True) if notes else ""))
    return out


def regular_season(games):
    """The regular-season ids among a whole season's (id, notes): everything before the first play-in
    game by date, without the NBA Cup final (the season's last Cup game, which doesn't count in
    regular-season stats; the Cup's earlier knockout games do). 2023-24's notes say In-Season Tournament."""
    games = sorted(games, key=lambda game: game[0][:8])  # ids start with the date; same-day order kept
    first_play_in = min((gid[:8] for gid, notes in games if "Play-In" in notes), default="99999999")
    season = [(gid, notes) for gid, notes in games if gid[:8] < first_play_in]
    cup = [gid for gid, notes in season if "NBA Cup" in notes or "In-Season Tournament" in notes]
    return [gid for gid, _ in season if not cup or gid != cup[-1]]


def _player_id(link):
    match = PLAYER_HREF.match(link.get("href", ""))
    return match.group(1) if match else None


def header_period(row):
    """The period a play-by-play header row opens, from its id (q1... q5 for the first overtime), or
    None for a column header. Read, not counted: a page can reopen a finished period for a late row
    (an instant replay logged after the next quarter started, #55)."""
    row_id = row.get("id") or ""
    return int(row_id[1:]) if row_id.startswith("q") else None


def new_player():
    return {"team": None, "pts": 0, "att": 0, "fga": 0, "fgm2": 0, "fgm3": 0,
            "trips": 0, "fta": 0, "ftm": 0, "other_fta": 0, "other_ftm": 0, "tov": 0, "stl_tov": 0, "stl": 0,
            "orb": 0, "name": None}


def game(pbp_html, game_id):
    """Per-player counts for one game, from its play-by-play page."""
    soup = BeautifulSoup(pbp_html, "html.parser")
    scorebox = soup.select_one("div.scorebox")
    teams = []
    for link in (scorebox or soup).select("a[href]"):
        match = TEAM_HREF.match(link["href"])
        if match and match.group(1) not in teams:
            teams.append(match.group(1))
        if len(teams) == 2:
            break
    if len(teams) != 2:
        raise ValueError(f"{game_id}: couldn't find the two teams")
    away, home = teams
    if game_id[-3:] != home:
        raise ValueError(f"{game_id}: home team {home} doesn't match the game id")

    table = soup.find("table", id="pbp")
    if table is None:
        raise ValueError(f"{game_id}: no play-by-play table")

    players = {}
    votes = {}  # player -> {team: plays}; his team is the column he acts in most
    # And-ones: a made field goal, then a foul drawn by the same shooter, then his lone free throw,
    # with no field-goal attempt in between. Any other lone free throw (technical, delay of game,
    # take foul, away-from-play foul...) is taken by whoever the team picks: not his own shot.
    made_by = None  # who made the latest field-goal attempt of the period, if it went in
    and_one = None  # that shooter, once he has drawn a shooting foul on the play
    # A loose-ball foul during a teammate's made basket gives the fouled player one free throw
    # of his own: (period, clock, player) of the latest loose-ball foul drawn.
    loose_ball = None
    # Reboundable misses (#51): each live miss ends in one rebound row, the shooting team's offensive
    # rebound or the other team's defensive one, a player's or the team's. The rebound after a missed
    # free throw that isn't the last of its trip (or a missed technical, flagrant or clear-path one)
    # is a dead-ball formality: the ball stays with the shooters, so it's no chance to rebound.
    misses = {away: 0, home: 0}
    after_missed_ft = False
    period = periods = 0
    unparsed = []
    shots = []

    def vote(link, team, weight):
        pid = _player_id(link)
        entry = players.setdefault(pid, new_player())
        entry["name"] = entry["name"] or link.get_text(strip=True)
        tally = votes.setdefault(pid, {})
        tally[team] = tally.get(team, 0) + weight
        return pid

    for row in table.find_all("tr"):
        if "thead" in (row.get("class") or []):
            opened = header_period(row)
            if opened is not None and opened != period:
                period = opened
                periods = max(periods, period)
                made_by = and_one = None
            continue
        cells = row.find_all("td")
        if len(cells) != 6:
            continue
        clock = cells[0].get_text(strip=True)
        for index, team in ((1, away), (5, home)):
            cell = cells[index]
            text = cell.get_text(" ", strip=True)
            link = cell.find("a", href=PLAYER_HREF)
            if text.startswith(("Offensive rebound", "Defensive rebound")):
                # A rebounder plays for the column's team, like a shooter, so a player who only
                # rebounds (and fouls) in a game still played it (#51). "... by Team" names no one.
                pid = vote(link, team, 1) if link is not None else None
                # Pages write the formality as either team's rebound (after a missed technical or
                # flagrant free throw, often the other team's defensive one).
                formality, after_missed_ft = after_missed_ft, False
                if text.startswith("Defensive"):
                    misses[away if team == home else home] += not formality
                    continue
                misses[team] += not formality
                if pid:
                    players[pid]["orb"] += 1
                continue
            if text.startswith("Turnover"):
                after_missed_ft = False  # e.g. a lane violation on the free throw: what follows isn't its formality
            if link is None:
                continue
            first = next((c for c in cell.contents if not (isinstance(c, str) and not c.strip())), None)
            lowered = text.lower()
            if " foul by " in f" {lowered}" or "ejected" in lowered:
                # Fouls and ejections say nothing about who played or for whom: some fouls sit in
                # the column of the team that drew them (shooting, personal), others in the
                # fouler's (offensive, loose ball, technical, even from the bench). They only
                # matter for and-ones and loose-ball free throws.
                links = cell.find_all("a", href=PLAYER_HREF)
                drawn = _player_id(links[1]) if "drawn by" in text and len(links) > 1 else None
                if lowered.startswith("shooting foul") and made_by and drawn == made_by:
                    and_one = made_by
                if lowered.startswith("loose ball foul") and drawn:
                    loose_ball = (period, clock, drawn)
                continue
            if lowered.startswith("turnover"):
                made_by = None  # a foul drawn after this can't make an and-one; one already drawn stands
                # "Turnover by <player> (bad pass; steal by <player>)": his turnover, in his team's column.
                # A team turnover (shot clock, 8 seconds) names no player first and belongs to no one.
                if lowered.startswith("turnover by") and not lowered.startswith("turnover by team"):
                    pid = vote(link, team, 1)
                    players[pid]["tov"] += 1
                    players[pid]["stl_tov"] += "steal by" in lowered
                # The stealer (#74) plays for the other team; "steal by" can follow a team turnover too.
                for stealer in cell.find_all("a", href=PLAYER_HREF):
                    before = stealer.previous_sibling
                    if isinstance(before, str) and before.rstrip().lower().endswith("steal by"):
                        players[vote(stealer, home if team == away else away, 1)]["stl"] += 1
                continue
            # Everyone else named first in a column plays for that team (a shooter, say), and so do
            # both players in a substitution.
            same_team = cell.find_all("a", href=PLAYER_HREF)[:2] if "enters the game for" in text else []
            for teammate in same_team:
                vote(teammate, team, 1)
            # The acting player is the first link, and the play starts right after it.
            if first is not link:
                continue
            pid = vote(link, team, 1)
            rest = ""
            for sibling in link.next_siblings:
                rest += sibling if isinstance(sibling, str) else sibling.get_text()
            rest = rest.strip()
            shot = FIELD_GOAL.match(rest)
            throw = FREE_THROW.match(rest)
            if not shot and not throw:
                continue
            stats = players[pid]
            made = (shot or throw).group(1) == "makes"
            if throw:
                number, total = (int(throw.group(3)), int(throw.group(4))) if throw.group(3) else (1, 1)
                special = any(word in throw.group(2) for word in NOT_OWN_SHOT + ("clear path",))
                after_missed_ft = not made and (special or number < total)
            else:
                after_missed_ft = False
            if shot:
                shots.append(_shot(pid, shot.group(2), made, " ".join(rest.split()), cell))
                stats["fga"] += 1
                stats["att"] += 1
                if made:
                    stats["pts"] += int(shot.group(2))
                    stats["fgm" + shot.group(2)] += 1
                made_by = pid if made else None
                and_one = None
                continue
            kind = throw.group(2)
            if any(word in kind for word in NOT_OWN_SHOT):
                stats["other_fta"] += 1
                stats["other_ftm"] += made
                continue
            if throw.group(3) is None:
                unparsed.append(rest)
            own_lone = and_one == pid or loose_ball == (period, clock, pid)
            if total == 1 and not own_lone:
                stats["other_fta"] += 1
                stats["other_ftm"] += made
                continue
            stats["fta"] += 1
            stats["ftm"] += made
            stats["pts"] += made
            if total == 1 and and_one == pid:
                and_one = None  # the and-one's point goes to the shot: no new attempt
            elif number == 1:
                loose_ball = None if total == 1 else loose_ball
                and_one = None if and_one == pid else and_one  # his shot missed: a trip, not an and-one
                stats["trips"] += 1  # a trip of two or three is one attempt
                stats["att"] += 1
    for pid, tally in votes.items():
        players[pid]["team"] = max(tally, key=tally.get)
    players = {pid: p for pid, p in players.items() if p["team"]}
    # A page with missing plays would be saved wrong for good: check it adds up to the final score.
    scores = [s.get_text(strip=True) for s in (scorebox.select("div.score") if scorebox else [])]
    if len(scores) == 2 and all(x.isdigit() for x in scores):
        counted = {away: 0, home: 0}
        for p in players.values():
            counted[p["team"]] = counted.get(p["team"], 0) + p["pts"] + p["other_ftm"]
        if [counted[away], counted[home]] != [int(x) for x in scores]:
            raise ValueError(f"{game_id}: plays add up to {counted[away]}-{counted[home]}, "
                             f"the final score is {scores[0]}-{scores[1]}")
    return {"id": game_id, "away": away, "home": home, "players": players, "shots": shots, "unparsed": unparsed,
            "misses": misses, "periods": periods}


def _shot(shooter, value, made, text, cell):
    """One field-goal attempt as "shooter|value|made|distance|kind|passer".

    value is 2 or 3 whether it went in or not (distance alone can't tell a long two from a three);
    made is 1 or 0; distance is in feet, 0 "at rim", empty when the page doesn't say; kind is
    the page's words ("jump shot", "layup"...); passer is empty unless the page says "(assist by ...)",
    which it only does on makes. A block names the blocker, never a passer."""
    detail = SHOT_DETAIL.match(text)
    kind, feet = (detail.group(1), detail.group(2)) if detail else ("", None)
    distance = "0" if " at rim" in text else (feet or "")
    passer = ""
    for link in cell.find_all("a", href=PLAYER_HREF)[1:]:
        before = link.previous_sibling
        if isinstance(before, str) and before.rstrip().endswith("assist by"):
            passer = _player_id(link)
    return "|".join((shooter, value, str(int(made)), distance, kind, passer))


def season_totals(totals_html):
    """Names and official totals per player: {pid: {name, team, g, fga, fta, tov, pts, orb, stl, mp, mp_team}}.

    Players traded mid-season have one row per team plus a combined row (2TM, 3TM...)
    listed first; the combined row is the one kept, with the latest team. mp_team splits his
    minutes by team, for his chances to rebound (#51).
    """
    soup = BeautifulSoup(totals_html, "html.parser")
    table = soup.find("table", id="totals_stats")
    if table is None:
        for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
            if 'id="totals_stats"' in comment:
                table = BeautifulSoup(comment, "html.parser").find("table", id="totals_stats")
                break
    if table is None:
        raise ValueError("no totals table")
    out = {}
    for row in table.select("tbody tr"):
        name_cell = row.find(attrs={"data-stat": "name_display"})
        if name_cell is None or name_cell.find("a") is None:
            continue
        pid = _player_id(name_cell.find("a"))

        def number(stat):
            cell = row.find(attrs={"data-stat": stat})
            text = cell.get_text(strip=True) if cell else ""
            return int(text) if text.isdigit() else 0

        team_cell = row.find(attrs={"data-stat": "team_name_abbr"})
        team = team_cell.get_text(strip=True) if team_cell else ""
        combined = re.fullmatch(r"\dTM", team)
        if pid in out:
            if not combined:
                out[pid]["team"] = team
                out[pid]["mp_team"][team] = out[pid]["mp_team"].get(team, 0) + number("mp")
            continue
        out[pid] = {"name": name_cell.find("a").get_text(strip=True), "team": team,
                    "g": number("games"), "fga": number("fga"), "fta": number("fta"),
                    "tov": number("tov"), "pts": number("pts"), "orb": number("orb"), "mp": number("mp"),
                    "mp_team": {} if combined else {team: number("mp")}}
        # Only when the page has the column (#74): a missing one would read as 0 steals for everyone.
        if row.find(attrs={"data-stat": "stl"}) is not None:
            out[pid]["stl"] = number("stl")
    return out
