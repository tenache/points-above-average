# PAA around plays, step 1: research (#45)

**In plain words:** the league scores about **0.99 points per play** (1.16 per attempt today). A steal still hands the other team about **+0.18** on its next play; a dead-ball turnover, nothing. Attempts + turnovers count 2% fewer plays than the play-by-play has, 99% explained: end-of-period holds, the reader losing track, and lone free throws that aren't a player's attempt. None belongs to a player, so the base can be counted from players' attempts + turnovers.

`python -c "from research.turnovers.simulate import run; run(plays=True)"` (the simulation, `research/turnovers/out/simulation_plays.json`), then `python -m research.plays.plays` (`out/summary.json`), from the repo root. Nothing here changes the page.

## The question

Thomas's call (#45): organize PAA around **plays**. A play ends with a field-goal attempt (with its and-one), a free-throw trip or a turnover; an offensive rebound starts a new one. Then PAA = points − league points per play × (attempts + turnovers), and a steal may cost extra. Before the page changes, this step measures:

1. **League points per play**, each season, and how it compares with today's league points per attempt.
2. **What a turnover hands the other team, per play:** #43 rerun with offensive rebounds starting a new play, since the +0.18 for steals was measured over whole possessions, second chances included.
3. **Whether the play count matches attempts + turnovers** counted per player, so the page can use player counts.

## Method (fixed before looking at the real data)

- The possession reader from #43 (`research/turnovers/possessions.py`), with one change: an offensive rebound by the team with the ball starts a new play (start kind "orb"), except the formality after a missed non-last free throw.
- **Steal and dead-ball extras:** as in #43. Points on the other team's first play after the turnover, minus the baseline: points per play after a defensive rebound or a score, pooled. Plays starting in the last 24 seconds of a period, at a period start or lost track of are left out. 95% bootstrap intervals, resampling games.
- **League points per play:** all points placed in a play over all plays, each season.
- **Turnovers per player:** read from the same pages; team turnovers (shot clock, 8 seconds…) counted apart.
- **Test first:** the simulation from #43, extended so offensive rebounds start a play, has to read back exactly before the real data is read.

## Decision rule (fixed before looking at the real data)

1. Steal vs dead-ball, per play: the same rule as #43. If steal minus dead-ball excludes 0, per kind; otherwise one flat extra; an extra whose interval includes 0 is 0.
2. **Player counts:** if attempts + turnovers summed over players (plus team turnovers) is within 1% of the play count each season, the page uses player counts as the denominator; otherwise the difference is explained before step 2.
3. **What doesn't need redoing:** the assist split's f comes from FG% on assisted and unassisted shots, and α is a share of f × v; neither uses the league average, so neither is redone. The minimums are in points, so they stay.

## Results

**Simulation first.** The #43 simulation now also writes each game's true plays. Both readings, possessions and plays, read all 3,000 made-up games back exactly. One fix to the simulation itself: it had put a missed technical or clear-path free throw between a miss and its offensive rebound, which a real page wouldn't show in that order.

**Data.** The same 1,552 games as #43: 2025-26 (1,230) and 2026-27 so far (322).

**1. League points per play.**

| | Both seasons | 2025-26 | 2026-27 |
|---|---|---|---|
| Plays | 359,573 | 285,233 | 74,340 |
| Points per play | **0.989** | 0.994 | 0.972 |
| Points per attempt (today's base) | 1.157 | 1.161 | 1.144 |
| Points per attempt or turnover | 1.008 | 1.012 | 0.991 |

**2. What a turnover hands the other team, per play** (95% intervals, resampling games):

| | Both seasons | 2025-26 | 2026-27 |
|---|---|---|---|
| After a steal | 1.171 [1.158, 1.186] | 1.179 | 1.142 |
| After a dead-ball turnover | 0.982 [0.966, 0.998] | 0.988 | 0.964 |
| After a defensive rebound | 1.023 [1.015, 1.030] | 1.026 | 1.012 |
| After a score | 0.971 [0.965, 0.977] | 0.974 | 0.957 |
| **Baseline** (rebound or score) | 0.992 [0.987, 0.997] | 0.996 | 0.980 |
| **Steal extra** | **+0.179 [0.166, 0.194]** | +0.183 [0.167, 0.199] | +0.163 [0.131, 0.194] |
| Dead-ball extra | −0.010 [−0.027, +0.007] | −0.008 [−0.028, +0.012] | −0.016 [−0.052, +0.021] |
| Steal minus dead-ball | **+0.189 [0.169, 0.211]** | +0.191 | +0.179 |

Under rule 1: per kind. **Steals +0.18, dead-ball turnovers 0**, the same as per possession (#43): the steal's bonus is in the first play, not the second chances.

**3. Do attempts + turnovers count the plays?** Not within 1%: the play-by-play has **2.1% more plays** than attempts + player turnovers + team turnovers (359,573 vs 352,211; 2.1% in each season). Rule 2 says explain it before step 2. Each play is now tagged with the attempts and turnovers in it, counted as PAA counts them (wK, round 1). 7,566 plays have none:

| Why a play has no attempt or turnover | Plays | Per game |
|---|---|---|
| The period ends (the last play, or the next one starts in its last 2 seconds: holds, buzzer team rebounds) | 6,913 | 4.45 |
| The reader lost track (a jump or held ball next to it) | 327 | 0.21 |
| A made lone free throw (mostly away-from-play; PAA counts a loose-ball one during a teammate's make as an attempt, so a few of these may be attempts) | 268 | 0.17 |
| Other | 58 | 0.04 |

The other way, 50 plays hold two attempts, and 67 turnovers come from the team without the ball (the reader lost track). 7,566 − 50 − 67 = 7,449, against a gap of 7,362: **99% explained**. The turnovers the reader sees match the page's own turnover lines exactly (45,386).

**What that means for the base:** the gap plays are end-of-period holds, lost track or someone else's free throw. None is a player's attempt or turnover, so none should be charged to a player. Counting from players' attempts + turnovers is right.

**Seen on the way, for later.** A play that starts with an offensive rebound scores 1.051 points (42,992 plays), above the 0.992 baseline. That's for the offensive-rebound step.

## For step 2 (suggestions, not decided)

- **The base:** points per (attempt + turnover), 1.008, rather than points per play, 0.989. It's counted from the same players' numbers PAA charges, and the gap plays belong to no player (above).
- **Where the steal's +0.18 goes** (wK, round 1). The fast-break points are already in the scorers' points, so charging the player who lost the ball 0.18 more would leave the league's PAA below 0. To keep it at 0, the base comes down by the same amount: L = (points − 0.18 × steals) / (attempts + turnovers). Then each turnover costs L, each steal L + 0.18, and the league adds up to 0.
- **Team turnovers** (2,268, about 1.5 per game) need an owner or are left out.
