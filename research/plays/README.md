# PAA around plays, step 1: research (#45)

Nothing here changes the page.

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

Not run yet.
