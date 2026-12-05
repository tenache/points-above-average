# What players who changed teams say about assist credit (#27, #31)

`python3 -m research.trades.trades` from the repo root writes `out/movers.csv` (each mover, before and after), `out/teams.csv` (each team in each window) and `out/summary.json` (every number below). `python3 -m research.trades.null_check` reruns it in a simulated world where assists follow the player exactly, and writes `out/null.json`. Nothing here changes the page. Part one was #30. This part (#31) adds 2023-24 and 2024-25 and tests that can tell the answers to Q2 apart.

## Data

- **Seasons:** play-by-play for 2023-24, 2024-25 and 2025-26 (1,230 regular-season games each), and 2026-27 through 4 Dec (325). There are no minutes or lineups, so everything is per game, per team game or per attempt.
- **Six windows.** Midseason in each of the three full seasons (around the February deadline), and the three offseasons in between.
- **Movers:** **94 midseason** moves (at least 100 attempts on each team) and **228 offseason** moves (100 before, 60 after). For an offseason move, a deadline mover's "before" is the team he finished the season with. 72 players appear in more than one move.
- **Comparison groups:** players who didn't move, in the same windows. 668 midseason and 694 offseason.
- **Intervals:** 90% bootstrap intervals in brackets, resampling players (or teams for team-level results), so a player or team in several windows is resampled as one.

## Q1. How do a mover's numbers change? More or fewer assisted points?

**Per shot, the same as players who stayed. Per game, a little fewer after an offseason move, because he shoots less.** Each figure is the movers' change minus the change for players who stayed in the same window:

| | Midseason | Offseason |
|---|---|---|
| Assisted share of his makes | −0.013 [−0.028, +0.003] | +0.001 [−0.012, +0.012] |
| Assisted points per 100 FGA | −1.9 [−3.9, +0.1] | −0.0 [−1.6, +1.6] |
| Assisted points per game | −0.21 [−0.60, +0.17] | **−0.38 [−0.64, −0.11]** |
| What the split charges him, per game | −0.02 [−0.08, +0.05] | **−0.06 [−0.11, −0.02]** |
| PAA per attempt | −0.007 [−0.023, +0.012] | −0.006 [−0.015, +0.004] |

- **The offseason drop per game is shot volume, not passing.** Per 100 FGA nothing changes, so a new team gives him fewer shots, not fewer assisted ones.
- **Midseason, a mover's rim makes are a little less often assisted:** −0.027 [−0.049, −0.006]. This doesn't happen offseason.
- **His assisted share mostly travels with him.** Before vs after a move it correlates 0.82 (midseason) and 0.78 (offseason). Players who stayed correlate 0.89 and 0.87, so a new team changes it a little, but most of it is the player.
- **Individual swings are mostly noise.** Assisted points per game move about 1.7 for movers and 1.4 for players who stayed.
- **Interval caveat:** these intervals resample movers only, taking each window's stayers' average as fixed, so they're slightly too narrow (roughly 7–15%). The two offseason results still exclude 0.

## Q2. Do his teammates get more assists, or fewer? Does it track his assisted points?

**When a finisher arrives, his teammates' shots get a little less often assisted: about a quarter of the extra assisted scoring he brings, and only after offseason moves. Most of what he brings isn't taken from how often their shots are assisted.**

**Why the obvious test doesn't work.** A team has a fixed number of shots. Newcomers' shots come out of their teammates', and so do their assisted points. Across the 180 team windows:
- net assisted points brought in correlates 0.93 with net FGA;
- other players' FGA falls 0.53 per net FGA;
- other players' assisted points fall 0.47 per net assisted point.

That's the shot budget, whatever assists do.

**The test.** For each team in each window:

1. **Excess:** what the newcomers (traded in, minus traded out) bring in assisted points beyond what the existing players' own assisted rate gives on the same shots.
   - **Each newcomer's rate comes from his other stint,** shrunk toward the league by 50 FGA, so his luck in this window isn't counted twice.
   - **It is used to predict the realized excess** (an instrument; it predicts 0.74 of it). That removes the shrinkage the noise causes.
2. **Loss beyond volume:** how far the existing players' assisted points per FGA fall, times their shots. It splits exactly into three parts, per player and zone:
   - **composition:** a newcomer takes shots from a teammate who finished a lot of assisted baskets, so the teammates left are less assisted even if nobody's rate changed;
   - **FG%:** the existing players make fewer of their shots in the same zones;
   - **assisted share:** the same player's makes in the same zone are less often assisted. This is the only part about assists.

Per point of excess:

| | Midseason (90) | Offseason (90) | All (180) |
|---|---|---|---|
| Loss beyond volume, total | 0.53 [0.04, 0.99] | 0.40 [0.14, 0.72] | 0.42 [0.18, 0.71] |
| of which composition | 0.33 [−0.12, 0.74] | 0.07 [−0.09, 0.22] | 0.13 [−0.03, 0.28] |
| of which FG% | 0.21 [−0.19, 0.66] | −0.01 [−0.16, 0.17] | 0.04 [−0.10, 0.20] |
| **of which assisted share** | **−0.01 [−0.33, 0.30]** | **0.33 [0.18, 0.54]** | **0.26 [0.13, 0.43]** |

