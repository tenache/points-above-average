# What players who changed teams say about assist credit (#27)

`python3 -m research.trades.trades` from the repo root writes `out/movers.csv` (each mover, before and after), `out/teams.csv` (each team, before and after its roster changed) and `out/summary.json` (every number below). Nothing here changes the page.

## Data

- **Seasons:** play-by-play for all of 2025-26 and 2026-27 through 4 Dec. There are no minutes or lineups, so everything is per game, per team game or per attempt.
- **Midseason movers:** 31 players who played for two teams in 2025-26 with at least 100 attempts on each. Most moved at the 5 Feb deadline.
- **Offseason movers:** 68 players whose main team changed between seasons, with at least 100 attempts before and 60 after. "After" is at most about 21 games.
  - A deadline mover who stayed with his new team isn't counted again here; that left out 9.
  - 14 players are in both groups, so the two aren't independent.
- **Comparison groups:** players who didn't move. For the midseason, the same team all season, before vs after the deadline (228 players). For the offseason, the same team in both seasons (201 players).
- **Intervals:** 90% bootstrap intervals in brackets.

## Q1. How do a mover's numbers change? More or fewer assisted points?

**No detectable difference from players who stayed.** Each figure is the movers' change minus the change for players who stayed:

| | Midseason | Offseason |
|---|---|---|
| Assisted share of his makes | −0.012 [−0.032, +0.009] | −0.010 [−0.034, +0.015] |
| Assisted points per 100 FGA | −2.2 [−5.5, +1.0] | −1.5 [−5.1, +2.3] |
| What the split charges him, per game | −0.03 [−0.13, +0.07] | −0.05 [−0.13, +0.03] |
| PAA per attempt | −0.006 [−0.034, +0.022] | −0.007 [−0.034, +0.020] |

- **A player's assisted share is his own.** Before vs after a move it correlates 0.94 (midseason) and 0.77 (offseason). Players who stayed correlate 0.85 from one season to the next. Where his points come from (spot-up finisher or shot creator) travels with him.
- **Individual changes are mostly noise.** A player's assisted points per game change by about 1.6 on average, and players who stayed change just as much (1.55 midseason, 1.66 offseason). Cases like Vučević (13.0 a game at Chicago, 7.4 at Boston) are within that range.

## Q2. Do his teammates get more assists, or fewer? Does it track his assisted points?

**Unclear.** The obvious test is dominated by shot volume, and the tests that remove shot volume don't settle it.

**The obvious test.** For each team (30 per window), the net assisted points per game its moves brought in (arrivals' after, minus departures' before), against the change in its other players' assisted points:

| Slope against net | Midseason | Offseason |
|---|---|---|
| Other players' assisted points | −1.06 [−1.43, −0.77] | −0.49 [−0.75, −0.21] |
| Team total assisted points | +0.07 [−0.28, +0.34] | **+0.22 [+0.08, +0.35]** |

- **This mostly measures shots, not assists.** Net assisted points correlates 0.93 and 0.89 with the net FGA the newcomers take. The same pattern appears without assists in it:
  - other players' FGA against net FGA: −0.91 midseason, −0.74 offseason;
  - other players' points against net points: −1.08 and −0.68;
  - team points against net points: −0.11 and +0.05.

  Newcomers' shots come out of their teammates' shots, because a team has only so many each game. That says nothing about whether a finisher creates assists.
- **Both main hypotheses predict a flat total, since shots are zero-sum.** "Assisted points are set by the team" predicts it. So does "each player keeps his own assisted rate" (Q1 says he does), with team totals moving only by how assisted the newcomers are compared with the players they replace.
- **The offseason team total does rise** (+0.22). The interval excludes 0, but the midseason doesn't repeat it.

**A test without shot volume.**
- **Setup:** "excess" is the assisted points newcomers bring beyond what the existing players' own rate would give on the same shots. It is set against how much the existing players' assisted points per FGA drop, scaled to their shots.
- **How to read it:** 1 means the newcomers' extra assisted scoring came out of their teammates (zero-sum). 0 means it was added on top (it follows the player).
- **Midseason:** +0.03 [−0.84, +0.79]. This is uninformative.
- **Offseason:** +0.13 [−0.18, +0.49]. It leans toward "follows the player", but loosely. It counts the same-window luck on both sides, and an earlier variant of this test pointed to about half.

