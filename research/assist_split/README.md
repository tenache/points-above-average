# How much of the pass's extra value should the passer get? (#37)

From the repo root:

- `python -m research.assist_split.assist_split sim` writes `out/simulation.json`;
- `... placebo` writes `out/placebo.json`;
- `... real` writes `out/summary.json` (it reads `simulation.json` for the corrected interval).

All three together take about 40 minutes. Nothing here changes the page.

## The question

An assisted make worth `v` points from zone `z` is split today as:

- passer: `f_z × v`
- shooter: `(1 − f_z) × v − L`

`f_z` is the part of the make that the pass adds: rim 0.217, short twos 0.187, long twos 0.058, threes 0.143. So the passer gets **all** of the pass's extra value.

Call the passer's part of it `α`:

- passer: `α × f_z × v`
- shooter: `(1 − α × f_z) × v − L`

The two still add up to `v − L`. `α = 1` is today's page, and `α = 0` is plain PAA. The shooter keeps `1 − α` of the extra.

A player's value at a given `α` is `PAA + α × NET`:

- `NET = A − C`;
- `A` is what his passes earn at today's `f`;
- `C` is what his passers take from his makes.

The best `α` is the one whose player values best predict how a team scores (team PAA: shots and assists only) when some of its players are missing. Within a game, every `α` gives the same team total. So `α` can only be tested where the set of players changes.

## The answer

**The passer should get all of it: `α` = 1.04, 90% interval 0.65 to 1.85.** Corrected with the simulation, it's 0.98, with an interval of 0.77 to 1.45 (see *Checks*).

- **Today's split is the one that predicts best.** The shooter keeps `1 − f` of an assisted make, minus `L`, as the page does now.
- **Plain PAA (`α = 0`) is ruled out.** A team misses its passers by more than their PAA says, and its finishers by less.
- **#37 set the rule before the real data was read:** the page changes only if the interval excludes 1. It doesn't, so **the page stays as it is.**

One check disagrees: **between seasons, `α` comes out at 0.23** (−0.33 to 0.75). See *The disagreement* below.

## Data

- **Seasons:** play-by-play for 2023-24, 2024-25 and 2025-26 (regular season), and 2026-27 through 4 Dec.
- **Team games:** 8,034.
- **Played:** a player played a game if the play-by-play names him in it (any play, or a substitution). There are no minutes, so everything is per game.
- **Tracked players:** at least 10 games for a team in a season, and at least 6 attempts per game there. That gives 1,129 player-seasons.
- **Absent:** a tracked player is absent from every game of that team and season he doesn't play in, whether through injury, rest, before he joined or after he left. Mid-season trades therefore count as roster changes.
- **Absences:** 27,058 in all. 7,049 team games have at least one.

## Method

1. **Model**, one row per team game:

   `team PAA = level + opponent-season + home + rest days (both teams) − Σ_absent (b_att × ATT + b_paa × PAA + b_net × NET)`

   and **`α = b_net / b_paa`**.
2. **No leakage.** Games are split into 5 folds at random. A player's values for a game come only from his games in the other folds, and the team's level is fitted within each fold.

   Otherwise his luck in the games he played would raise both his values and his team's level in those games, and push the result toward whatever matches.
3. **Shrinkage.** Values are shrunk toward the tracked players' average, per season, with attempts, PAA and NET shrunk jointly.

   Without it, noise would shrink `b_paa` more than `b_net` (PAA is much noisier from game to game), and inflate `α`.

   The simulation checks that the shrunk values are calibrated: regressing true values on shrunk ones gives slopes of 0.92 to 1.02.
4. **Intervals:** 90%, bootstrapping teams (franchises, all seasons together).

## Checks, run before the real number was read

**Simulation** (`out/simulation.json`):

- **The world:** the real schedule, rosters and absences.
- **True values:** each tracked player's are drawn from his shrunk estimate and its uncertainty.
- **Per game:** his values are drawn around those with his own game-to-game spread.
- **Team PAA:** the true loss from the missing players at a chosen `α`, plus the real leftover noise in random order.
- **Then** the same pipeline as the real fit, 100 times for each `α`.

| True `α` | Mean estimate | 90% of estimates | Interval covers the truth | Interval width | Rules out the other end |
|---|---|---|---|---|---|
| 0 | 0.04 | −0.26 to 0.32 | 83% | 0.56 | excludes 1 in 100% |
| 0.5 | 0.57 | 0.29 to 0.93 | 77% | 0.54 | excludes 0 in 95% |
| 1 | 1.10 (median 1.06) | 0.85 to 1.53 | 87% | 0.66 | excludes 0 in 100% |

- **The data can tell `α = 0` from `α = 1`.** #37's "can't tell" bar was an interval wider than 1; these are about 0.6 wide.
- **The estimate reads a little high** (median +0.06 at `α = 1`), and the bootstrap intervals are a little narrow (77–87% coverage instead of 90%).
- **The corrected numbers** subtract the simulation's median error and take the interval from the spread of its estimates. That's `out/summary.json`, `main_calibrated`.

**Placebo** (`out/placebo.json`): each player's absences moved to random games of the same team and season, 200 times.

| | Mean | 90% of runs |
|---|---|---|
| `b_paa` | −0.02 | −0.31 to 0.26 |
| `b_net` | −0.01 | −0.25 to 0.25 |