- **The total is not the answer.** In a simulated world where every player keeps his own assisted share exactly (`null_check.py`, 20 runs), the total still reads 0.21 pooled (0.44 midseason, 0.15 offseason), because of composition and FG%. The assisted-share part reads about 0 there: −0.00, with 90% of runs between −0.08 and +0.05 (offseason between −0.12 and +0.06). So it is the part to read, and the real 0.26 (offseason 0.33) is far outside what chance gives. Midseason the real −0.01 is inside the null runs.
- **The team-total share is no anchor either.** In the null world it reads 0.61, not 1. The real 0.35 is below that, which fits some of the newcomers' assisted scoring coming out of teammates.
- **By window, the assisted-share part:**
  - all three offseasons: 0.21, 0.25 and 0.35, each interval excluding 0;
  - all three midseasons: about 0.
  - Why midseason shows nothing is open. The windows are shorter, the deadline changes fewer players, and the newcomers have had a few weeks rather than a training camp to fit in.
- **What the team total does is undetermined.** Its share is 0.35 [−0.09, 0.70]. It's swamped by players who aren't traded (rookies, signings, returns from injury) and by changes in shot volume, so it can't serve as the "added" half.
- **Rim finishers:** a newcomer who takes at least 40% of his shots at the rim (15% of movers) mostly lowers his teammates' **FG%**: 0.58 [0.14, 0.94] per point. He takes their easy shots. The assisted-share part is 0.13 [−0.38, 0.62] for rim finishers and 0.20 [0.09, 0.31] for everyone else, so there's no sign that rim finishers take more of their teammates' assists, or create more.
- **Teammates' passing.** Teammates make fewer assists when newcomers arrive, but because of the newcomers' own passing (−0.63 per net assist they make), not their finishing (+0.06 [−0.03, +0.14] per net assisted point).

## Q3. Does a good player get better on a team that passes more?

**No.**

- **Team passing** here is the assisted share of his teammates' makes (his own shots left out). A move changes it by about 5.4 percentage points (one standard deviation).
- **PAA per attempt,** per standard deviation of team passing:
  - all moves: +0.002 [−0.006, +0.011];
  - midseason: −0.002 [−0.018, +0.014];
  - offseason: +0.004 [−0.005, +0.014].
- **For players above the movers' average before the move,** the extra effect is +0.001 [−0.014, +0.020]. Nothing.
- **His assisted share** rises with team passing midseason (+0.020 [+0.006, +0.036] per standard deviation) and falls a little offseason (−0.011 [−0.024, +0.001]). No stable effect.
- **Regression to the mean explains most of what happens:**
  - movers lose about 45–50% of their PAA per attempt above or below average (−0.50 midseason, −0.45 offseason);
  - players who stayed lose about 41%.

## Q4. Can it be extrapolated? How?

- **The team-passing effects don't carry over.**
  - **The test:** fitted on the midseason moves, then used to predict the offseason ones.
  - **Correlation of predicted with observed change:** −0.02 for assisted share, −0.00 for PAA per attempt.
  - **Leaving one window out:** skill is below zero in all six windows. The baseline is each test window's own average, which is generous to it, so the correlations are the fairer read. They're small and change sign.
- **The Q2 assisted-share result holds up offseason.** It's positive in all three offseasons, with a pooled interval of [0.18, 0.54]. Midseason doesn't show it.
- **What it says, as a rule:** when a heavily-assisted finisher joins a team over the summer, about a third of the extra assisted scoring he brings comes out of how often his teammates are assisted. The other two thirds don't.
  - That leans toward a finisher's assisted points being mostly **his own**: his kind of shot gets assisted wherever he plays (Q1 says the same), more than they are a fixed team pool he draws from.
- **For #27's question** ("would his teammates get as many assists without him?"), mostly yes: about two thirds of what he brings wouldn't have gone to them as assisted scoring otherwise. This doesn't settle what each pass is worth.
- **How it could feed the split** is a judgment call, not something the data decides. Two readings:
  - **The assists a finisher gets are mostly created by his style,** so the passer's claim on them is weaker. That would argue for a smaller charge on heavily-assisted finishers.
  - **A pass is a pass whoever receives it.** The volume finding says nothing about each pass's value.

  Either way, the next step is the one #27 already names: a **player-specific share**, based on how much better the finisher's assisted shots are than his own unassisted ones per zone, shrunk toward the league. That addresses value; this research addresses volume.

## For the passer/finisher split

Today the passer gets all of an assisted basket's extra value, the *f* per zone, and the finisher keeps only the baseline. These results lean against that.

- **The assisted share is the player's.** How often a player is assisted travels with him (Q1).
- **Most of a finisher's assisted scoring comes with him.** Only about a third comes out of his teammates' assists (Q2).
- **A better passing team doesn't make a finisher more efficient.** Q3 finds no effect.

Together, these suggest the extra value of an assisted shot owes something to the finisher, and that the share would fit better per player than league-wide.

The evidence is indirect, though. It is about **how many** of a player's shots are assisted, not **how much** each pass is worth. Q3 also has little power, because a move barely changes how often a player's shots are assisted.

The direct test is still the one #27 names. For each finisher, per zone, compare his assisted and unassisted FG%, shrunk toward the league. The gap is what a pass adds for him, and comparing it with the league's says how much of today's *f* he should keep.

Separately, Q2's composition and FG% parts mean a newcomer lowers his teammates' efficiency. So PAA, which only counts a player's own shots, may overstate some players. That is a different question from the split.

## Limits

- **Trades aren't random.** Teams trade for fit, and roles and minutes change with no way to see them.
- **Per game, not per possession.** Pace and missed games add noise.
- **The excess depends on the other stint.** Newcomers with few shots there are shrunk heavily toward the league, so their excess counts for little.
- **Swaps put one player in two teams' rows.** His stint is the instrument for one team and the realized excess for the other, so the team-level intervals are slightly too narrow.
- **Muddled midseason roster changes.** Players traded twice, and arrivals before the deadline, blur the team windows.
- **The offseason window into 2026-27 is short** (at most about 21 games). It weighs about 40% as much as the other windows.
- **Thirty teams per window.** The intervals account for that.
