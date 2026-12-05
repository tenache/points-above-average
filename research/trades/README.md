# What players who changed teams say about assist credit (#27, #31)

`python3 -m research.trades.trades` from the repo root writes `out/movers.csv` (each mover, before and after), `out/teams.csv` (each team in each window) and `out/summary.json` (every number below). Nothing here changes the page. Part one was #30. This part (#31) adds 2023-24 and 2024-25 and tests that can tell the answers to Q2 apart.

## Data

- **Seasons:** play-by-play for 2023-24, 2024-25 and 2025-26 (1,230 regular-season games each), and 2026-27 through 4 Dec (325). There are no minutes or lineups, so everything is per game, per team game or per attempt.
- **Six windows.** Midseason in each of the three full seasons (around the February deadline), and the three offseasons in between.
- **Movers:** **94 midseason** moves (at least 100 attempts on each team) and **240 offseason** moves (100 before, 60 after). A deadline mover who stayed with his new team isn't counted again in the offseason. 76 players appear in more than one move.
- **Comparison groups:** players who didn't move, in the same windows. 668 midseason and 694 offseason.
- **Intervals:** 90% bootstrap intervals in brackets, resampling players (or teams for team-level results), so a player or team in several windows is resampled as one.

## Q1. How do a mover's numbers change? More or fewer assisted points?

**Per shot, the same as players who stayed. Per game, a little fewer after an offseason move, because he shoots less.** Each figure is the movers' change minus the change for players who stayed in the same window:

| | Midseason | Offseason |
|---|---|---|
| Assisted share of his makes | −0.013 [−0.028, +0.003] | +0.001 [−0.011, +0.013] |
| Assisted points per 100 FGA | −1.9 [−3.9, +0.1] | +0.0 [−1.5, +1.6] |
| Assisted points per game | −0.21 [−0.60, +0.17] | **−0.37 [−0.63, −0.11]** |
| What the split charges him, per game | −0.02 [−0.08, +0.05] | **−0.06 [−0.10, −0.02]** |
| PAA per attempt | −0.007 [−0.023, +0.012] | −0.006 [−0.015, +0.004] |

- **The offseason drop per game is shot volume, not passing.** Per 100 FGA nothing changes, so a new team gives him fewer shots, not fewer assisted ones.
- **His assisted share mostly travels with him.** Before vs after a move it correlates 0.82 (midseason) and 0.78 (offseason). Players who stayed correlate 0.89 and 0.87, so a new team changes it a little, but most of it is the player.
- **Individual swings are mostly noise.** Assisted points per game move about 1.7 for movers and 1.4 for players who stayed. Vučević's 13.0 → 7.4 → 3.4 is at the far end.

## Q2. Do his teammates get more assists, or fewer? Does it track his assisted points?

**About 40% of the extra assisted scoring a finisher brings comes out of his teammates. The rest is new to the team.**

**Why the obvious test doesn't work.** A team has a fixed number of shots. Newcomers' shots come out of their teammates', and so do their assisted points. Across the 180 team windows:
- net assisted points brought in correlates 0.93 with net FGA;
- other players' FGA falls 0.53 per net FGA;
- other players' assisted points fall 0.47 per net assisted point.

That's the shot budget, whatever assists do.

**The test.** For each team in each window:

1. **Excess:** what the newcomers (traded in, minus traded out) bring in assisted points beyond what the existing players' own assisted rate gives on the same shots. This is what a finisher adds by being a finisher, not by shooting.
   - **Each newcomer's rate comes from his other stint:** for an arrival, his previous team; for a departure, his next one. His luck in this window isn't counted twice.
   - **It is shrunk** toward the league by 50 FGA.
2. **Loss beyond volume:** how far the existing players' assisted points per FGA fall, times their shots.
3. **The split:** the share of the excess that came out of them (zero-sum) and the share added to the team total (it follows the player).
   - The excess from another stint is a noisy measure of what the newcomers really brought: it predicts 0.75 of the realized excess. So both shares are measured against the realized excess, using the other-stint one only to predict it (an instrument). That removes the shrinkage the noise causes.

