# A per-player share of the extra value of an assisted shot (#34, for #27)

Run from the repo root, in this order:

1. `python3 -m research.player_share.simulate` writes `out/simulation.json` (about 2 minutes). It checks whether the rim and short-two model can recover known per-player values. It was run, and read, before any real player's number.
2. `python3 -m research.player_share.player_share` writes `out/summary.json` (every number below), `out/pbp_players.csv`, `out/impact.csv` and `out/impact_at_upper_tau.csv` (about 1 minute). It also writes `out/tracking_players.csv`, which stays out of git because it holds NBA.com's per-player counts, like `data/tracking/raw/`. It needs those raw tables.

Nothing here changes the page.

## The answer

**The data can't tell one finisher's share from another's. Keep the league's f in every zone.**

- **Rim and short twos (play-by-play):** a per-player share isn't identified.
  - Even in a simulation where the model is exactly true, per-player estimates do no better than giving everyone the league value.
  - On real games, odd and even games disagree completely (correlation 0.01 at the rim, −0.02 on short twos).
- **Threes (tracking):** no spread between players beyond sampling noise.
  - The best estimate of the true spread is 0.
  - Last season vs this season correlates −0.00 (65 players).
  - At most, the data allows every player's f to sit within about ±0.02 of the league's 0.143.
- **Long twos (tracking):** only 30 players take enough catch-and-shoot twos. The spread is weak and unconfirmed (no season-to-season check is possible).
- **What it would change:** almost nothing. With each player's own shrunk share, the median qualified player moves 0.00 PAA per game, and 90% move less than 0.02. Even at the largest spread the data allows, 90% move less than 0.14 and the median rank moves 2 places.

So, for #27: **a per-player share isn't a way to treat finishers like Wembanyama or Davis differently.** Their case is mostly at the rim, where per-player values can't be read from this data. The volume findings from `research/trades/` still stand. If the split changes, it will be on grounds other than measured per-player pass value.

## Rim and short twos: the model

- **What is observed:** in each game, a player's shots in the zone (N), his assisted makes (A) and his unassisted makes (U). Which misses came off a pass is never recorded.
- **The model** (`model.py`): a share π_g of his shots in game g come off a pass. π_g varies from game to game (Beta, concentration κ: smaller means it moves more). Assisted shots go in at p_a, unassisted ones at p_u, and f = 1 − p_u/p_a.
- **The likelihood** sums over the unseen number of assisted shots in each game. It is profiled on a grid of f, maximising over p_a, π and κ.
- **Pooling:** players are pooled with f_i ~ Normal(μ, τ²), μ and τ by maximum marginal likelihood (empirical Bayes). Each player gets a posterior on the grid.
- **Why only game-to-game movement helps:** with one π for all his games, (N, A, U) only fixes π·p_a and (1 − π)·p_u. That is two numbers for three unknowns, so f isn't identified. A game with more passes moves A up and U down in the ratio p_a : p_u. How big that swing is, against binomial noise, is the only information about his own f.
- **The data:** every saved season (2023-24 to 2026-27 so far). Players with at least 300 shots in the zone: 225 at the rim, 139 on short twos.

### Simulation first

The simulation (`simulate.py`) gives each player his real shots per game, a true f drawn around 0.20 (spread 0.08), and p_a and π from his real FG% and assisted share. It then draws his games from the model:

| Rim (225 players) | φ | μ found | τ found | corr(estimate, truth) | error, own estimate | error, league value | 90% coverage | odd/even corr |
|---|---|---|---|---|---|---|---|---|
| κ 3 (π swings wildly) | 1.75 | 0.20 | 0.09 | 0.44 | 0.077 | 0.085 | 0.92 | 0.24 |
| κ 10 | 1.24 | 0.20 | 0.10 | 0.25 | 0.082 | 0.085 | 0.94 | 0.10 |
| κ 30 | 1.08 | 0.18 | 0.09 | 0.09 | 0.078 | 0.078 | 0.94 | 0.02 |
| κ 100 | 1.03 | −0.17 | 0.18 | 0.00 | 0.326 | 0.375 | 0.24 | −0.00 |
| κ 30, no true spread | 1.09 | 0.20 | 0.26 | — | 0.072 | 0.005 | 1.00 | −0.07 |
| κ 30 + lineups | 1.21 | 0.36 | 0.07 | 0.17 | 0.165 | 0.174 | 0.34 | 0.25 |
| κ 30 + hot nights | 1.08 | 0.45 | 0.36 | 0.04 | 0.095 | 0.265 | 1.00 | — |

