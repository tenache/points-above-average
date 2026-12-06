# How much of the pass's extra value should the passer get? (#37)

From the repo root:

- `python -m research.assist_split.assist_split sim-plan` writes `out/simulation.json` (the simulation #37 planned);
- `... sim` writes `out/simulation_hard.json` (the harder one the review asked for, about 40 minutes on 12 cores);
- `... placebo` writes `out/placebo.json`;
- `... real` writes `out/summary.json` (it reads `simulation_hard.json` for the corrected interval).

Nothing here changes the page.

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

**Consistent with today's split, but the data can't place `α` finely. The page stays at `α = 1`.**

- **The estimate is about 1:** 1.04, 90% interval 0.65 to 1.85. Corrected with the harder simulation (not in #37's plan, see *Departures*), it's 1.08, with an interval of **0.65 to 2.18**.
- **#37's rule keeps the page, two ways:**
  - At the real signal strength, the simulation's 90% intervals are 1.2 to 1.3 wide. #37's bar for "can't tell" was wider than 1, so the answer is "can't tell", and the page stays at `α = 1`.
  - The real interval includes 1, which on its own also keeps the page.
- **What the data can say:** giving the shooter all of it (`α = 0`, plain PAA) fits badly, **in the game-to-game test**. In the harder simulation with a true `α` of 0, 95% of the estimates came out below 0.57; the real one is 1.04. The between-seasons test can't rule it out.
- **What they can't say:** whether the passer should get half of it or all of it. With a true `α` of 0.5, the simulation's estimates spread from 0.11 to 1.47.
- **The cleanest absences read a little lower.** Absences inside a player's stint (injury, rest) give 0.88 (0.50 to 1.62) with the other kinds in the same fit, and 0.73 (0.44 to 1.19) on their own. Both include 1 (see *Kinds of absence*).

## Data

- **Seasons:** play-by-play for 2023-24, 2024-25 and 2025-26 (regular season), and 2026-27 through 4 Dec.
- **Team games:** 8,034.
- **Played:** a player played a game if the play-by-play names him in it (any play, or a substitution). There are no minutes, so everything is per game.
- **Tracked players:** at least 10 games for a team in a season, and at least 6 attempts per game there. That gives 1,129 player-seasons.
- **Absent:** a tracked player is absent from every game of that team and season he doesn't play in. That gives 27,058 absences, and 7,049 team games have at least one. They come in three kinds:
  - **inside his stint** (11,484), between his first and last game for the team: injury, rest;
  - **moved** (8,922), before he joined or after he left, in a season where he played for another team: trades, mostly;
  - **other edges** (6,652), before his first game or after his last without another team: signings, waivers, injuries at the start or end of the season.

## Method

1. **Model**, one row per team game:

   `team PAA = level + opponent-season + home + rest days (both teams) − Σ_absent (b_att × ATT + b_paa × PAA + b_net × NET)`

   and **`α = b_net / b_paa`**. One `b_paa` and one `b_net` cover all three kinds of absence.
2. **No leakage.** Games are split into 5 folds at random. A player's values for a game come only from his games in the other folds, and the team's level is fitted within each fold.

   Otherwise his luck in the games he played would raise both his values and his team's level in those games. The placebo and the harder simulation show that this happens, and how much (see *Checks*).
3. **Shrinkage.** Values are shrunk toward the tracked players' average, per season, with attempts, PAA and NET shrunk jointly.

   Without it, noise would shrink `b_paa` more than `b_net` (PAA is much noisier from game to game), and inflate `α`.

   The harder simulation checks that the shrunk values are calibrated: regressing the absent players' true values on their shrunk ones gives slopes of 0.97 to 1.02, with cross terms within ±0.06 (`simulation_hard.json`, `calibration`).
4. **Intervals:** 90%, bootstrapping teams (franchises, all seasons together).

## Checks

### The simulation #37 planned (`out/simulation.json`)

- **The world:** the real schedule, rosters and absences.
- **True values:** each tracked player's are drawn from his shrunk estimate and its uncertainty.
- **Per game:** his values are drawn around those, from a normal with his own game-to-game spread.
- **Team PAA:** the true loss from the missing players at a chosen `α`, with `b_paa` = 1 and `b_att` = 0 as #37 set them, plus the real leftover noise shuffled over all games.
- **Then** the same pipeline as the real fit, 100 times for each `α`.

| True `α` | Mean estimate | 90% of estimates | Interval covers the truth | Interval width | Rules out the other end |
|---|---|---|---|---|---|
| 0 | 0.04 | −0.26 to 0.32 | 83% | 0.56 | excludes 1 in 100% |
| 0.5 | 0.57 | 0.29 to 0.93 | 77% | 0.54 | excludes 0 in 95% |
| 1 | 1.10 (median 1.06) | 0.85 to 1.53 | 87% | 0.66 | excludes 0 in 100% |

**It's easier than the real data.** The real fit's `b_paa` is 0.57, not 1. `α` is a ratio over `b_paa`, so at the real signal its spread is nearly twice as large. Players' luck never reaches team PAA in it, so it can't show what the folds are for. Its noise is normal, and shuffled across all teams.

### The harder simulation (`out/simulation_hard.json`)

Added in review, after the real number was known. It differs from the planned one in four ways:

- **The real fit's coefficients are the truth:** `b_att` 0.063, `b_paa` 0.573.
- **Per-game values** are each player's true values plus one of his own real per-game deviations, drawn at random, so their shape is the real one, not a normal.
- **Luck reaches team PAA:** the team's PAA in a game moves with the luck of the players who play it, at the real slope (1.03 points of team PAA per point of a present player's PAA above his season mean).
- **Leftover noise** is shuffled within each franchise, and scaled up for the parameters the fit uses (and down so the total spread stays the real one).

Each league is fitted twice: as the real fit does (levels per fold) and with levels per team-season. Again 100 leagues for each `α`.

| True `α` | Mean (median) | 90% of estimates | Covers the truth | Interval width | Rules out the other end | `b_paa` (truth 0.57) |
|---|---|---|---|---|---|---|
| 0 | 0.03 (0.05) | −0.66 to 0.57 | 82% | 1.19 | excludes 1 in 77% | 0.52 |
| 0.5 | 0.62 (0.53) | 0.11 to 1.47 | 91% | 1.23 | excludes 0 in 46%, 1 in 30% | 0.50 |
| 1 | 1.08 (0.97) | 0.54 to 2.07 | 91% | 1.30 | excludes 0 in 94% | 0.57 |

- **The method still finds the truth on average,** but the intervals are about twice as wide as in the planned simulation, and wider than #37's bar of 1.
- **The corrected interval** (`summary.json`, `main_calibrated`) takes the real estimate, removes the simulation's median error at the nearest true `α` (−0.035 at 1), and spans the spread of its estimates there. That gives 1.08 (0.65 to 2.18).

**Levels per team-season leak, as expected.** In the same leagues, with levels per team-season instead of per fold:

| True `α` | `b_paa` (truth 0.57) | Median `α` |
|---|---|---|
| 0 | 0.91 | 0.10 |
| 0.5 | 0.91 | 0.37 |
| 1 | 0.97 | 0.65 |

A player's luck raises both his values and his team's level, which inflates `b_paa` and squeezes `α` toward small values: a true 1 reads 0.65, and a true 0.5 reads 0.37. The folds remove it.

### Placebo (`out/placebo.json`)

Each player's absences are moved to random games of the same team and season (same count), and the pipeline is rerun.

| Levels | Runs | `b_paa`: mean (90% of runs) | `b_net`: mean (90% of runs) |
|---|---|---|---|
| **Per fold (the real fit)** | 200 | −0.02 (−0.31 to 0.26) | −0.01 (−0.25 to 0.25) |
| Per team-season | 100 | **0.33 (0.10 to 0.55)** | 0.10 (−0.14 to 0.34) |

- **With levels per fold, nothing shows up where there's nothing to find.**
- **With levels per team-season, fake absences still "cost" a third of a player's PAA.** That's the leak in the real data: in the games a player plays, his luck lifts both his values and the team's season level.

### In what order these were run

- **Round 1** (the first commit, 9caaec2): the planned simulation and the first placebo were run before the real fit, but they're all in one commit, so the history can't show the order.
- **Round 2** (review): the harder simulation and both placebos are in commit 3edf92d, before the real fit was rerun (the next commit). The real number was known by then, from round 1.

## Results

| Fit | `b_paa` | `b_net` | `α` |
|---|---|---|---|
| **Main** | 0.57 (0.28 to 0.89) | 0.60 (0.38 to 0.83) | **1.04 (0.65 to 1.85)** |
| Levels per half season (absorbs drift within a season) | 0.61 | 0.59 | 0.96 (0.54 to 1.85) |
| Last 15 games of each finished season left out (tanking, rest) | 0.73 | 0.84 | 1.15 (0.79 to 1.86) |
| Values from the player's previous season | 0.38 (−0.05 to 0.79) | 0.59 | 1.57 (−1.68 to 5.54) |
| Levels per team-season (leaks, see *Checks*; for scale only) | 0.92 (0.67 to 1.19) | 0.71 | 0.77 (0.55 to 1.06) |

- **The robustness fits agree.** The previous-season one is too wide to say anything: only 71% of the absences are by players tracked the season before (the rest get that season's average), and roles change.
- **Team-season levels give 0.77,** in line with what the harder simulation says the leak does to a true `α` of 1 (it reads 0.65 there).
- **The prediction curve is the same fit, shown as how much it explains.** Hold out one season at a time, fit `b_att`, `b_paa` and `b_net` on the rest, and fit the levels, opponents, home and rest on the held-out season's own games. Absences then explain:
  - 1.25% of the team-game variance left after those, at `α = 1`;
  - 1.06% at `α = 0`.

  The best `α` is 1.1, and the curve is nearly flat from 0.75 to 1.5. Only the absence coefficients are out of sample, so this isn't independent agreement, and the gap between the two has no interval.

### Kinds of absence (exploratory, not in #37's plan)

Each kind with its own coefficients, in one fit:

| Kind | Absences | `b_paa` | `b_net` | `α` |
|---|---|---|---|---|
| Inside his stint | 11,484 | 0.71 (0.37 to 1.04) | 0.62 | 0.88 (0.50 to 1.62) |
| Moved | 8,922 | −0.02 (−0.63 to 0.61) | 0.88 | meaningless (`b_paa` ≈ 0) |
| Other edges | 6,652 | 0.39 (−0.38 to 1.10) | 0.35 | 0.89 (−3.74 to 5.49) |

And the absences inside a stint alone, the others left out: `b_paa` 0.86 (0.52 to 1.20), `b_net` 0.62 (0.37 to 0.91), **`α` 0.73 (0.44 to 1.19)**.

- **The main 1.04 blends kinds that behave differently.** When a player was traded, his team loses none of his PAA (it got someone back), but loses most of his NET. Why is unclear. That pulls the pooled `α` up.
- **The cleanest absences, injury and rest, read 0.73 to 0.88.** Both intervals include 1, so the decision doesn't change.

### Spells (exploratory, not in #37's plan)

Two separate fits, each splitting all absences in two by the length of the spell they're in:

| Fit | Absences in spells of | `b_paa` | `b_net` | `α` |
|---|---|---|---|---|
| Cut at 3 games | 1–3 games (5,079) | 0.80 (0.34 to 1.24) | 0.72 | 0.90 (0.39 to 2.07) |
| | over 3 games (21,979) | 0.47 (0.09 to 0.87) | 0.54 | 1.15 (0.49 to 3.26) |
| Cut at 10 games | 1–10 games (9,486) | 0.78 (0.44 to 1.11) | 0.84 | 1.08 (0.72 to 1.84) |
| | over 10 games (17,572) | 0.31 (−0.18 to 0.76) | 0.21 | 0.68 (−3.13 to 5.01) |

- **Over long spells, teams lose far less of everything,** PAA and NET alike. Long spells include the games before and after a trade.
- **Whether `α` itself changes with the spell's length is too wide to say.**

## Diagnostics

- **Passing and finishing separately** (`A` and `C` each with its own coefficient):
  - the passer's side reads 0.96 (0.27 to 2.52);
  - the finisher's side reads 1.12 (0.00 to 2.24).

  They agree, as a split that adds up to the basket's value needs them to.
- **By zone** (exploratory, not simulated):
  - rim and short twos: 1.39 (0.96 to 2.15);
  - long twos and threes: 0.06 (−0.74 to 1.11).

  Passes for jumpers are too wide to say, partly because their `f` is small and so moves little. Don't act on this split.

## Between seasons: inconclusive

A weaker second test, planned in #37:

- **Outcome:** each team's PAA per game next season.
- **Predictors:** its players' values from this season (raw season means, not shrunk), weighted by their share of the team's games next season.
- **Size:** 90 team-seasons.

| Fit | `b_paa` | `b_net` | `α` |
|---|---|---|---|
| As planned (a level per season) | 0.61 (0.50 to 0.74) | 0.14 (−0.18 to 0.49) | 0.23 (−0.29 to 0.79) |
| With a level per franchise too (not in #37's plan) | 0.28 (0.04 to 0.53) | 0.21 (−0.21 to 0.66) | 0.76 (−1.03 to 3.33) |

- **The planned fit excludes 1, but it doesn't hold up.** About half of its `b_paa` is lasting differences between franchises: good teams stay good, and their players have good PAA. With a level per franchise, only changes within a franchise count, and the interval runs from −1 to 3.3.
- **The values aren't shrunk here,** which *Method* says biases `α`. A correction for that noise, run in review (not in this repo), pushed the planned fit's `α` lower still.
- **A passer's NET isn't mainly his team's.** For players with one team in each of two seasons (`summary.json`, `carry_over`), NET carries over almost as well for the 114 who moved as for the 524 who stayed: correlation 0.82 against 0.89, slope 0.85 against 0.92. PAA carries over less well for both (correlation 0.60 and 0.61).
- **#31** (`research/trades/README.md`) leaned against `α = 1`: a finisher's assisted scoring mostly comes with him, and his effect on teammates' assists showed up only after offseason moves. That was about **how many** of a player's shots are assisted, not **what each pass is worth**. The main test's range (0.65 to 2.18) includes values below 1, as #31's lean would suggest, so the two don't conflict. Neither settles it.

## What would change at a lower `α`

PAA with assists per game, for qualified players, at `α` = 0.65 (the corrected interval's low end) against today's `α = 1`. #37 asked for this at the estimate, but 1.04 rounds to 1, which changes nothing, so it's shown at the low end instead. Full lists are in `out/summary.json`, `impact`.

| | 2025-26 | 2026-27 |
|---|---|---|
| Median rank move | 13 | 10 |
| Median change per game | 0.19 | 0.19 |
| Wembanyama | 81st → 48th | 39th → 19th |
| Davis | | 167th → 123rd |
| Giddey | 17th → 37th | 34th → 105th |
| Trae Young | | 8th → 17th |

## Departures from #37

- **The harder simulation and the corrected interval.** Both were added in review, after the real number was known. #37's own simulation set `b_paa` = 1, about twice the real signal.
- **Coverage.** #37 asked for intervals covering the truth about 90% of the time. The planned simulation's covered 77% to 87%, a miss at `α` = 0.5. The harder one's covered 82% to 91%, a miss at `α` = 0.
- **The impact** is shown at the corrected interval's low end, not at the estimate, since the estimate rounds to 1.
- **Exploratory parts,** none simulated: zones, spells, kinds of absence, team-season levels, carry-over, and franchise levels between seasons.
- **The order of the checks** can't be seen in round 1's history (see *Checks*).

## Other things the fit says (not #37's question)

- **A team loses only part of a missing player's PAA:** 0.57 on average, but that blends the kinds of absence. It's about 0.7 to 0.86 for injury and rest, 0.4 at other edges, and about 0 when he was traded, since the team got a player back.

  That's about PAA itself, not the split, and it affects every player alike. A separate issue if it's worth following.
- **His attempts are replaced by worse ones:** 0.063 points per attempt below average (`b_att`, 0.048 to 0.077).

## Limits

- **Whole games only.** A player who played hurt, or left early, counts as present.
- **Absences aren't random:** injuries, rest and trades.
  - Rest days for both teams are in the model.
  - Folds are random games, so levels per fold don't absorb drift within a season. Half-season levels do, and barely move `α`.
  - The last 15 games of each season (tanking) are left out in another check, which doesn't move `α` much either.
  - One `b_paa` and one `b_net` cover all kinds of absence, which behave differently (see *Kinds of absence*).
- **`f` is today's,** worked out from the last two seasons, for all four.
- **The simulations** keep each player's true values fixed for the season (no role changes), and model a missing player's replacement only through `b_att`.
- **Absences mostly come from long spells** (65% are in spells over 10 games), and those say the least about `α`.
