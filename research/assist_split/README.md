# How much of the pass's extra value should the passer get? (#37)

## In plain words

**The question.** Jokić passes, Gordon dunks: 2 points. Part of that basket is down to the pass, because assisted shots go in more often than unassisted ones. `f` measures how much more. At the rim `f` is 0.217, so about 0.43 of the 2 points comes from the pass. Today the page gives Jokić all 0.43 and Gordon the rest. How much of that slice should the passer get? Call his share `α`:
- **`α = 1`** is today's page.
- **`α = 0`** gives the whole slice to the shooter, which is plain PAA.

**Why it's hard to test.** However you split the slice, the team's total doesn't change, so a game where everyone plays can't tell you. It only shows when a player is missing. If passers are worth more than their own shooting says, a team without its passer should do worse than his shooting alone predicts.

**How it was tested.**
- **The data:** 8,034 team games, with 27,058 cases of a regular player missing.
- **The comparison:** in each of those games, how much worse the team scored, against what each `α` says the missing player was worth.
- **Two safeguards:**
  - A player's value for a game comes only from his other games, so a lucky night isn't counted twice.
  - Values based on few games get pulled toward the average.

**Checks that the method works.**
- **Made-up seasons with a known answer:** the method lands near it, though with a wide spread.
- **Absences moved to random games:** the method finds nothing, as it should.