Short twos behave the same way or worse: the pooled μ lands at 0.39–0.45 in most scenarios (truth 0.20), and the correlation with the truth is 0.04–0.31.

What the table says:

- **The code works:** when π swings wildly (κ 3), it recovers μ = 0.20 and ranks players somewhat (0.44). On one made-up player with 3,000 games, the profile peaks sharply at the true f.
- **At realistic κ, a player's own estimate is no better than the league value:** the errors are 0.078 vs 0.078 at κ 30. The odd/even correlation is about 0.
- **"Lineups"** means games with more passes also bring better shots (z ~ N(0, 1) moves logit π by 0.5z and both FG% by 0.15z). It pushes μ from 0.20 to 0.36, and only 34% of the 90% intervals hold the truth.
- **"Hot nights"** means FG% moves from game to game for reasons unrelated to passing. It pushes μ to 0.45.
- **With no true spread at all,** the method still finds τ = 0.26. Its τ can't be trusted.
- **φ** is how far the assisted share of a player's makes moves from game to game, over binomial noise (1 = not at all). It needs no model and no f, so it says which row looks like the real games.

### Real games

| | Rim | Short twos |
|---|---|---|
| φ (real games) | 1.05 | 1.08 |
| Closest simulation | κ 30–100 | κ 10–30 |
| Median κ fitted | 27 (39 with offsets) | 15 (17) |
| Pooled μ, plain / with offsets | 0.38 / 0.45 | 0.45 / 0.38 |
| Today's league f (regression across players) | 0.217 | 0.187 |
| Players whose estimate is at the edge of the grid | 63% / 66% | 76% / 80% |
| Odd vs even games, players' estimates | 0.01 | −0.02 |
| Plain vs with offsets, players' estimates | 0.33 | 0.28 |

- **The real games look like the κ 30–100 rows,** where the simulation recovers nothing.
- **The pooled μ hits the top of its range (0.45)** and jumps between fits, much as the "lineups" and "hot nights" rows do. It is no evidence that the league's f is too low: that number comes from the regression across players, a different source of variation, and this model can't check it.
- **Selection (lineups, opponents):** the offsets give each game the opponent's FG% allowed in the zone that season (leaving the game out) and the league's home/away gap. They reshuffle players' estimates (correlation 0.33 with and without). That shows the estimates are fragile, not that the offsets fix them. There are no minutes or lineups in the data, so the lineup scenario above is the only check on that.

**Verdict:** keep the league's f at the rim and on short twos. `out/pbp_players.csv` lists every player's estimate and interval, for the record only.

## Long twos and threes: tracking

