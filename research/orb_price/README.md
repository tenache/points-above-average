# The price of an offensive rebound (#52)

Pre-registration: everything below "Results" is fixed before the simulation or the real data runs. Nothing here changes the page; if s holds, the page change is its own PR.

## The question

#48 settled what an offensive rebound is worth to the team: a new play, about 1.05 points. It didn't settle how much of that the rebounder earned. The page shows OReb+ / g since #51: (orb − e·chances) / games, in boards. To put it in points, in the third column (PAA + assists + offensive rebounds), it needs **s**: of a player's offensive rebounds above average, the share his team wouldn't have got with an average player in his place. The term would be #48's rule B:

s·L·(orb − e·chances)

Two questions, both answered here or "can't tell":
1. **What is s?**
2. **Does one s fit everyone?** If bigs take boards from bigs while a guard's rare board is all extra, no single s fits, and one s on the page is a guess however well it's measured.

## Already seen, so this isn't blind

- #49's games-missed check: 0.64 [0.45, 0.86]. It leans toward 1 when backups take too, so it was withdrawn.
- A 2015 lineup study on APBRmetrics (https://apbr.org/metrics/viewtopic.php?f=2&t=8844) reports a slope of 0.62 for offensive rebounds.
- What s would do to the page, on the live page of 2026-12-08 (PAA + assists, 254 qualified players): at s = 1, Diabaté #93 → #4 and Dončić #3 → #20; at s = 0.45, #15 and #7. Curry stays #1 either way.
- **No eye-test veto** (Thomas, 2026-12-08): our eye test is mostly who's a star, so it doesn't decide a measured share. If s holds, it goes on the page whatever names it moves, and the movers are listed.

## Data

- **Games:** the 1,566 cached games the lineups were checked on (#54): 2025-26 (1,230) and 2026-27 through 2026-12-06 (336).
- **Lineups:** from `research/lineups` (#54). Its 33 excluded game-quarters are left out, for both teams.
- **Units:** each reboundable miss, as the page counts them (#51): a miss that ends in an offensive or defensive rebound row, a player's or the team's, except the formality after a missed free throw that isn't the last of its trip, or a missed technical, flagrant or clear-path one. The lineups are the ones on the floor at the rebound row.
- **Garbage time out:** misses in the 4th quarter or overtime with the margin above 20 points, from the page's score column at the miss.
- **Y** = 1 if a player of the shooting team gets the offensive rebound; 0 for a team offensive rebound or any defensive rebound. Team offensive rebounds count as chances with Y = 0, as in the page's e.
- **Bigs:** C or PF on Basketball-Reference's season totals page, for that season (positions come from outside the data). The 2025-26 totals page is fetched once for this.
  - A traded player has one row per team plus a total row: his position is the total row's.
  - A combined position (say "C-PF") counts by its first.
  - A player with no row counts with the rest; how many there are is reported.

## Method

**Halves.** The games, sorted by id, alternate between half A (even positions) and half B (odd). Each player gets a rate in each half.

**Rates.** A player's excess rate in a half, x_i = (his offensive rebounds − e·his chances) / his chances, where his chances are his team's units with him on the floor in that half and e is the league's player offensive rebounds per unit. A player with no chances in a half counts as average (0) there. For the opponent, the same with defensive rebounds: z_i is a defender's defensive rebounds minus the league's rate per unit, per opponent unit with him on the floor.

These rates count units on the floor, without garbage time or the excluded quarters. The page's excess counts minutes × the team's misses per minute over every game. So the slope prices one excess and the page multiplies another, a gap of the same kind as shot mix. The chance-weighted correlation between the two per-player excesses is reported.

**The slope.** For each unit, x = the sum of x_i over the shooting team's five, and z = the sum of z_i over the defending five. Within team-season (fixed effects: every sum below is demeaned within team-season), by two-stage least squares:
- regressors: x and z from the same half as the unit;
- instruments: x and z from the other half;
- both directions (units in half B with rates from A as instruments, and the reverse) pooled in one estimate.

**s** = the coefficient on x. The other half's rates carry none of the unit's own boards, which removes the mechanical link (a player's boards are in both Y and his own rate), and the instrument corrects the noise in the rates. The team-season effects take out how hard a team crashes, so the slope comes from swaps within a team: him against whoever else plays. Because e is the same for every player and there are always five on the floor, e cancels within team-season, for x as a whole. *(As built, each half's units are demeaned on their own, so the fixed effects are team-season × half, slightly more than team-season. Harmless.)*

**Interval.** 1,000 bootstrap reps. Each rep resamples games with replacement within each half, recomputes every player's rates from the resampled games, and recomputes the slope. Both teams' units in a game move together. The 95% interval is the 2.5th and 97.5th percentiles.

**Weak-instrument guard.** The within-team reliability of x, cov(x same half, x other half) / var(x other half), pooled over both directions. Reported for x, and for the bigs' and the rest's parts below.

**One-s test.** x is split into the bigs' part (the sum over the five who are bigs) and the rest's part. The same 2SLS with both parts (and z) as regressors, and their other-half versions as instruments, gives s_big and s_rest. One s fits if the bootstrap 95% interval of s_big − s_rest lies within ±δ. Both parts are sums of excess rates, never raw rates: the number of bigs on the floor changes from lineup to lineup, so e doesn't cancel in the split, and raw rates would leave out a term e·(s_big − s_rest)·(bigs on the floor) that biases both slopes exactly when they differ.

**δ** is Thomas's call, made after the simulation and before the real run, with the test's power in the simulation next to it. My recommendation will be the smallest δ that qualifies (decision rule, step 4).

**Shot mix (sensitivity, not used).** The primary estimate leaves the kind of miss out, so the slope and the page price the same raw excess. As a check, the miss type goes in as a covariate (free throw; three; two at the rim or within 4 ft; two from 5–14 ft; two from 15 ft or more; two with no distance), with each player's expectation by type (e per type × his chances of that type). A gap above 0.1 between the two estimates gets a line here and, if s goes on the page, in *How it works*.

**Cross-check (reported, not a gate).** The game-level slope from wK's draft, with the same halves, team-season effects, instrument and bootstrap: per team-game, Y = player offensive rebounds per unit, x = the sum over the team's players of (his units / the team's units) × his excess rate.

## Simulation (runs first)

Made-up data at the real size: two seasons, one of 1,230 games and one of 336 (about 22 a team), 30 teams. Played minute by minute, with about one reboundable miss per team per minute.

**Rotations.** Each team has 13 players: 5 starters, 5 bench, 3 deep bench.
- The starters open the 1st and 3rd quarters and close the 2nd and 4th; bench units play in between, each position's change at its own minute (starters about 32–36 minutes, bench 12–20).
- A third of the teams start two bigs.
- Absences on top: each player misses some games; the next player at his position moves up.
- Defenders matter too: each player has a defensive-rebound ability, and the five defenders' summed excess lowers the offense's chance by 0.3 times that sum (defensive boards come mostly from teammates). The defensive rebound goes to a defender in proportion to his ability, or to the team.

**Abilities** by position, so the league's e and the team's rate per miss are close to the real ones (e ≈ 0.047, about 0.24 a miss for the team): guards low, wings middling, PFs higher, centers highest (some stars near 0.17).

**Worlds.**
- **One s (pass/fail):** each player on the floor shifts his teammates' rates by −(1 − s)·(ability − e) in total, spread in proportion to their rates, every rate kept within [0, 1]. A below-average guard gives to his teammates. The team's chance is then 5e + s·Σ(ability − e). Six worlds: s = 0, 0.5 and 1, each with normal backups and with strong backup centers.
- **s varies (the estimator isn't graded here; its gap from the truth is reported):**
  - only the star takes (#49's world): each team's best rebounder takes with s = 0.5, and nobody else takes or gives;
  - bigs take, the rest don't: bigs (PF and C) take with s = 0.5, spread in proportion to their teammates' rates, so mostly from another big when there is one; guards and wings take and give nothing (s = 1 for them). This is the world the one-s test has to catch (decision rule, step 4).
  - bigs take only from bigs: with s = 0.5, a big takes only from the other bigs on the floor, so a lone big takes nothing; guards and wings take and give nothing. Likely the real mechanism, and one the bigs-against-the-rest test can't see, since a player's s depends on who else is on the floor, not on his group. It shows what one s on the page costs there.

**The truth** in each made-up dataset is the best single s: s_true = Σ w_i·g_i·x_i / Σ w_i·x_i², a weighted slope through the origin, with w_i = player i's chances. x_i is his expected excess rate as measured (after his teammates' takes), and g_i is the expected change in his team's offensive rebounds per chance with an average player in his place (rate e, taking and giving nothing), computed exactly from the probabilities, with no draws.

**Group truths.** The same formula within each group gives the bigs' truth and the rest's. They needn't be equal even in a one-s world (measured x is after teammates' takes, and guards give to bigs), and if the one-s test fails there, they tell bias from noise.

**Pilot first: the one-s test's power.** Before the rest is built, the s = 0.5 one-s world runs on 10 datasets, measuring only the width of the test's interval for s_big − s_rest. With the estimate centred on 0, passing ±δ in 80% of datasets needs an interval at most about 1.2·δ wide: 0.36 for δ = 0.3. If the median width is above 0.36, no δ can qualify, and **Thomas chooses**, before anything else is built or any real data runs:
- "can't tell", and the page keeps the boards column; or
- more seasons. Each is about 1,230 more games to fetch, play-by-play and box score, at the site's polite rate. The simulation then grows to the same size.

**Runs.** 100 datasets per one-s world and 50 per report-only world, each with the bootstrap (200 reps in the simulation for time; 1,000 on the real data). These counts are confirmed after timing one dataset; a change gets a dated note. The game-level cross-check runs on the same datasets.

**The whole decision rule runs on every dataset,** not only the estimator, at each candidate δ. Per world:
- the share of datasets ending in each branch: weak instrument, one s fails, s = 1 (rule 1), the lower end, "can't tell";
- the s that would go on the page, next to the truth. The lower-end rule is cautious by design: in the s = 1 worlds, an interval usually wider than 0.5 puts the lower end, well below 1, on the page. That cost is shown before δ is picked;
- the reliability of x, next to the guard's 0.3.

**Speed.** Units with the same game, offensive five and defensive five are collapsed into cells (n units, ΣY). x, z and their instruments are constant inside a cell, so the 2SLS weighted by n is exactly the unit-level one. For the shot-mix check, cells are also split by miss type, since the covariate varies inside a five-against-five stretch. The bootstrap re-sums per-game, per-player counts instead of re-reading units.

## Decision rule

**Before the real run:**
1. **Lineups** passed their own check (#54), with the 33 game-quarters left out as decided in #57. (`research/lineups/out/check.json` says `"passes": false`, because "exactly five" fails in 17 games with page errors.)
2. **The pilot** (above): if no δ can qualify, Thomas chooses between "can't tell" and more seasons.
3. **The estimator, in every one-s world:** the mean estimate within 0.05 of the mean truth, and the 95% interval covering the dataset's truth in at least 90% of datasets. If it fails: "can't tell". The report-only worlds give the gap between the estimate and their truth.
4. **The one-s test:** its pass rate at δ = 0.1, 0.2 and 0.3 in every world. A δ qualifies if the test passes in at least 80% of datasets in every one-s world and fails in at least half of the "bigs take, the rest don't" datasets. If no δ qualifies, the test is too weak at the real size: "can't tell".
5. **Thomas picks δ,** seeing for each candidate the pass rates and what goes on the page in each world.

A bug the simulation finds gets fixed. A change of method gets a dated note in this README before the simulation reruns, and the simulation still runs before any real data.

**On the real data, in order:**
1. **Weak instrument:** the reliability of x below 0.3 → "can't tell".
2. **One s:** the interval of s_big − s_rest not within ±δ → "can't tell".
3. **s:**
   - The interval at most 0.5 wide and including 1 → s = 1 (#48's rule 1, the plain value).
   - Otherwise, its lower end above 0 → s = that lower end (Thomas's rule from #48: the least the numbers say).
   - Otherwise → "can't tell".
   - s is capped at 1. Above 1 would mean a player creates boards for his teammates, a different claim with its own check.
4. **Where s goes:** only the third column, PAA + assists + s·L·(orb − e·chances) / games, using the page's chances and e. PAA and PAA + assists don't change. The movers are listed; no eye-test veto, and no rule C after seeing the names.

**"Can't tell"** keeps what we have: the boards column, and a line in *How it works* saying what was tried.

## Results

### The pilot (2026-12-08): too wide

`python -m research.orb_price.run pilot` (`out/pilot.json`): the s = 0.5 one-s world, 10 made-up datasets, 200 bootstrap reps each. Each dataset has 1,560 games and about 149,000 units. The team's rate is 0.244 a miss, and e = 0.049 (the real e is 0.047).

- **The interval for s_big − s_rest has a median width of 0.89** (sorted: 0.73, 0.79, 0.82, 0.84, 0.86, 0.92, 0.97, 0.99, 1.16, 1.48). Passing ±0.3 needs 0.36 or less, so no δ can qualify.
- **Why:** the rest's part (guards and wings) varies little within a team. Its reliability is 0.49–0.63, against 0.87–0.92 for the bigs' part and 0.81–0.87 for x as a whole.
- **What more data would take:** the width falls with the square root of the data, so (0.89 / 0.36)² ≈ 6 times as many games are needed, about 7–8 seasons in all.
- Each dataset takes about 1 s to make and 2 s to fit with its 200 reps, so the full simulation's counts hold.
- **This is the simulator's width, not a forecast.** Every simulated five has a PF and a C, so always two bigs, and the guards' and wings' ranges are narrow. Real lineups go small and real wings vary more, so in real games the rest's part may vary more, and fewer seasons might do. That doesn't change the answer: step 3 fails on the bias at any size (below).

Under the decision rule (step 2), **Thomas chooses: "can't tell", or more seasons.**

### Seen on the way (not part of the pilot's rule)

The estimate of s itself misses the truth, by more than step 3's 0.05:
- **s = 0.5 world** (the pilot's 10 datasets): 0.535 on average (sd 0.046), against a truth of 0.424. That's +0.11, and +0.20 without the opponent term.
- **s = 1 world** (`python -m research.orb_price.run s1`, 4 datasets, `out/s1.json`): 0.882, against 1.002. That's −0.12. Without the opponent term it's 0.986.
- **The opponent term is the cause in the s = 1 world.** `python -m research.orb_price.run checks` (`out/checks.json`), one dataset (seed 11): 0.847 with the defenders' measured rates, 0.991 without the term, 1.039 with their true abilities, against a truth of 1.003. A defender's measured rebounding depends on the offences he faces, and starters face starters, so the other half's rates don't fix it. In the s = 0.5 world the same three give 0.542, 0.590 and 0.630, against 0.423: there the measured term only hides part of the next gap, by accident.
- **In the s = 0.5 world the estimator finds its own target, and that target isn't the truth.** The same checks, with no defence effect at all (seed 7):

  | | s = 0.5 | s = 1 | s = 0 |
  |---|---|---|---|
  | The truth | 0.427 | 1.000 | 0.000 |
  | The estimator | 0.601 | 1.010 | −0.044 |
  | No draws: each cell's expected boards on the five's expected measured excess, same fixed effects | 0.608 | 1.000 | 0.000 |
  | No draws, on the five's abilities | 0.500 | 1.000 | 0.000 |

  The noise correction works (0.601 against 0.608), so the gap to 0.427 is in what the slope measures. Measured excess is stretched by position: centres gain from the guards' gifts, and guards lose to the centre's takes. The truth is a slope across players, against an average player. The estimator's slope comes from swaps within a team, mostly at the same position. The two agree where nobody takes (s = 1). At s = 0 the estimator gives −0.044 against 0: small, but not nothing. Found in wK's review of the pilot.
- More seasons narrow intervals but don't move a bias. Fixing it would take a new method, for example rating offence and defence together, with its own pre-registration.

### Thomas's choice (2026-12-08): the plain value, s = 1

Step 3 fails at any size, so more seasons were off the table, and the pre-registered answer was "can't tell" (the boards column only). After the result, Thomas chose the plain value instead: **s = 1**. Every offensive rebound above average counts as the player's own, the same simplification PAA makes for points (an average player with the same plays is the comparison, and teammates' spillover is left out). The ethos's line for it: "every multiplier is earned by data; the default is the plain value". No multiplier below 1 was earned here.

- The third column is PAA + assists + L × OReb+ / g, with L the points per play (0.985 this season), not per possession: the putback's points are already in its shooter's PAA.
- *How it works* says the assumption in a line: every offensive rebound above average counts as his own, as PAA does for points, though rebounding is partly shared and some would have gone to his teammates. No number for how many: the 2015 study's is a lineup slope, which this research shows can't give the share, even with team effects and a noise correction (wK, review of #60).
- Where it's most likely off: the guards' minus. Guards stay back on purpose, and many of the boards they leave go to their own bigs.
- PAA and PAA + assists don't change. The page change is its own issue and PR.
