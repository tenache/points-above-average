# Offensive rebounds, step 3 of #45: research (#48)

`python -c "from research.turnovers.simulate import run; run(plays=True)"` (the simulation), then `python -m research.offensive_rebounds.orb` (`out/summary.json`), from the repo root. Nothing here changes the page.

## The question

PAA counts plays (#47): a miss costs the shooter the league's average play, L, and an offensive rebound starts a new play, which the next shooter is charged for. The rebounder gets nothing, though without him that play wouldn't exist. What is an offensive rebound worth, and how do we credit it without counting anything twice?

## The idea (plain value)

**A miss costs a play; an offensive rebound wins one back.** The rebounder gets one average play, L. The putback is a play like any other: its shooter keeps his points and is charged L. For the league to still add up to 0, the base becomes

L = (points − 0.18 × steals) / (attempts + turnovers − players' offensive rebounds)

which is roughly points per possession. Over a miss and its offensive rebound, the team pays nothing: the miss costs L and the rebound wins L back, as if the possession had just gone on. Team offensive rebounds (the ball goes out off a defender) have no player, so they earn no one anything, as with team turnovers.

## Method (fixed before looking at the real data)

- The possession reader from #43 in plays mode (#46), with one change: each offensive rebound is marked as a player's or the team's, and tagged with the play it starts (none for the formality after a missed non-last free throw).
- **1. The orb play's worth:** points per play starting with an offensive rebound, minus the baseline (points per play after a defensive rebound or a score, pooled), as in #46. Plays starting in the last 24 seconds of a period, at a period start or lost track of are left out. 95% bootstrap intervals, resampling games (1,000 reps).
- **2. Player against team:** players' offensive rebounds and team offensive rebounds, as the reader marks them; how many start an orb play, how many are formalities.
- **3. The effect on the page:** this season's saved games with each player's offensive rebounds counted from the same pages, PAA under the rule against PAA today: the new L and who moves, qualified players.
- **Test first:** the simulation marks each offensive rebound as a player's or the team's and has to read the player ones back exactly, along with the plays, before the real data is read.

## Decision rule (fixed before looking at the real data)

1. **Default:** the rebounder gets one play, L (above).
2. **The putback's extra stays with its shooter.** Unlike the steal's extra, which is charged to a player on the other team, an orb play's points above or below average are already in the putback shooter's points, on the rebounder's own team. Giving them to the rebounder too would count them twice. Measure 1 is reported either way. If it's clearly above the baseline, sharing it between rebounder and shooter, the way the assist split shares a basket, is a question for later, and it would need its own data.
3. **Player counts:** if players' offensive rebounds plus the team ones that start a play match the reader's orb plays within 1%, the page counts them from the players; otherwise the gap is explained first.
4. **Eye test:** the movers are listed. A rule that makes a pure offensive rebounder the best player in the league goes back to Thomas before any page change ("a metric whose gems aren't gems is bad").

## Results

**Simulation first.** The #43 simulation now marks each offensive rebound as a player's or the team's (one in ten the team's, chosen without a random draw, so the made-up games are the same as before). The reader reads all 3,000 games back exactly, plays and offensive rebounds both, and the possession and plays results from #43 and #46 don't change.

**Data.** 1,566 games: 2025-26 (1,230) and 2026-27 through 6 December (336).

**1. The orb play's worth** (95% intervals, resampling games):

| | Both seasons | 2025-26 | 2026-27 |
|---|---|---|---|
| Plays starting with an offensive rebound | 43,371 | 33,681 | 9,690 |
| Points per orb play | 1.051 [1.040, 1.062] | 1.059 | 1.021 |
| Baseline (after a defensive rebound or a score) | 0.993 [0.987, 0.997] | 0.996 | 0.981 |
| **Extra** | **+0.058 [0.047, 0.070]** | +0.064 [0.051, 0.077] | +0.040 [0.015, 0.064] |

Clearly above the baseline. Under rule 2 that extra stays with the putback shooters.

**2. Player against team.** The pages have 35,977 player offensive rebounds and 20,464 team ones. The reader starts an orb play on 35,975 of the player ones (2 lost track) and on 12,360 team ones; 8,075 team ones are the formality after a missed free throw, 29 lost track. Players' offensive rebounds match the reader within 0.01%, so rule 3 holds: the page can count them from the players.

**3. The effect on the page** (this season, 336 games, 254 qualified players). The base rises from 0.985 to **1.102** points per play, and each player offensive rebound earns 1.102. PAA per game:

| | Before | After |
|---|---|---|
| 1 | Curry +6.47 | Diabaté +5.43 (5.3 orb a game; was #95) |
| 2 | Wembanyama +4.45 | Kessler +4.66 (4.0; was #36) |
| 3 | Murray | Curry +4.38 |
| 4 | Williamson | Allen +4.22 (3.0; was #15) |
| 5 | Antetokounmpo | Wembanyama +4.13 |

Also in the top 15: Clingan (#64 → #7), Sabonis (#109 → #10), Sharpe (#122 → #13). Falling: Dončić #41 → #222 (−3.5 a game), Edwards #49 → #218, Gilgeous-Alexander #29 → #188, Maxey #22 → #140, Brunson, Cunningham, Mitchell, Tatum. With assists, Dončić goes #3 → #126.

**Rule 4 applies.** Pure offensive rebounders take the top two places and the league's high-volume creators drop out of the top 100: these gems aren't gems. The rule goes back to Thomas, and nothing changes on the page.

**Why it overshoots.** Every credit to a rebounder has to come out of the base, so the base rises to about points per possession, and every play anyone uses costs 0.12 more. A miss that his team rebounds still costs the shooter a full play, while the rebounder gets the whole play back. That gives the entire saved possession to the rebounder, though the miss, its rebound and how often the team crashes the boards all share in it.

More exactly, rule A changes a player's PAA by L'·orb − (L' − L)·plays, and L' − L = L'·(O/P), with O and P the league's player offensive rebounds and plays. So rule A is L'·(orb − 0.106·plays): every play a player uses "expects" 0.106 offensive rebounds. Dončić, at 34 plays a game, is expected 3.6 and gets 0.4 (−3.5 a game); Diabaté, at 9 plays, is expected 1.0 and gets 5.3 (+4.8). A player's own shots aren't his chances to rebound, which is where the creators' fall comes from.

## Revision after the data (rule B)

Chosen **after seeing rule A's names**, from Thomas's point that the chance of an offensive rebound without a player isn't zero, and worked out with wK over the bridge. Fixed here before anything below runs.

**The rule.** Offensive rebounds above average, by chances:

PAA = pts − L·plays − 0.18·stl_tov + s·L·(orb − e·chances)

- L stays today's base (0.985 this season): the league's average offensive rebounding is already in it, since offensive rebounds make extra plays. The new term adds up to 0 over the league, so the base doesn't move.
- **Chances** = season minutes × the team's reboundable misses per minute (missed field goals plus missed last free throws; not the formality after a missed non-last free throw). Minutes and offensive rebounds come from Basketball-Reference's season totals page, which the update already fetches. *(Changed in the run: the research took both from the per-game box scores, which sum to the same minutes and split traded players by team; see Results.)*
- **e** = the league's player offensive rebounds per chance. Same for every position, as PAA does for points.
- **s** = the share of a rebounder's extra boards that are really extra, from the check below. It scales the whole term, for every player, so the league still adds up to 0.

**The check: would his boards have gone to his teammates?** Measuring the team in games he misses compares him with his backup, often another big who crashes, so it isn't used. Instead, each teammate is compared with himself:

- Pool: the 20 players with the most offensive rebounds above expectation over both seasons, among those who missed at least 5 of their team's games.
- For each teammate k of a pooled player: offensive rebounds per chance in games the pooled player plays and in games he misses, with per-game minutes from the box score pages (a one-time fetch; the pbp pages have none).
- taken = Σ_k chances_k(with) × (rate_k(without) − rate_k(with)), summed over the pool as a ratio of sums; s = 1 − taken / (the pooled players' offensive rebounds above expectation).
- 95% interval by resampling games (1,000 reps).
- Guard: the opponents' average defensive rebound rate in with-games and without-games is reported. If they differ by more than 1 percentage point, each teammate's rates are adjusted for the opponent's rate before s is computed.

**Decision rule:**

1. The 95% interval is at most 0.5 wide and includes 1 → s = 1 (the plain value).
2. Otherwise, the interval's lower end is above 0 → s = that lower end: the least the numbers say (Thomas's call).
3. Otherwise → offensive rebounds stay off the page, with a line saying PAA gives a team only about 0.06 per offensive rebound for now.

s above 1 (teammates rebound more with him) is reported but capped at 1: creating boards would be a different claim, with its own check.

**Order.** 1. Simulation: made-up seasons with a known s, teammates who share only part of their minutes with the star, and s = 1 with a strong backup (the case a team-level check gets wrong); the estimator has to recover s: in each scenario, the mean estimate within 0.05 of the true s, and the 95% interval covering it in at least 90% of the made-up seasons. 2. The check on the real data. 3. Only then the new ranking. Rule 4 still holds: after seeing B's names, neither the chances nor the expectation gets tuned, and if B fails the eye test it goes back to Thomas, not into a rule C.

## Results (rule B)

`python -m research.offensive_rebounds.fetch_boxscores` (once), then `python -m research.offensive_rebounds.teammates reads`, `python -m research.offensive_rebounds.teammates sim`, `python -m research.offensive_rebounds.teammates` and `python -m research.offensive_rebounds.ranking`.

**Simulation first.** 50 made-up seasons per scenario, 1,000 resamples each. All five pass (mean within 0.05, coverage at least 90%):

| Scenario | True s | Mean estimate | Interval covers it | Mean width |
|---|---|---|---|---|
| s = 1, strong backup | 1.000 | 0.987 | 94% | 0.22 |
| s = 1 | 1.000 | 0.996 | 94% | 0.21 |
| s = 0.5 | 0.489 | 0.480 | 92% | 0.20 |
| s = 0.5, strong backup | 0.476 | 0.479 | 100% | 0.21 |
| s = 0 | 0.037 | 0.038 | 90% | 0.19 |

**Data.** Box scores for the same 1,566 games, fetched once at the usual 4 s delay. Each player's offensive rebounds in the box score match the play-by-play's exactly in all 1,566 games (`python -m research.offensive_rebounds.teammates reads`; the first run checked only the first 185), and each team's minutes add up to 240 (up to 290 with overtime).

**The pool** (games missed in brackets): Clingan (5), Diabaté (12), Gobert (5), Mitchell Robinson (22), Duren (11), Drummond (23), Ware (5), Queta (6), Towns (8), Missi (25), Zubac (11), Kornet (13), Şengün (11), Kalkbrenner (14), Hartenstein (33), Capela (20), Adams (22), Landale (17), Garza (13), Ayton (10).

**The check.** e = 0.0458 offensive rebounds per chance (both seasons). The pool has 3,086 offensive rebounds above expectation, and its teammates lost 1,097 of theirs to them: **s = 0.64 [0.45, 0.86]**. About two in three of a top rebounder's extra boards are really extra; the rest would have gone to his teammates.

**Opponent guard.** The opponents' season defensive rebound rate is 69.2% in with-games and 69.1% in without-games: no adjustment. (The first run read each game's own rate instead, which moves with the pooled player's absence and so showed a 1.7-point gap; the README asks for the opponents' rate, so it was fixed to their season rate before deciding anything.)

**Decision.** The interval is 0.41 wide and doesn't include 1, and its lower end is above 0: rule 2, **s = 0.45**. *Withdrawn after review: see below.*

**What s = 0.45 would have done to the page** (this season, 336 games, 254 qualified players). L stays 0.985; e this season is 0.0471 per chance; the new term adds up to 0 over all players. PAA per game:

| | Before | After |
|---|---|---|
| 1 | Curry +6.47 | Curry +6.06 |
| 2 | Wembanyama +4.45 | Wembanyama +4.90 |
| 3 | Murray | Antetokounmpo +4.06 (was #5) |
| 4 | Williamson | Williamson +3.81 |
| 5 | Antetokounmpo | Murray +3.07 |

Biggest risers: Diabaté #95 → #15 (+1.63 a game), Sabonis #109 → #34, Kessler #36 → #9, Clingan #64 → #18. Biggest fallers lose about 0.6 a game: Trae Young, Harden, Dončić #41 → #77, Maxey #22 → #46, Edwards #49 → #85; Gilgeous-Alexander #29 → #49. With assists, Curry stays #1 and Dončić goes #3 → #7.

Rule 4 doesn't apply: no pure offensive rebounder leads, and the creators move by about half a point a game, not three.

## Withdrawn after review

**The check measures a rebounder against his replacement, not against an average player.** The first review (https://github.com/tenache/points-above-average/pull/49#pullrequestreview-6239332436) found it. When a pooled player misses a game, his minutes usually go to another big who also takes boards from his teammates. That holds the teammates' rate down in without-games too, so `taken` is his take minus his replacement's, while the excess it's divided by is measured against the league average. That pushes s toward 1.

The simulation couldn't see this, because only the star took boards from his teammates. Below is the review's variant: the same `simulate()`, except that whichever big is on the floor takes by the same rule (8 seasons a row, estimate only):

| Scenario | True s | This check's estimate |
|---|---|---|
| s = 0.5, the backup takes nothing (the simulation above) | 0.488 | 0.508 |
| s = 0.5, the backup takes too | 0.494 | 0.716 |
| s = 0.5, a strong backup takes too | 0.487 | 0.819 |
| s = 0, the backup takes too | 0.054 | 0.375 |
| s = 1, a strong backup takes too | 1.000 | 0.988 |

- **It matters on the real data.** In 2025-26, Houston, Charlotte, New York and Boston each have two or three pooled players.
- **A second estimator doesn't fix it in every world.** s = D / (D + taken), where D is the team's boards in with-games above its without-game rate, comes close in the "takes too" rows but gives 0.28 in the simulation above. There the star and his backup take differently, so no single s describes the team. Any estimate that learns from who replaces whom has the same problem.
- **Two smaller problems, not fixed, since the decision is withdrawn:**
  - The interval resamples each stint's games separately, but on those four teams one game sits in several stints, so the interval can be too narrow.
  - The opponents' season rate includes their games against this team.
- **One fix in the code:** a firing guard now reads "adjust first" instead of looking like "off".

**What's settled:**
- Rule A, one play per offensive rebound, fails the eye test.
- The games-missed check leans toward 1 when backups take too.
- What an offensive rebound is worth to the team: a new play, about 1.05 points.
- Not settled: how much of that the rebounder earned, and whether one share fits every player. If bigs take from bigs while a guard's rare board is all extra, no single s fits.
- The page doesn't change here.

**Next** (Thomas's call, 2026-12-08), in new issues:
- Offensive rebounds above average a game, orb − e·chances, counted in boards and shown next to PAA, not added to it. It needs no s.
- The price, as a new question with its own method and decision rule fixed before looking:
  1. First, a game-level slope from the box scores already cached, as a go/no-go: team fixed effects, with the other half of the games as an instrument.
  2. Then lineups, with a test that one s fits everyone as part of the gate. Each box score page lists every quarter's players and minutes, which gives the lineups their quarter starters.