- **The ratio:** each player's pull-up FG% over his catch-and-shoot FG%, from the raw tables in `data/tracking/raw/` (2025-26 and 2026-27 so far), summed over both seasons.
- **Who's in:** players with at least 30 attempts of each kind.
- **The page's league value** is the same ratio pooled within players (`paa/tracking.py`). Here each player's log ratio is shrunk toward the league's: log ratio_i ~ Normal(μ, τ² + his sampling variance), μ and τ by maximum likelihood.
- **His own f** is 1 − (today's league ratio) × e^(his shrunk log ratio − μ), so it averages to today's f.
- **Matching names:** NBA.com names are matched to Basketball-Reference ids by full name (`data/players.json`), then by initial, surname and team (NBA.com's CHA, BKN and PHX are CHO, BRK and PHO), then by games played. No name went unmatched in either season.

| | Threes | Long twos |
|---|---|---|
| Players | 238 | 30 |
| Spread τ of the log ratio, best / 90% upper bound | **0.00** / 0.05 | 0.08 / 0.16 |
| Median sampling sd of one player's log ratio | 0.19 | 0.20 |
| Raw f, 5th–95th percentile (mostly noise) | −0.19 to 0.40 | −0.41 to 0.25 |
| Own f at the upper bound, 5th–95th percentile | 0.12 to 0.16 (league 0.143) | −0.08 to 0.19 (league 0.058) |
| Last season vs this season (players with 30+ of each kind in both) | −0.00 (65 players) | too few |

- **Threes:** the spread in players' raw ratios is what sampling noise alone would give.
  - The two seasons don't agree at all.
  - A simulation with the real attempts and no true spread finds a spread of at most 0.024 in 90% of runs, so the method doesn't invent one.
  - Even the most spread the data allows would keep every player's f within about 0.02 of the league's.
- **Long twos:**
  - **The estimate:** a spread of 0.08 is the best guess, but the likelihood gain over no spread is only 0.4, so it's no evidence.
  - **The simulation:** with the real attempts and a true spread of 0.08, the shrunk values correlate 0.30 with the truth, and the errors are 0.078 vs 0.080 for the league value.
  - **The intervals:** they come out too narrow, holding the truth only 43% of the time, because τ itself is uncertain. The intervals in the CSV are overconfident.
- **Caveat, as for the league value:** catch-and-shoot isn't the same as assisted, and pull-up isn't the same as unassisted. Pull-ups are also taken at different moments of the shot clock.

## What it would change

PAA with assists per game, with today's shares vs each finisher's own share on long twos and threes (league values at the rim and on short twos, as above). Qualified players only. Shares come from this season and last, as the page works them out.

| | 2025-26 (268 players) | 2026-27 so far (253) |
|---|---|---|
| **Own share as estimated:** median / 90th pct / max change per game | 0.00 / 0.02 / 0.30 | 0.00 / 0.02 / 0.38 |
| Median / max rank moved | 0 / 29 | 0 / 20 |
| **At the upper bound on the spread:** median / 90th pct / max change | 0.03 / 0.13 / 0.59 | 0.03 / 0.14 / 0.64 |
| Median / max rank moved | 2 / 57 | 2 / 33 |

Players #27 asked about, and others, at the upper bound (the most the data allows), PAA with assists per game and rank, today → own:

| | 2025-26 | 2026-27 so far |
|---|---|---|
| Wembanyama | 0.50 (81) → 0.36 (95) | 1.18 (39) → 0.99 (53) |
| Davis | not qualified | −0.38 (167) → −0.38 (168) |
| Jokic | 5.74 (2) → 5.53 (2) | 3.02 (7) → 2.81 (8) |
| Gilgeous-Alexander | 5.82 (1) → 5.75 (1) | 0.94 (58) → 0.83 (64) |
| Curry | 2.24 (14) → 2.49 (11) | 5.00 (1) → 5.25 (1) |
| Gobert | 0.73 (58) → 0.74 (57) | −1.60 (237) → −1.61 (238) |
| Duncan Robinson | 0.28 (108) → 0.35 (98) | 0.60 (80) → 0.67 (78) |
| Hield | not qualified | 1.24 (37) → 1.15 (47) |

At the upper bound, Wembanyama's own share would make him keep *less*, not more. His pull-ups go in less often than his catch-and-shoot shots, relative to the league: 38% vs 48% on long twos, 28% vs 37% on threes, over both seasons. Davis and Gobert barely move: their case is the rim, where nothing per-player can be read. All the per-player rows are in `out/impact.csv` and `out/impact_at_upper_tau.csv`.

## What would answer it

- **Per-player at the rim** needs his FG% on shots after a pass, misses included, which play-by-play never gives.
- **NBA.com's per-player passing dashboards** (passes received, with the shots that followed) might give it. They would have to be copied by hand, one page per player, so only for a few players. Not checked yet.
- **More tracking seasons** would tighten the threes bound, but it is already narrow (±0.02).
