# What does a turnover cost? (#43)

**In plain words:** a steal hands the other team a possession worth about **0.18 points more** than usual (fast breaks). A dead-ball turnover (out of bounds, offensive foul, travel) hands them a normal possession: no extra. So under the rule below, the two kinds get their own cost: steals +0.18 on top of the lost possession, dead-ball turnovers +0.

`python -m research.turnovers.simulate` (the method on made-up games, `out/simulation.json`), then `python -m research.turnovers.turnovers` (`out/summary.json`), from the repo root. Nothing here changes the page.

## The question

A turnover loses your possession. Does it also hand the other team a better one than usual? Steals often start fast breaks; dead-ball turnovers (out of bounds, offensive fouls, travels) let the defense set up.

## Method (fixed before looking at the real data)

- **Possessions** are read from the play-by-play. The ball changes hands on a made field goal (after any and-one free throw at the same time on the clock), a made last free throw, a defensive rebound, or a turnover. Technical and flagrant free throws don't change it. A possession's points are its team's points until the ball changes hands.
- **How a possession starts:** after a **steal** (live-ball turnover), after a **dead-ball turnover** (any other turnover, team ones included), after a **defensive rebound**, after the other team **scores**, or at the **start of a period**.
- **Left out:** possessions that start with under 24 seconds left in a period (end-of-period heaves and holds), and period starts.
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

**Simulation first.** 3,000 made-up games with and-ones, missed first free throws written as either team's rebound, offensive rebounds, technical free throws and periods ending mid-possession: all 3,000 read back exactly (counted possessions), and points per possession by start match the truth to 0.001. Two reader bugs were found this way and fixed (a technical free throw between a make and its and-one; technical points landing in the wrong possession). Before the simulation, the reader was run once on 40 real games to check it adds up to the final score; the decision rule above was already committed (9cc6f51) and wasn't changed.

**Real data.** 1,552 games: 2025-26 (1,230, the whole regular season) and 2026-27 through the cache's last game (322). 99.5% of all points land in a possession; the rest are technical and flagrant free throws, left out on purpose. About 104 possessions per team per game.

Points per possession for the other team, by how it started (95% intervals, resampling games):

| Start | Both seasons | 2025-26 | 2026-27 |
|---|---|---|---|
| After a steal | 1.326 [1.313, 1.339] | 1.332 | 1.301 |
| After a dead-ball turnover | 1.144 [1.128, 1.161] | 1.149 | 1.129 |
| After a defensive rebound | 1.176 [1.169, 1.183] | 1.178 | 1.170 |
| After a score | 1.120 [1.114, 1.126] | 1.123 | 1.110 |
| **Baseline** (rebound or score) | 1.143 [1.138, 1.148] | 1.146 | 1.135 |

| Extra cost (minus baseline) | Both seasons | 2025-26 | 2026-27 |
|---|---|---|---|
| Steal | **+0.183 [0.168, 0.197]** | +0.187 [0.171, 0.204] | +0.166 [0.134, 0.200] |
| Dead-ball | +0.001 [−0.016, +0.018] | +0.004 [−0.016, +0.024] | −0.006 [−0.043, +0.031] |
| Any turnover, pooled | +0.105 [0.094, 0.117] | +0.110 | +0.087 |
| Steal minus dead-ball | **+0.182 [0.160, 0.204]** | +0.183 [0.159, 0.207] | +0.172 [0.127, 0.221] |

**Under the rule:** steal minus dead-ball excludes 0 in both seasons and pooled, so the cost is per kind (step 1). The steal's extra excludes 0: **+0.18**. The dead-ball extra includes 0, so it's **0** (step 3). Both seasons agree.

**Limits.**
- This is the other team's next possession only. A steal can also cost later (a run, a timeout), which isn't measured.
- Teams aren't adjusted for: good defensive teams get more steals, and their offense may be better or worse than average. Each season's league average is used, not each team's.
- Shooting fouls on the fast break count for the possession (their free throws do); technical and flagrant free throws don't.
- The cache has two seasons. Older seasons' play-by-play isn't cached here; they could be fetched to check the number holds.