**The answer.**
- **The best guess is about 1:** the passer gets about all of the slice.
- **The data only narrow it down roughly:** to somewhere between about 0.4 and 1.9, depending on the method. (Above 1 would mean a pass is worth even more than `f` says; #37's rule keeps any change between 0 and 1.)
- **Today's "all of it" is inside that range, so the page stays as it is.**
- **"None of it" isn't inside it.** If passers really earned nothing extra, a result this high would turn up only a few times in a hundred at most. That's in this game-to-game test; the weaker season-to-season test can't rule it out.

**What it can't tell you.**
- **Whether the passer should get half of the slice or all of it.**
- **The cleanest cases lean a little lower.** For players out injured or resting, it's about 0.7 to 0.9, and 1 is still inside their range.

## How to run it

From the repo root:

- `python -m research.assist_split.assist_split sim-plan` writes `out/simulation.json` (the simulation #37 planned);
- `... sim` writes `out/simulation_hard.json` (the harder one the review asked for);
- `... sim-grid` writes `out/simulation_grid.json` (the harder one's estimates over a grid of true `α`, about 2 minutes on 12 cores);
- `... placebo` writes `out/placebo.json`;
- `... real` writes `out/summary.json` (it reads `simulation_grid.json` for the interval by inversion).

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

**Consistent with today's split. The data narrow `α` only roughly, to about 0.4 to 1.9 depending on the method, and the page stays at `α = 1`.**

- **The estimate:** 1.04, with a bootstrap 90% interval of 0.65 to 1.85.
- **The interval by inversion** (not in #37's plan, see *Departures*): the true values of `α` whose middle 90% of estimates in the harder simulation holds 1.04 run from **0.37 to 1.53**.
  - It sits lower than the bootstrap interval because the estimates are skewed right.
  - For example, a true `α` of 0.5 gives an estimate of 1.04 or more 9% of the time.
  - It holds `b_paa` fixed at 0.573. At other values inside `b_paa`'s own interval it moves: about 0.2 to 1.65 at 0.45, and 0.51 to 1.42 at 0.70. Fieller's interval, which allows for `b_paa`'s uncertainty, gives 0.66 to 1.94 (review round 3). Simulation noise moves the low end too (0.37 to 0.43).
- **#37's rule, as written, keeps the page.**
  - Its power check was the planned simulation. That simulation's intervals were 0.54 to 0.66 wide, inside the bar of 1, so the check passed.
  - The real interval includes 1, so the page stays at `α = 1`.
- **The harder simulation would trigger #37's "can't tell" bar:** its intervals are 1.2 to 1.3 wide. Under that reading the page stays too.
- **"Can't tell" here doesn't mean that 0 and 1 look alike.**
  - In the harder simulation, a true `α` of 0 gives an estimate of 1.04 or more in 0.6% of leagues. So plain PAA fits badly **in this game-to-game test**. The between-seasons test can't rule it out.
  - What the data can't do is choose between about a third and all of it.
- **The robustness fits read a little lower,** and all of them include 1:
  - values recalibrated on the real data: 0.93 (0.61 to 1.63);
  - absences inside a player's stint: 0.88 with the other kinds in the same fit, 0.73 on their own (see *Kinds of absence*).

## Data

- **Seasons:** play-by-play for 2023-24, 2024-25 and 2025-26 (regular season), and 2026-27 through 4 Dec.
- **Team games:** 8,034.
- **Played:** a player played a game if the play-by-play names him in it (any play, or a substitution). There are no minutes, so everything is per game.
- **Tracked players:** at least 10 games for a team in a season, and at least 6 attempts per game there. That gives 1,129 player-seasons.
- **Absent:** a tracked player is absent from every game of that team and season he doesn't play in. That gives 27,058 absences, and 7,049 team games have at least one. They come in three kinds:
  - **inside his stint** (11,484): between his first and last game for the team, so injury or rest;
  - **moved** (8,922): before he joined or after he left, in a season where he played for another team, so trades mostly;
  - **other edges** (6,652): before his first game or after his last, without another team, so signings, waivers, or injuries at the start or end of the season.

## Method

1. **Model**, one row per team game:

   `team PAA = level + opponent-season + home + rest days (both teams) − Σ_absent (b_att × ATT + b_paa × PAA + b_net × NET)`

   and **`α = b_net / b_paa`**. One `b_paa` and one `b_net` cover all three kinds of absence.
2. **No leakage.** Games are split into 5 folds at random. A player's values for a game come only from his games in the other folds, and the team's level is fitted within each fold.

   Otherwise his luck in the games he played would raise both his values and his team's level in those games. The placebo and the harder simulation show that this happens, and how much (see *Checks*).
3. **Shrinkage.** Values are shrunk toward the tracked players' average, per season, with attempts, PAA and NET shrunk jointly.

   Without it, noise would shrink `b_paa` more than `b_net` (PAA is much noisier from game to game), and inflate `α`.

   **They're calibrated for most players, but shrunk too little for the fringe players behind edge absences.**
   - **In the harder simulation:** regressing the absent players' true values on their shrunk ones gives slopes of 0.97 to 1.02, with cross terms within ±0.07 (`simulation_hard.json`, `calibration`). That holds almost by construction, since the simulation draws true values from the shrinkage's own model.
   - **On the real data** (`summary.json`, `calibration_real`): each player game's values are regressed on the player's shrunk values for its fold.
     - Per game played, the slopes are 1.00, 0.98 and 1.01 for attempts, PAA and NET.
     - Weighted by absences, PAA's slope is **0.88 (0.79 to 0.96)**, and NET's is 1.01.
     - By kind of absence, PAA's slope is 1.01 inside a stint, 0.82 for moved players and **0.58 at other edges**.
   - **A robustness fit:** refitting with each value replaced by what the real data say it predicts gives `α` 0.93 (see *Results*).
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

**It's easier than the real data in four ways:**
- The real fit's `b_paa` is 0.57, not 1. `α` is a ratio over `b_paa`, so at the real signal its spread is nearly twice as large.
- Players' luck never reaches team PAA in it, so it can't show what the folds are for.
- Its noise is normal.
- The noise is shuffled across all teams.

### The harder simulation (`out/simulation_hard.json`, `out/simulation_grid.json`)

Added in review, after the real number was known. It differs from the planned one in four ways:

- **The real fit's coefficients are the truth:** `b_att` 0.063, `b_paa` 0.573.
- **Per-game values** are each player's true values plus one of his own real per-game deviations, drawn at random, so their shape is the real one, not a normal.
- **Luck reaches team PAA.** The team's PAA in a game moves with the PAA luck of the players who play it, at the real slope: 1.03 points of team PAA per point of a present player's PAA above his season mean.
  - It leaves out NET luck. On the real data a present player's NET above his mean moves team PAA too, since his assist credit comes with his teammates' makes.
  - The per-fold fit can't be reached by luck either way. But the simulated leak below inflates only `b_paa`, while the real placebo inflates `b_net` too.
- **Leftover noise** is shuffled within each franchise. It's scaled up for the parameters the fit uses, and down so the total spread stays the real one.

Each league is fitted twice: as the real fit does (levels per fold) and with levels per team-season. Again 100 leagues for each `α`, each with a bootstrap interval:

| True `α` | Mean (median) | 90% of estimates | Covers the truth | Interval width | Rules out the other end | `b_paa` (truth 0.57) |
|---|---|---|---|---|---|---|
| 0 | 0.03 (0.05) | −0.66 to 0.57 | 82% | 1.19 | excludes 1 in 77% | 0.52 |
| 0.5 | 0.62 (0.53) | 0.11 to 1.47 | 91% | 1.23 | excludes 0 in 46%, 1 in 30% | 0.50 |
| 1 | 1.08 (0.97) | 0.54 to 2.07 | 91% | 1.30 | excludes 0 in 94% | 0.57 |

- **The method finds the truth in the median.** The mean runs high, because the estimates are skewed right.
- **The intervals are about twice as wide** as in the planned simulation, and wider than #37's bar of 1.

**The interval by inversion** (`simulation_grid.json`): the same harder simulation at each true `α` from 0 to 2, in steps of 0.1, with 500 leagues each and point estimates only.

| True `α` | Median estimate | 90% of estimates | Estimates of 1.04 or more |
|---|---|---|---|
| 0 | 0.05 | −0.54 to 0.52 | 0.6% |
| 0.3 | 0.34 | −0.11 to 0.86 | 2.2% |
| 0.4 | 0.45 | −0.01 to 1.15 | 6.6% |
| 0.5 | 0.58 | 0.11 to 1.19 | 9.4% |
| 1 | 1.07 | 0.56 to 1.93 | 54% |
| 1.5 | 1.59 | 1.02 to 2.99 | 94% |
| 1.6 | 1.69 | 1.10 to 3.00 | 97% |
| 2 | 2.13 | 1.43 to 4.11 | 99.6% |

- **How it works:** it keeps every true `α` whose 90% range holds the real 1.04, interpolating between grid points. That gives **0.37 to 1.53** (`summary.json`, `main_inverted`).
- **Why it's lower than the bootstrap interval:** the estimates are skewed right, so the possible truths stretch further below 1.04 than above it.

**Levels per team-season leak, as expected.** In the same 100 leagues per `α`, with levels per team-season instead of per fold:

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

Only the commit order is shown.

- **First version** (9caaec2): the planned simulation and the first placebo were run before the real fit. But they're all in one commit, so the history can't show the order.
- **After review round 1:**
  - The harder simulation and both placebos were committed (3edf92d) before the real fit's new output (1c03cc8).
  - The rerun was probably started before that commit.
  - The real number was known from the first version anyway.
- **After review round 2:** the grid simulation was committed (29f197e) before the real fit was rerun. Its output is in the next commit.

## Results

| Fit | `b_paa` | `b_net` | `α` |
|---|---|---|---|
| **Main** | 0.57 (0.28 to 0.89) | 0.60 (0.38 to 0.83) | **1.04 (0.65 to 1.85)** |
| Values recalibrated on the real data (see *Method*; the interval leaves out the calibration's own noise) | 0.66 (0.33 to 1.01) | 0.61 | 0.93 (0.61 to 1.63) |
| Levels per half season (absorbs drift within a season) | 0.61 | 0.59 | 0.96 (0.54 to 1.85) |
| Last 15 games of each finished season left out (tanking, rest) | 0.73 | 0.84 | 1.15 (0.79 to 1.86) |
| Values from the player's previous season | 0.38 (−0.05 to 0.79) | 0.59 | 1.57 (−1.68 to 5.54) |
| Levels per team-season (leaks, see *Checks*; for scale only) | 0.92 (0.67 to 1.19) | 0.71 | 0.77 (0.55 to 1.06) |

- **The robustness fits agree.** The previous-season one is too wide to say anything:
  - only 71% of the absences are by players tracked the season before (the rest get that season's average);
  - roles change from one season to the next.
- **Team-season levels give 0.77,** in the direction the harder simulation says the leak goes (a true 1 reads 0.65 there; the two aren't like for like, since the simulation leaves out NET luck).
- **The prediction curve is the same fit, shown as how much it explains.**
  - **How:** hold out one season at a time. On the other seasons, fit `b_att` and one coefficient on `PAA + α × NET`, for each `α`. The levels, opponents, home and rest are fitted on the held-out season's own games.
  - **What absences explain,** as a share of the team-game variance left after those:
    - 1.25% at `α = 1`;
    - 1.06% at `α = 0`.
  - **The best `α` is 1.1,** and the curve is nearly flat from 0.75 to 1.5.
  - **Not independent agreement:** only the absence coefficients are out of sample, and the gap between the two shares has no interval.

### Kinds of absence (exploratory, not in #37's plan)

Each kind with its own coefficients, in one fit:

| Kind | Absences | `b_paa` | `b_net` | `α` |
|---|---|---|---|---|
| Inside his stint | 11,484 | 0.71 (0.37 to 1.04) | 0.62 (0.35 to 0.91) | 0.88 (0.50 to 1.62) |
| Moved | 8,922 | −0.02 (−0.63 to 0.61) | 0.88 (0.31 to 1.49) | meaningless (`b_paa` ≈ 0) |
| Other edges | 6,652 | 0.39 (−0.38 to 1.10) | 0.35 (−0.06 to 0.89) | 0.89 (−3.74 to 5.49) |

**The absences inside a stint on their own,** with the others left out:
- `b_paa` 0.86 (0.52 to 1.20);
- `b_net` 0.62 (0.37 to 0.91);
- **`α` 0.73 (0.44 to 1.19)**.

- **The main 1.04 blends kinds that behave differently.**
  - When a player was traded, his team loses about none of his PAA, within a wide range. But it loses most of his NET. Why is unclear.
  - That pulls the pooled `α` up.
- **At other edges, `b_paa` of 0.39 is pulled down** by values that are too spread out for those players (calibration slope 0.58, see *Method*). So the real figure is likely higher.
- **The cleanest absences, injury and rest, read 0.73 to 0.88.** Their values are calibrated (slope 1.01). Both intervals include 1, so the decision doesn't change.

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

- **The planned fit excludes 1, but it doesn't hold up.**
  - About half of its `b_paa` is lasting differences between franchises: good teams stay good, and their players have good PAA.
  - With a level per franchise, only changes within a franchise count, and the interval runs from −1 to 3.3.
- **The values aren't shrunk here,** which *Method* says tends to inflate `α`.
- **A passer's NET isn't mainly his team's.** Take players with one team in each of two seasons (`summary.json`, `carry_over`):
  - NET carries over almost as well for the 114 who moved as for the 524 who stayed: correlation 0.82 against 0.89, slope 0.85 against 0.92.
  - PAA carries over less well for both (correlation 0.60 and 0.61).
- **#31** (`research/trades/README.md`) leaned against `α = 1`.
  - Its finding: a finisher's assisted scoring mostly comes with him, and his effect on teammates' assists showed up only after offseason moves.
  - That was about **how many** of a player's shots are assisted, not **what each pass is worth**.
  - The main test's range (about 0.4 to 1.9) includes values below 1, as #31's lean would suggest, so the two don't conflict. Neither settles it.

## What would change at a lower `α`

PAA with assists per game, for qualified players, at `α` = 0.35 against today's `α = 1`. 0.35 is the low end of the interval by inversion, rounded to 0.05. #37 asked for this at the estimate, but 1.04 rounds to 1, which changes nothing, so it's shown at the low end instead. Full lists are in `out/summary.json`, `impact`.

| | 2025-26 | 2026-27 |
|---|---|---|
| Median rank move | 25 | 19 |
| Median change per game | 0.36 | 0.35 |
| Wembanyama | 81st → 27th | 39th → 10th |
| Davis | | 167th → 95th |
| Cunningham | 15th → 117th | 15th → 72nd |
| Giddey | 17th → 116th | 34th → 193rd |
| Trae Young | | 8th → 56th |

## Departures from #37

- **The harder simulation and the interval by inversion** were added in review, after the real number was known. #37's own simulation set `b_paa` = 1, about twice the real signal.
  - The first corrected interval after review round 1 (1.08, 0.65 to 2.18) applied the simulation's spread the wrong way round. It's gone.
- **#37's width bar.** #37 applied it to its own simulation, which passed. Applied to the harder one, it would say "can't tell". The page stays either way.
- **Coverage.** #37 asked for intervals covering the truth about 90% of the time.
  - The planned simulation fell short at every `α`: 83%, 77% and 87%.
  - The harder one fell short at `α` = 0 (82%), and was on target at 0.5 and 1 (91%).
- **The impact** is shown at the low end of the interval by inversion, not at the estimate, since the estimate rounds to 1.
- **Exploratory parts:**
  - zones, spells, kinds of absence, team-season levels, carry-over, franchise levels between seasons, and the real-data calibration with its recalibrated fit;
  - only team-season levels were simulated, in the harder simulation.
- **The order of the checks** shows only in the commits (see *Checks*).

## Other things the fit says (not #37's question)

- **A team loses only part of a missing player's PAA:** 0.57 on average, but that blends the kinds of absence.
  - For injury and rest, it's about 0.7 to 0.86.
  - At other edges, it's 0.4, pulled down by values that are too spread out there.
  - When he was traded, it's about 0, within a wide range, since the team got a player back.

  That's about PAA itself, not the split, and it affects every player alike. A separate issue if it's worth following.
- **His attempts are replaced by worse ones:** 0.063 points per attempt below average (`b_att`, 0.048 to 0.077).

## Limits

- **Whole games only.** A player who played hurt, or left early, counts as present.
- **Absences aren't random:** injuries, rest and trades.
  - Rest days for both teams are in the model.
  - Folds are random games, so levels per fold don't absorb drift within a season. Half-season levels do, and barely move `α`.
  - The last 15 games of each season (tanking) are left out in another check, which doesn't move `α` much either.
  - One `b_paa` and one `b_net` cover all kinds of absence, which behave differently (see *Kinds of absence*).
- **Fringe players' values are shrunk too little** (see *Method*). The recalibrated fit corrects for it on average.
- **`f` is today's,** worked out from the last two seasons, for all four.
- **The simulations have gaps:**
  - they keep each player's true values fixed for the season (no role changes);
  - they model a missing player's replacement only through `b_att`;
  - they leave out NET luck.
- **Absences mostly come from long spells** (65% are in spells over 10 games), and those say the least about `α`.
