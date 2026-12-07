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
