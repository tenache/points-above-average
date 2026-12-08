"""Possessions from a play-by-play page, and how each one started (#43).

A game becomes a list of events, (period, seconds left, team, kind, detail):
  ("fg", (points if made else 0))          a field-goal attempt
  ("ft", (made, number, total, special))   a free throw; special is "technical", "flagrant",
                                           "clear path" or "" (an ordinary one)
  ("drb", None)                            a defensive rebound
  ("orb", player)                          an offensive rebound; player is False for the team's (#48)
  ("to", steal)                            a turnover; steal is True for a live ball
Teams are "away" and "home". simulate.py makes the same events, so the reader below is
tested on games whose answer is known.
"""

import re

from bs4 import BeautifulSoup

from paa.parse import header_period

FIELD_GOAL = re.compile(r"\b(makes|misses) ([23])-pt\b")
FREE_THROW = re.compile(r"\b(makes|misses) ([a-z ]*?)free throw(?: (\d) of (\d))?")
END_BUFFER = 24  # possessions starting with less than this many seconds left are left out


def _seconds(clock):
    minutes, seconds = clock.split(":")
    return int(minutes) * 60 + float(seconds)


def events(pbp_html):
    """The game's events, in page order, plus each team's final score from the page."""
    soup = BeautifulSoup(pbp_html, "html.parser")
    out = []
    period = top = 0
    for row in soup.find("table", id="pbp").find_all("tr"):
        if "thead" in (row.get("class") or []):
            # A page can reopen a finished period for a late row (#55). Only its end (0:00) is late
            # there; anything else belongs to the current period (#54).
            opened = header_period(row)
            if opened is not None:
                period, top = opened, max(top, opened)
            continue
        cells = row.find_all("td")
        if len(cells) != 6:
            continue
        left = _seconds(cells[0].get_text(strip=True))
        here = period if period == top or left == 0 else top
        for index, team in ((1, "away"), (5, "home")):
            text = cells[index].get_text(" ", strip=True)
            if not text:
                continue
            if text.startswith("Turnover by"):
                out.append((here, left, team, "to", "steal by" in text))
            elif text.startswith("Defensive rebound"):
                out.append((here, left, team, "drb", None))
            elif text.startswith("Offensive rebound"):
                out.append((here, left, team, "orb", not text.startswith("Offensive rebound by Team")))
            # Foul rows never say "makes" or "misses"; the guard only keeps a player named "Makes" safe.
            elif (shot := FIELD_GOAL.search(text)) and " foul" not in text:
                out.append((here, left, team, "fg", int(shot.group(2)) if shot.group(1) == "makes" else 0))
            elif throw := FREE_THROW.search(text):
                special = next((word for word in ("technical", "flagrant", "clear path") if word in throw.group(2)), "")
                number, total = (int(throw.group(3)), int(throw.group(4))) if throw.group(3) else (1, 1)
                out.append((here, left, team, "ft", (throw.group(1) == "makes", number, total, special)))
    score = soup.select("div.scorebox div.score")
    final = {"away": int(score[0].get_text()), "home": int(score[1].get_text())} if len(score) == 2 else None
    return out, final


def possessions(game_events, plays=False, where=None):
    """Possessions as (team, start kind, period, seconds left at the start, points).

    Start kinds: "steal", "dead" (any other turnover), "drb", "score" (the other team scored),
    "period", "unknown" (a team acted without the ball: the reader lost track, e.g. a jump ball).
    The ball changes hands on a made field goal (once any and-one free throw at the same
    time has been taken), a made last free throw, a defensive rebound or a turnover.

    With plays=True (#45), an offensive rebound also starts a new play for the same team (start
    "orb"), except the formality after a missed non-last free throw.

    where, if given a list, gets (event, index of the play it belongs to) for every field goal,
    free throw and turnover; the index is None when it belongs to none (#46's play-count check).
    Offensive rebounds get the index of the play they start, None when they start none (#48)."""
    other = {"away": "home", "home": "away"}
    out = []
    current = None  # [team, start, period, left, points]
    pending = None  # (period, left) of a made field goal whose and-one may still come
    last_period = None
    after_missed_first = False  # a rebound after a missed non-last free throw is a dead-ball formality

    def hand_over(team, start, period, left):
        nonlocal current
        if current:
            out.append(tuple(current))
        current = [team, start, period, left, 0]

    def tag(event, index):
        if where is not None:
            where.append((event, index))

    for event in game_events:
        period, left, team, kind, detail = event
        if period != last_period:
            if current:
                out.append(tuple(current))
            current, pending, last_period = None, None, period
        if kind == "ft" and detail[3] not in ("", "technical") and pending and current and team != current[0]:
            # Flagrant or clear-path free throws for the team that was just scored on: the ball has passed.
            hand_over(other[current[0]], "score", *pending)
            pending = None
        if kind == "ft" and detail[3]:
            # The ball doesn't change hands. Technical points aren't the possession's (anyone can
            # shoot them); flagrant and clear-path points are. A rebound after a miss is a formality.
            if current and team == current[0] and detail[3] != "technical":
                current[4] += detail[0]
            tag(event, len(out) if current and team == current[0] else None)
            after_missed_first = not detail[0]
            continue
        if pending and not (kind == "ft" and current and team == current[0] and pending == (period, left)):
            hand_over(other[current[0]], "score", *pending)
            pending = None
        if current is None:  # a period's first possession goes to whoever acts first with the ball
            owner = other[team] if kind in ("drb",) else team
            hand_over(owner, "period", period, left)
        if kind == "ft" and team != current[0]:
            # A free throw by the team without the ball (an away-from-play foul): it keeps nothing,
            # and its points belong to no possession.
            tag(event, None)
            after_missed_first = not detail[0]
            continue
        rebound_formality = after_missed_first
        after_missed_first = False
        if kind == "fg":
            if team != current[0]:  # the reader lost track; follow the page, and leave it out
                hand_over(team, "unknown", period, left)
            current[4] += detail
            tag(event, len(out))
            if detail:
                pending = (period, left)
        elif kind == "ft":
            made, number, total, special = detail
            current[4] += made
            tag(event, len(out))
            pending = None
            if number < total:
                after_missed_first = not made
            elif made:
                hand_over(other[team], "score", period, left)
        elif kind == "drb":
            if not rebound_formality and team != current[0]:
                hand_over(team, "drb", period, left)
        elif kind == "orb":
            if team != current[0]:
                hand_over(team, "unknown", period, left)
                tag(event, len(out))
            elif plays and not rebound_formality:
                hand_over(team, "orb", period, left)
                tag(event, len(out))
            else:
                tag(event, None)
        elif kind == "to":
            tag(event, len(out) if team == current[0] else None)
            if team == current[0]:
                hand_over(other[team], "steal" if detail else "dead", period, left)
    if pending and current:
        hand_over(other[current[0]], "score", *pending)
    if current:
        out.append(tuple(current))
    return out


def counted(possession):
    """Whether a possession goes into the comparison (not a period start, not lost track of, not the last 24 s)."""
    return possession[1] not in ("period", "unknown") and possession[3] >= END_BUFFER
