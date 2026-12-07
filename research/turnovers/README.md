# What does a turnover cost? (#43)

Nothing here changes the page.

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

Not run yet.