Nothing shows up where there's nothing to find.

## Results

| Fit | `b_paa` | `b_net` | `α` |
|---|---|---|---|
| **Main** | 0.57 (0.28 to 0.89) | 0.60 (0.38 to 0.83) | **1.04 (0.65 to 1.85)** |
| Levels per half season | 0.61 | 0.59 | 0.96 (0.53 to 1.88) |
| Last 15 games of each finished season left out (tanking, rest) | 0.73 | 0.84 | 1.15 (0.79 to 1.80) |
| Values from the player's previous season | 0.38 (−0.05 to 0.79) | 0.59 | 1.57 (−2.35 to 6.98) |

- **The robustness fits agree.** The previous-season one is too wide to say anything: only 71% of the absences are by players tracked the season before (the rest get that season's average), and roles change.
- **The prediction curve agrees.** Hold out one season at a time and fit the rest. Absences then explain:
  - 1.25% of the held-out seasons' team-game variance at `α = 1` (most of a game's result is noise);
  - 1.06% at `α = 0`.

  The best `α` is 1.1, and the curve is nearly flat from 0.75 to 1.5. Choosing `α = 1` over `α = 0` explains about a fifth more of what absences can explain.

## Diagnostics

- **Passing and finishing separately** (`A` and `C` each with its own coefficient):
  - the passer's side reads 0.96 (0.31 to 2.71);
  - the finisher's side reads 1.12 (−0.08 to 2.15).

  They agree, as a split that adds up to the basket's value needs them to.
- **By zone** (exploratory, not simulated):
  - rim and short twos: 1.39 (0.94 to 2.23);
  - long twos and threes: 0.06 (−0.76 to 1.04).

  Passes inside earn all their `f` or more. Passes for jumpers are too wide to say, partly because their `f` is small and so moves little. Don't act on this split.

## The disagreement: between seasons

A weaker second test, planned in #37 and set up the same way for every team:

- **Outcome:** each team's PAA per game next season.
- **Predictors:** its players' values from this season, weighted by their share of the team's games next season.
- **Size:** 90 team-seasons.

It gives:

- `b_paa` 0.61 (0.50 to 0.73);
- `b_net` 0.14 (−0.19 to 0.47);
- **`α` = 0.23 (−0.33 to 0.75), which excludes 1.**

**What it isn't:** a passer's role changing when he moves.

- NET carries over from one season to the next almost as well for players who changed teams as for those who stayed: slope 0.85 against 0.92, correlation 0.82 against 0.89.
- PAA carries over less well: about 0.6 for both.

**What it may be: teams adapt.** A team that loses a passer for a game has to play without one. Over a summer, someone else takes on the passing. Splitting the absences by how long each spell lasted points the same way (exploratory, not in #37's plan):

| Absences in spells of | `b_paa` | `b_net` | `α` |
|---|---|---|---|
| 1–3 games (5,079) | 0.80 | 0.72 | 0.90 (0.39 to 2.07) |
| up to 10 games | 0.78 | 0.84 | 1.08 (0.72 to 1.84) |
| over 10 games (17,572) | 0.31 | 0.21 | 0.68 (−3.13 to 5.01) |

- **Over long absences, teams lose far less of everything,** PAA and NET alike. Whether `α` itself falls is too wide to say.

**The two readings:**

- **Game to game,** with the roster a team has tonight, `α` is about 1.
- **Season to season,** once teams rebuild around who's gone, it may be lower. This test is small, so it's a lead, not a finding.

## What would change at a lower `α`

PAA with assists per game, for qualified players, `α` against today's `α = 1`. Full lists are in `out/summary.json`, `impact`.

| | `α` = 0.65 (main interval's low end) | `α` = 0.25 (between seasons) |
|---|---|---|
| Median rank move, 2025-26 / 2026-27 | 13 / 10 | 30.5 / 24 |
| Wembanyama, 2026-27 | 39th → 19th | 39th → 7th |
| Davis, 2026-27 | 167th → 123rd | 167th → 85th |
| Giddey, 2026-27 | 34th → 105th | 34th → 214th |
| Trae Young, 2026-27 | 8th → 17th | 8th → 73rd |

## Other things the fit says (not #37's question)

- **A team loses only about 57% of a missing player's PAA** (`b_paa` 0.57; about 0.8 for short absences, 0.3 for long ones). His teammates absorb the rest.

  That's about PAA itself, not the split, and it affects every player alike. A separate issue if it's worth following.
- **His attempts are replaced by worse ones:** 0.063 points per attempt below average (`b_att`, 0.048 to 0.077). This wasn't checked in the simulation, where the true value was 0.

## Limits

- **Whole games only.** A player who played hurt, or left early, counts as present.
- **Absences aren't random:** injuries, rest and trades.
  - Rest days for both teams are in the model.
  - Levels are per fold, with half seasons as a check.
  - The last 15 games of each season (tanking) are left out in another check.
  - Neither moves `α` much.
- **`f` is today's,** worked out from the last two seasons, for all four.
- **The bootstrap intervals are a little narrow** (simulation coverage 77–87%), hence the corrected interval.
- **Absences mostly come from long spells** (65% are in spells over 10 games), and those say the least about `α`.
