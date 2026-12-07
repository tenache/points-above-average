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

To come.
