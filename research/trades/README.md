# What players who changed teams say about assist credit (#27)

`python3 -m research.trades.trades` from the repo root writes `out/movers.csv` (each mover, before and after), `out/teams.csv` (each team, before and after its roster changed) and `out/summary.json` (every number below). Nothing here changes the page.

## Data

- **Seasons:** play-by-play for all of 2025-26 and 2026-27 through 4 Dec. There are no minutes or lineups, so everything is per game, per team game or per attempt.
- **Midseason movers:** 31 players who played for two teams in 2025-26 with at least 100 attempts on each. Most moved at the 5 Feb deadline.
- **Offseason movers:** 77 players whose main team changed between seasons, with at least 100 attempts before and 60 after. "After" is at most about 21 games.
- **Comparison groups:** players who didn't move. For the midseason, the same team all season, before vs after the deadline (228 players). For the offseason, the same team in both seasons (201 players).
- **Intervals:** 90% bootstrap intervals in brackets.

## Q1. How do a mover's numbers change? More or fewer assisted points?

**No different from players who stayed put.** Each figure is the movers' change minus the change for players who stayed:

| | Midseason | Offseason |
|---|---|---|
| Assisted share of his makes | −0.012 [−0.032, +0.009] | −0.008 [−0.031, +0.014] |
| Assisted points per 100 FGA | −2.2 [−5.5, +1.0] | −1.2 [−4.6, +2.2] |
| What the split charges him, per game | −0.03 [−0.13, +0.07] | −0.04 [−0.11, +0.04] |
| PAA per attempt | −0.006 [−0.034, +0.022] | −0.006 [−0.031, +0.018] |

- **A player's assisted share is his own.** Before vs after a move it correlates 0.94 (midseason) and 0.80 (offseason). Players who stayed correlate 0.85 from one season to the next. Where his points come from (spot-up finisher or shot creator) travels with him.
- **Individual changes are large but go both ways.** The average absolute change in assisted points per game is about 1.6. Vučević went from 13.0 to 7.4 at Boston and to 3.4 at Orlando; Klay Thompson went from 10.1 to 12.9 at Miami. On average they cancel.

## Q2. Do his teammates get more assists, or fewer? Does it track his assisted points?

**When a team brings in players who finish a lot of assisted baskets, the team's total doesn't go up. The players already there lose about as many assisted points as the newcomers bring.**

- **Method:** for each team, the net assisted points per game that its trades brought in (arrivals' after, minus departures' before), against the change in its other players' assisted points. Both are corrected for the league's drift over the same dates. There are 30 teams in each window. The net varies by about 4.5 (midseason) and 6.4 (offseason) assisted points per game between teams.
- **What the slope means:** −1 means zero-sum (the newcomer takes assisted points that teammates would have had). 0 means created (the newcomer adds assisted points on top).

| Slope | Midseason | Offseason |
|---|---|---|
| Other players' assisted points | **−1.06** [−1.46, −0.76] | **−0.80** [−0.96, −0.62] |
| Team total assisted points | +0.07 [−0.26, +0.34] | +0.16 [−0.01, +0.33] |
| Team total assists made, vs assists the newcomers make | +0.01 [−0.16, +0.24] | +0.22 [+0.02, +0.37] |

- **Robust to any one team:** leaving one team out at a time, the midseason slope stays between −1.14 and −0.94, and the offseason between −0.84 and −0.75.
- **Teammates' assists:** the other players also make fewer assists (−0.40 and −0.20 per net assisted point). The team's assist total stays where it was.
- **Per player:** looking at each mover alone (his new teammates' assisted points with him vs before he arrived) is too noisy to say anything. The slope is −0.29 [−1.57, +0.89], because other roster changes on the same team blur it.

## Q3. Does a good player get better on a team that passes more?

**Not that we can detect.**

- **Team passing** here is the assisted share of his teammates' makes, his own left out. A move changes it by about 5.5 percentage points (one standard deviation).
- **PAA per attempt:** per standard deviation of team passing, +0.006 [−0.014, +0.035] midseason and +0.001 [−0.017, +0.016] offseason.
  - For players above average before the move: +0.010 midseason and +0.009 offseason, both with intervals of about ±0.02–0.03.
  - For scale, a mover's PAA per attempt changes by 0.07–0.09 on average anyway.
- **His assisted share** rises with team passing midseason, +0.025 [+0.009, +0.048] per standard deviation, but not offseason, −0.004 [−0.024, +0.016].
- **Regression to the mean is strong:** about half of a player's PAA per attempt above or below average disappears after a move (−0.49 midseason, −0.53 offseason). The same happens to players who stay, so it's noise, not the move.

## Q4. Can it be extrapolated? How?

- **The team-passing effects don't extrapolate.** Fitted on the midseason moves, they predict the offseason movers' changes worse than a flat average does: skill −0.17 for assisted share, −0.07 for PAA per attempt, −0.12 for assisted points. There is nothing to carry over.
- **The Q2 result does extrapolate.** It holds in both windows, with different players and different kinds of moves, and isn't driven by any one team.
  - **The rule:** how many assisted points a team gets per game is set by the team (its passers and its system), not by who finishes them.
  - **For #27's question,** "would his teammates get as many assists without that finisher?": on average, yes, almost all of them. At most a small part, 7% midseason and 16% offseason (upper bounds about 33%), looks created by the finisher.
- **How this could be applied:**
  - **Keep the current charge.** The data supports it on average.
  - **Or lower it by a "created" fraction** of about 10–15% for everyone. That is within the noise.
- **What this doesn't settle:** #27's other concern is the **value** of a pass to an elite finisher, who would make more of those shots unassisted than an average player. Moves can't test that. It needs a player-specific share (the finisher's own unassisted FG% per zone, shrunk toward the league).

## Limits

- **Trades aren't random.** Teams trade for fit, and roles and minutes change with no way to see them.
- **Per game, not per possession.** Pace and missed games add noise.
- **Small offseason sample.** At most about 21 games so far. Some midseason movers appear again as offseason movers; Vučević is in both.
- **Thirty teams per window.** The intervals above already account for that.

## Possible next steps

1. **Do elite finishers create more than average?** Split the Q2 net by arrivals' rim share or dunk share to see whether lob threats and rim runners create assists when finishers in general don't.
2. **More seasons.** Fetch 2024-25 and earlier into a research-only cache, not `data/games`, to double or triple the moves.
3. **A player-specific share** for the value question above.
