from research.lineups import lineups
from tests.pages import pbp_page, player

AWAY = ["a1", "a2", "a3", "a4", "a5"]
HOME = ["h1", "h2", "h3", "h4", "h5"]


def box_page(tables):
    """tables: {(team, part): {player: seconds}}, part "q1".."q4" or "ot1"..."""
    html = ""
    for (team, part), seconds in tables.items():
        rows = "".join(f'<tr><th data-append-csv="{pid}" data-stat="player">{pid}</th>'
                       f'<td data-stat="mp" csk="{s}">{s // 60}:{s % 60:02d}</td></tr>' for pid, s in seconds.items())
        rows += '<tr><th data-append-csv="dnp01" data-stat="player">dnp01</th><td data-stat="reason">Did Not Play</td></tr>'
        html += f'<table id="box-{team}-{part}-basic"><tbody>{rows}</tbody></table>'
    return f"<html><body>{html}</body></html>"


def full(players, seconds=720):
    return {pid: seconds for pid in players}


def sub(incoming, outgoing):
    return f"{player(incoming)} enters the game for {player(outgoing)}"


def test_a_quarter_starts_with_whoever_has_minutes_and_wasn_t_subbed_in():
    # Quarter 2: a6 starts it (no substitution row) in a1's place; a1 comes back at 6:00 for a2.
    pbp = pbp_page([
        (1, "11:00.0", "away", f"{player('a1')} misses 2-pt jump shot from 8 ft"),
        (2, "6:00.0", "away", sub("a1", "a2")),
    ])
    box = box_page({("AAA", "q1"): full(AWAY), ("HHH", "q1"): full(HOME),
                    ("AAA", "q2"): {"a6": 720, "a2": 360, "a1": 360, "a3": 720, "a4": 720, "a5": 720},
                    ("HHH", "q2"): full(HOME)})
    _, rows, stints, problems = lineups.rebuild(pbp, box)
    assert problems == []
    assert stints[1] == (2, 720, 360, {"AAA": frozenset({"a2", "a3", "a4", "a5", "a6"}), "HHH": frozenset(HOME)})
    assert stints[2][3]["AAA"] == frozenset({"a1", "a3", "a4", "a5", "a6"})
    assert rows[-1][-1]["AAA"] == stints[2][3]["AAA"]  # a row carries the lineup after its own substitution


def test_rebuilt_minutes_match_the_quarter_table_and_overtime_is_five_minutes():
    pbp = pbp_page([
        (1, "4:00.0", "home", sub("h6", "h1")),
        (5, "1:00.0", "home", sub("h1", "h6")),
    ])
    box = box_page({("AAA", "q1"): full(AWAY), ("HHH", "q1"): {**full(HOME[1:]), "h1": 480, "h6": 240},
                    ("AAA", "ot1"): full(AWAY, 300), ("HHH", "ot1"): {**full(HOME[1:], 300), "h6": 240, "h1": 60}})
    within, misses, problems = lineups.check_game(pbp, box)
    assert (within, misses, problems) == (22, [], [])


def test_a_gap_over_the_tolerance_is_a_miss():
    pbp = pbp_page([(1, "4:00.0", "home", sub("h6", "h1"))])
    box = box_page({("AAA", "q1"): full(AWAY), ("HHH", "q1"): {**full(HOME[1:]), "h1": 420, "h6": 300}})
    within, misses, _ = lineups.check_game(pbp, box)
    assert within == 9 and sorted(m["gap"] for m in misses) == [-60, 60]


def test_starters_that_aren_t_five_and_impossible_substitutions_are_problems():
    pbp = pbp_page([(1, "6:00.0", "away", sub("a7", "a6"))])
    box = box_page({("AAA", "q1"): {**full(AWAY[:4]), "a7": 360}, ("HHH", "q1"): full(HOME)})
    _, _, _, problems = lineups.rebuild(pbp, box)
    assert [p["problem"] for p in problems] == ["starters", "substitution"]


def test_the_page_order_decides_a_substitution_at_the_same_second_as_a_play():
    pbp = pbp_page([
        (1, "6:00.0", "away", f"{player('a1')} misses 2-pt jump shot from 8 ft"),
        (1, "6:00.0", "away", sub("a6", "a1")),
        (1, "6:00.0", "away", f"Offensive rebound by {player('a6')}"),
    ])
    box = box_page({("AAA", "q1"): {**full(AWAY[1:]), "a1": 360, "a6": 360}, ("HHH", "q1"): full(HOME)})
    _, rows, _, _ = lineups.rebuild(pbp, box)
    assert "a1" in rows[0][-1]["AAA"] and "a6" in rows[2][-1]["AAA"]


def test_a_repeated_period_header_doesn_t_start_a_new_period():
    pbp = pbp_page([(1, "6:00.0", "away", sub("a6", "a1"))]).replace(
        '<tr class="thead" id="q1">', '<tr class="thead" id="q1"></tr><tr class="thead" id="q1">', 1)
    box = box_page({("AAA", "q1"): {**full(AWAY[1:]), "a1": 360, "a6": 360}, ("HHH", "q1"): full(HOME)})
    _, rows, _, problems = lineups.rebuild(pbp, box)
    assert problems == [] and rows[0][0] == 1


def test_a_substitution_at_the_quarter_s_first_second_comes_before_play():
    # 202601020GSW: "C. Holmgren enters the game for A. Caruso" at 12:00.0 of the 3rd; Caruso has no seconds.
    pbp = pbp_page([(1, "12:00.0", "away", sub("a6", "a1"))])
    box = box_page({("AAA", "q1"): {**full(AWAY[1:]), "a6": 720}, ("HHH", "q1"): full(HOME)})
    _, _, stints, problems = lineups.rebuild(pbp, box)
    assert problems == [] and stints == [(1, 720, 0, {"AAA": frozenset(AWAY[1:] + ["a6"]), "HHH": frozenset(HOME)})]


def test_a_reopened_period_keeps_only_its_0_00_rows():
    # 202611070POR: after the 3rd quarter's header, a repeated q2 header with two 3rd-quarter plays at 11:17;
    # 202601080CHO: a repeated q1 header with an instant replay at 0:00, which does belong to the 1st.
    pbp = pbp_page([
        (1, "11:00.0", "away", f"{player('a1')} misses 2-pt jump shot from 8 ft"),
        (2, "11:30.0", "away", f"{player('a1')} misses 2-pt jump shot from 8 ft"),
    ])
    reopened = ('<tr class="thead" id="q1"></tr><tr><td>0:00.0</td><td>Instant Replay</td><td>&nbsp;</td>'
                '<td>0-0</td><td>&nbsp;</td><td>&nbsp;</td></tr>'
                f'<tr><td>11:17.0</td><td>{player("a2")} misses 2-pt jump shot from 6 ft</td><td>&nbsp;</td>'
                '<td>0-0</td><td>&nbsp;</td><td>&nbsp;</td></tr><tr class="thead" id="q2"></tr>')
    pbp = pbp.replace("</table>", reopened + "</table>")
    _, rows = lineups.page_rows(pbp)
    assert [(r[0], r[1]) for r in rows] == [(1, 660), (2, 690), (1, 0), (2, 677)]