**Teammates' passing.** The other players make fewer assists when newcomers arrive, but that comes from the newcomers' own passing, not their finishing. With both in the fit:
- per net assist the newcomers make: −0.65 midseason and −0.74 offseason;
- per net assisted point they finish: −0.10 [−0.35, +0.14] midseason and +0.08 [−0.10, +0.24] offseason.

Passers displace passers. Whether finishers make their teammates pass more can't be seen.

**Per player.** Each mover alone (his new teammates' assisted points with him vs before he arrived) is too noisy: −0.29 [−1.57, +0.89].

**Who counts as an arrival matters.** The offseason figures above count only real moves.
- **Broad definition:** also counting rookies, players back from a season out and players who haven't played yet this season, the slope on other players' assisted points is −0.80, and the test without volume gives +0.28 [−0.04, +0.66].
- **Leaving one team out at a time:** the slope stays between −1.14 and −0.94 midseason, and between −0.61 and −0.40 offseason.

## Q3. Does a good player get better on a team that passes more?

**Not that we can detect.**

- **Team passing** here is the assisted share of his teammates' makes. His own shots are left out, but his assists to them are in. A move changes it by about 5–6 percentage points (one standard deviation: 5.3 midseason, 5.9 offseason).
- **PAA per attempt:** per standard deviation of team passing, +0.006 [−0.014, +0.034] midseason and +0.002 [−0.020, +0.019] offseason.
- **For players above the movers' average before the move:**
  - midseason: +0.010 [−0.013, +0.045], from 16 players;
  - offseason: +0.024 [−0.005, +0.046], from 32 players. That is close but doesn't repeat midseason.
  - For scale, a player's PAA per attempt changes by 0.07–0.09 a year whether he moves or not.
- **His assisted share** rises with team passing midseason, +0.025 [+0.009, +0.048] per standard deviation, but not offseason, −0.007 [−0.028, +0.016].
- **Regression to the mean is strong:** about half of a player's PAA per attempt above or below the average disappears. For movers it's −0.49 midseason and −0.55 offseason. For players who stayed it's similar, −0.44 and −0.40, so most of what looks like a move effect is noise.

## Q4. Can it be extrapolated? How?

- **The team-passing effects show no sign of carrying over.**
  - **The test:** fitted on the midseason moves, then used to predict the offseason movers' changes.
  - **Result:** they predict worse than a flat average. Skill is −0.15 for assisted share, −0.07 for PAA per attempt and −0.12 for assisted points per 100 FGA, and predicted and observed changes correlate slightly negatively.
  - **Caveat:** the test has little power. Even if the midseason slope were right, the best possible skill would be about 0.09.
- **The one result that does generalize is about the player.** His assisted share travels with him (Q1), and a move changes his numbers no more than a new season does. Anything based on a player's own profile carries over; anything based on his team so far doesn't.
- **For #27's question** ("would his teammates get as many assists without that finisher?"), two seasons of moves don't answer it.
  - The test without shot volume leans slightly toward finishers bringing their assisted points with them, rather than taking them from teammates.
  - The interval runs from none to about half coming from teammates, and the midseason sample can't tell.
  - That doesn't justify changing the charge, and it doesn't confirm the current one either.
- **What would:**
  1. **More moves.** 2024-25 and earlier would roughly double or triple the movers. This test is the one that most needs them.
  2. **Rates from outside the window.** Each newcomer's assisted rate taken from his other stint, so that luck isn't counted twice.
- **What moves can't test:** #27's other concern, the **value** of a pass to an elite finisher, who makes more of those shots unassisted than an average player. That needs a player-specific share: the finisher's own unassisted FG% per zone, shrunk toward the league.

## Limits

- **Trades aren't random.** Teams trade for fit, and roles and minutes change with no way to see them.
- **Per game, not per possession.** Pace and missed games add noise.
- **Short offseason window.** At most about 21 games so far, and the two windows share 14 players.
- **Muddled midseason roster changes.** Six players were on three or more teams in 2025-26. Eight movers whose second team started before 4 Feb count as existing players at team level.
- **Thirty teams per window.** The intervals already account for that.
