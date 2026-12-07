# What does a turnover cost? (#43)

**In plain words:** a steal hands the other team a possession worth about **0.18 points more** than usual (consistent with fast breaks, which weren't measured directly). A dead-ball turnover (out of bounds, offensive foul, travel) hands them a normal possession: no extra. So under the rule below, the two kinds get their own cost: steals +0.18 on top of the lost possession, dead-ball turnovers +0.

`python -m research.turnovers.simulate` (the method on made-up games, `out/simulation.json`), then `python -m research.turnovers.turnovers` (`out/summary.json`), from the repo root. Nothing here changes the page.

## The question

A turnover loses your possession. Does it also hand the other team a better one than usual? Steals often start fast breaks; dead-ball turnovers (out of bounds, offensive fouls, travels) let the defense set up.

## Method (fixed before looking at the real data)

- **Possessions** are read from the play-by-play. The ball changes hands on a made field goal (after any and-one free throw at the same time on the clock), a made last free throw, a defensive rebound, or a turnover. Technical, flagrant and clear-path free throws don't change it, and neither do free throws by the team without the ball (loose-ball fouls in the bonus, away-from-play fouls). A possession's points are its team's points until the ball changes hands, without technical free throws and free throws by the team without the ball.
- **How a possession starts:** after a **steal** (live-ball turnover), after a **dead-ball turnover** (any other turnover, team ones included), after a **defensive rebound**, after the other team **scores**, or at the **start of a period**. When a team shoots or takes an offensive rebound while the reader says it doesn't have the ball (a jump ball or held ball, which aren't read), the possession is **unknown**.
- **Left out:** possessions that start with under 24 seconds left in a period (end-of-period heaves and holds), period starts and unknown ones.
- **Baseline:** points per possession after a defensive rebound or a score, pooled. That's what the other team usually gets when your possession ends without a turnover.
- **Extra cost** of a kind of turnover = points per possession after it − baseline.
- **Intervals:** 95% bootstrap intervals, resampling games.
- **Data:** the cached play-by-play of every season we have, each season shown separately, plus all pooled.
- **The method is tested first** on made-up games with known points per possession for each start (`simulate.py`): it has to recover them before the real data is read.

## Decision rule (fixed before looking at the real data)

1. If the live-minus-dead difference has an interval that excludes 0, a turnover's cost is **per kind**: steals and dead-ball turnovers each get their own extra cost.
2. Otherwise, **one flat** extra cost for all turnovers, pooled.
3. If an extra cost's interval includes 0, its extra is **0**: the plain value (ETHOS: every multiplier is earned by data).

How a turnover's cost goes on the page (the lost possession itself, who gets charged for a team turnover) is a separate question, for a later issue.

## Results

**Simulation first.** 3,000 made-up games with and-ones, missed first free throws written as either team's rebound, offensive rebounds, technical free throws (some missed and written as the defense's rebound), away-from-play and clear-path free throws, and periods ending mid-possession: all 3,000 read back exactly (counted possessions), and points per possession by start match the truth. The simulation is written in the reader's own events, so it tests the possession logic, not the reading of the HTML; the check on real pages below covers that. Bugs found and fixed: by the simulation, a technical free throw between a make and its and-one; by review round 1, a missed technical followed by a team rebound handing over the ball, free throws by the team without the ball, clear-path free throws handing over the ball, and the reader's own corrections counted as dead-ball turnovers; by review round 2, flagrant and clear-path free throws right after the other team scores (82 points lost, all in possessions after a score). Before the simulation, the reader was run once on 40 real games to check it adds up to the final score; the decision rule above was already committed (9cc6f51) and wasn't changed.

**Real data.** 1,552 games: 2025-26 (1,230, the whole regular season) and 2026-27 through the cache's last game (322). About 104 possessions per team per game.

**Check on real pages** (the 782 games whose page score the reader picks up). Points in a possession fall short of the final score by 0.78 per game on average: technical, loose-ball and away-from-play free throws, left out on purpose. 764 games match exactly, 29 are off by more than 3 points (always short, never over). The reader loses track 0.22 times per game (334 possessions, left out).

Points per possession for the other team, by how it started (95% intervals, resampling games):

| Start | Both seasons | 2025-26 | 2026-27 |
|---|---|---|---|
| After a steal | 1.328 [1.315, 1.342] | 1.335 | 1.303 |
| After a dead-ball turnover | 1.148 [1.131, 1.164] | 1.152 | 1.133 |
| After a defensive rebound | 1.178 [1.170, 1.185] | 1.180 | 1.171 |
| After a score | 1.121 [1.115, 1.128] | 1.124 | 1.111 |
| **Baseline** (rebound or score) | 1.145 [1.140, 1.149] | 1.147 | 1.136 |

| Extra cost (minus baseline) | Both seasons | 2025-26 | 2026-27 |
|---|---|---|---|
| Steal | **+0.184 [0.169, 0.198]** | +0.188 [0.172, 0.205] | +0.168 [0.136, 0.201] |
| Dead-ball | +0.003 [−0.014, +0.020] | +0.005 [−0.015, +0.025] | −0.003 [−0.041, +0.035] |
| Any turnover, pooled | +0.107 [0.096, 0.120] | +0.112 | +0.091 |
| Steal minus dead-ball | **+0.181 [0.159, 0.203]** | +0.183 [0.159, 0.207] | +0.170 [0.127, 0.222] |

**Under the rule:** steal minus dead-ball excludes 0 in both seasons and pooled, so the cost is per kind (step 1). The steal's extra excludes 0: **+0.18**. The dead-ball extra includes 0, so it's **0** (step 3). Both seasons agree.

**Limits.**
- This is the other team's next possession only. A steal can also cost later (a run, a timeout), which isn't measured.
- Teams aren't adjusted for: good defensive teams get more steals, and their offense may be better or worse than average. Each season's league average is used, not each team's.
- Shooting fouls on the fast break count for the possession (their free throws do); technical free throws don't.
- 29 of 782 checked games are off the final score by more than 3 points (loose-ball free throws in scrambles); not chased one by one.
- The cache has two seasons. Older seasons' play-by-play isn't cached here; they could be fetched to check the number holds.