| | Midseason (90) | Offseason (90) | All (180) |
|---|---|---|---|
| Share taken from teammates | 0.53 [0.09, 0.99] | 0.41 [0.15, 0.73] | **0.43 [0.19, 0.71]** |
| Share added to the team | 0.44 [−0.15, 0.94] | 0.31 [−0.21, 0.72] | **0.34 [−0.09, 0.70]** |

- **The two shares don't have to add to 1.** Other roster changes and players returning from injury aren't in the excess.
- **Window by window, the share taken from teammates** (before the instrument correction) runs from 0.11 to 0.54. All six are positive, and the pooled result doesn't hinge on any one window.
- **Rim finishers don't look different the way #27 suggested.** Newcomers who take at least 40% of their shots at the rim are 15% of movers. Their excess comes out of teammates **more** than other finishers': 0.95 [0.26, 1.52] per point, against 0.26 [0.07, 0.46], before the correction. Their excess varies little between teams (an SD of 0.6 assisted points per game, against 2.1 for the rest), so this is suggestive at most. It points the opposite way from "lob threats create assists".
- **Teammates' passing.** Teammates make fewer assists when newcomers arrive, but because of the newcomers' own passing (−0.63 per net assist they make), not their finishing (+0.06 [−0.03, +0.14] per net assisted point).

## Q3. Does a good player get better on a team that passes more?

**No.**

- **Team passing** here is the assisted share of his teammates' makes (his own shots left out). A move changes it by about 5.4 percentage points (one standard deviation).
- **PAA per attempt,** per standard deviation of team passing:
  - all moves: +0.004 [−0.004, +0.012];
  - midseason: −0.002 [−0.018, +0.014];
  - offseason: +0.005 [−0.003, +0.015].
- **For players above the movers' average before the move,** the extra effect is +0.001 [−0.015, +0.017]. Nothing.
- **His assisted share** rises with team passing midseason (+0.020 [+0.006, +0.034] per standard deviation) but **falls** offseason (−0.013 [−0.025, −0.000]). No stable effect.
- **Regression to the mean explains most of what happens:**
  - movers lose about 45–50% of their PAA per attempt above or below average (−0.50 midseason, −0.44 offseason);
  - players who stayed lose about 41%.

## Q4. Can it be extrapolated? How?

- **The team-passing effects don't carry over.** Fitted on the midseason moves, they predict the offseason ones no better than a flat average: skill −0.10 for assisted share, 0.00 for PAA per attempt. Leaving out one window at a time and predicting it, skill is below zero in all six windows for both measures.
- **The Q2 result does hold up.** It is positive in all six windows, similar midseason and offseason, and its interval excludes 0 in both kinds and pooled. In general:
  - **A finisher's assisted points are partly his own and partly the team's.** Roughly 40% would have gone to his teammates as assisted points anyway; the rest exist because he's there (his shots are the kind that get assisted). This interval is wide (0.19–0.71).
  - **What it means for #27's question** ("would his teammates get as many assists without him?"): partly, about 40%. So assists are neither purely a team property (that would be 100%) nor purely the finisher's (0%).
- **How it could feed the split,** with the caveat that this is a judgment call, not something the data decides:
  - **Today** the passer gets a share *f* of every assisted basket's value, and the finisher is charged it.
  - **One reading:** the "created" ~60% of a finisher's assisted volume exists partly because of the finisher, so the passer's claim on it is weaker. That would argue for a smaller charge on heavily-assisted finishers, not on everyone.
  - **The other reading:** a pass is a pass whoever receives it, and the volume finding says nothing about each pass's value.
  - **Either way,** the clean next step is the one #27 already names: a **player-specific share**, based on how much better the finisher's assisted shots are than his own unassisted ones per zone, shrunk toward the league. That addresses value; this research addresses volume.

## Limits

- **Trades aren't random.** Teams trade for fit, and roles and minutes change with no way to see them.
- **Per game, not per possession.** Pace and missed games add noise.
- **The excess depends on the other stint.** Newcomers with few shots there are shrunk heavily toward the league, so their excess counts for little. Players with no other stint (traded players who barely played) are left out of it.
- **Muddled midseason roster changes.** Players traded twice, and arrivals before the deadline week, blur the team windows.
- **The offseason window into 2026-27 is short** (at most about 21 games).
- **Thirty teams per window.** The intervals account for that.
