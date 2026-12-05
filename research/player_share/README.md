# A per-player share of the extra value of an assisted shot (#34, for #27)

Run from the repo root, in this order:

1. `python3 -m research.player_share.simulate` writes `out/simulation.json` (about 2 minutes). It checks whether the rim and short-two model can recover known per-player values. A first version was run, and read, before any real player's number.
2. `python3 -m research.player_share.player_share` writes `out/summary.json` (every number below) and `out/pbp_players.csv` (about 2 minutes). It needs the raw tracking tables in `data/tracking/raw/`.
   - It also writes files that stay out of git: `out/tracking_players.csv`, `out/impact.csv`, `out/impact_at_upper_tau.csv` and `out/local.json`.
   - They hold each player's NBA.com tracking counts, or numbers worked out from them. Only league numbers from those tables go in this public repo (`docs/nba-tracking-tables.md`).

Nothing here changes the page.

## The answer

**This data can't measure a per-player share. Keep the league's f in every zone.**

- **Rim and short twos (play-by-play):** a per-player share can be estimated only in principle. It would need a player's pass share to swing a lot from game to game; in real games it barely moves. The estimate also isn't robust to anything else that moves FG% from game to game.
  - **Simulation:** at the swings the real games show, a player's own estimate is *worse* than giving everyone the true league value. Its intervals and its spread between players can't be trusted.
  - **Real games, rim:** players' estimates repeat between halves of their games, but only when pooled the way the plain fit pools them. Pooled near the top of the grid (μ 0.375, τ 0.05), the correlation is 0.61 odd vs even and 0.60 first two seasons vs last two. Pooled near the league's (μ 0.20, τ 0.08), it's 0.18 and 0.13.
    - Even where they repeat, the estimates span only 0.36 to 0.38.
    - Allowing for each game's opponent and home/away doesn't remove the repeat under the same pooling (0.54 across seasons).
    - Nothing in the simulation repeats like this (at most 0.18). Where it comes from is unexplained, and it isn't a measured pass value.
  - **Real games, short twos:** nothing repeats in any fit.
- **Threes (tracking):** no spread between players shows above sampling noise, but the check is weak.
  - **Best estimate:** the true spread is 0.
  - **Upper bound:** true f could run from 0.07 to 0.21 across players (league 0.143).
  - **What estimates could show:** even at that bound, 90% of players' own estimates would stay between 0.12 and 0.16, because each player's shots are too few.
  - **The season-to-season check can't tell the two cases apart:** it would read about 0.06 at the bound, against noise of 0.13 with 65 players.
- **Long twos (tracking):** only 30 players take enough catch-and-shoot twos, and there's no evidence of spread.
- **What it would change on the page:** with each player's own shrunk share on long twos and threes, the median qualified player moves 0.00 PAA per game, and 90% move less than 0.02. Shrunk at the upper bound instead, 90% move less than 0.12 and the median rank moves 2 places.
- **What is at stake at the rim, though, is large** (see *What it would change*). For Wembanyama, a rim and short-two f of 0.10 instead of 0.30 is the difference between 34th and 149th last season. For Davis this season, it's 83rd vs 220th.

So, for #27:
- **Not from this data:** a per-player share can't be measured here, so it can't be the way to treat finishers like Wembanyama or Davis differently.
- **Their case is the rim,** where it would matter most and where play-by-play can't say.
- **What would settle it:** FG% on shots after a pass, misses included (see the last section).
- **Still standing:** the volume findings in `research/trades/`.

## Rim and short twos: the model

- **What is observed:** in each game, a player's shots in the zone (N), his assisted makes (A) and his unassisted makes (U). Which misses came off a pass is never recorded.
- **The model** (`model.py`): a share π_g of his shots in game g come off a pass. π_g varies from game to game (Beta, concentration κ: smaller means it moves more). Assisted shots go in at p_a, unassisted ones at p_u, and f = 1 − p_u/p_a.
- **The likelihood** sums over the unseen number of assisted shots in each game. It is profiled on a grid of f, maximising over p_a, π and κ.
- **Pooling:** players are pooled with f_i ~ Normal(μ, τ²), μ and τ by maximum marginal likelihood (empirical Bayes). Each player gets a posterior on the grid. The search stops at μ = 0.445 and τ = 0.4, so a μ or τ at those values is a cap, not an estimate.
- **Why only game-to-game swings help:** with one π for all his games, each shot is one of three outcomes, and only π·p_a and (1 − π)·p_u are free. That is two numbers for three unknowns, so f can't be identified. A game with more passes moves A up and U down in the ratio p_a : p_u. How big that swing is, against binomial noise, is the only information about his own f.
- **The data:** every saved season (2023-24 to 2026-27 so far). Players with at least 300 shots in the zone: 225 at the rim, 139 on short twos.

### Simulation

`simulate.py` gives each player:
- his real shots per game;
- a true f drawn around 0.20 (spread 0.08);
- p_a and π set so that his FG% and assisted share match his real ones at that f.

It then draws his games from the model. Two numbers need neither a model nor f, so they show which row looks like the real games:
- **φ:** how far the assisted share of a player's makes moves from game to game, over binomial noise (1 = not at all);
- **φ_fg:** the same for his FG%.

| Rim (225 players) | φ | φ_fg | μ found | τ found | corr(estimate, truth) | error, own estimate | error, true league value | 90% coverage | odd/even corr | corr(estimate, assisted share) |
|---|---|---|---|---|---|---|---|---|---|---|
| κ 3 (π swings wildly) | 1.75 | 1.02 | 0.20 | 0.07 | 0.52 | 0.067 | 0.077 | 0.89 | 0.18 | 0.08 |
| κ 10 | 1.26 | 1.01 | 0.17 | 0.00 | — | 0.082 | 0.075 | — | −0.12 | — |
| κ 30 | 1.09 | 1.00 | 0.42 | 0.40 (cap) | 0.08 | 0.098 | 0.076 | 1.00 | −0.00 | 0.19 |
| κ 100 | 1.01 | 1.00 | 0.10 | 0.40 (cap) | −0.01 | 0.161 | 0.078 | 0.99 | 0.10 | 0.09 |
| κ 30, no true spread | 1.11 | 0.99 | 0.14 | 0.13 | — | 0.070 | 0 | — | −0.00 | −0.03 |
| κ 30 + lineups | 1.23 | 1.05 | 0.34 | 0.03 | 0.09 | 0.169 | 0.086 | 0.12 | — | 0.16 |
| κ 30 + hot nights | 1.10 | 1.06 | 0.28 | 0.40 (cap) | 0.05 | 0.120 | 0.079 | 1.00 | 0.03 | 0.06 |
| **Real games** | **1.05** | **1.05** | | | | | | | | |

Short twos do the same or worse:
- **Pooled μ:** anywhere from −0.20 to 0.45 (truth 0.20).
- **Correlation with the truth:** −0.06 to 0.19.
- **Own-estimate error:** above the league value's in every scenario.

What the table says:

- **The code works:** when π swings wildly (κ 3), it recovers μ = 0.20, ranks players somewhat (0.52), and its own estimates beat the league value, a little (0.067 vs 0.077). On one made-up player with 3,000 games at κ 3, the profile peaks sharply at the true f. At κ 30 it doesn't.
- **At κ 10 and above,** a player's own estimate is worse than the true league value. μ and τ land almost anywhere.
- **"Lineups"** means games with more passes also bring better shots: z ~ N(0, 1) moves logit π by 0.5z and both FG% by 0.15z. It pushes μ to 0.34, and only 12% of the 90% intervals hold the truth.
- **"Hot nights"** means FG% moves from game to game for reasons unrelated to passing (logit sd 0.25). It pushes μ to 0.28.
- **With no true spread,** the method still finds τ = 0.13.
- **The model links its estimates to a player's assisted share** (up to 0.19) even though the true f was drawn without any such link.
- **Which rows look real:**
  - The real games' φ (1.05) is lower than κ 30's, so the real pass share moves less than in any row where the model works.
  - Their φ_fg (1.05) is above the 1.00 of the plain rows and close to "lineups" and "hot nights". So the real games do have game-to-game FG% swings, which the simulation shows can bias the model.

### Real games

| | Rim | Short twos |
|---|---|---|
| φ, φ_fg | 1.05, 1.05 | 1.08, 1.05 |
| Median κ fitted, plain / with offsets | 27 / 39 | 15 / 17 |
| Pooled μ, plain / with offsets | 0.375 / 0.445 (cap) | 0.445 (cap) / 0.375 |
| Pooled τ, plain / with offsets | 0.05 / 0.36 | 0.01 / 0.40 (cap) |
| Players' estimates (posterior means), 5th–95th, plain | 0.363 to 0.383 | 0.444 to 0.445 |
| Same, with offsets | 0.11 to 0.31 | 0.07 to 0.24 |
| Players' maximum-likelihood f at the edge of the grid | 63% / 66% | 76% / 80% |
| Odd vs even games, posterior means, plain / with offsets | **0.71** / 0.21 | −0.03 / −0.01 |
| First two seasons vs last two, posterior means, plain / with offsets | **0.59** / 0.09 (188 players) | 0.08 / 0.03 (119) |
| Same two checks on maximum-likelihood f | 0.06 / 0.01, 0.02 / −0.10 | 0.02 / −0.02, 0.00 / 0.01 |
| Plain vs with offsets, posterior means (maximum-likelihood f) | 0.52 (0.33) | 0.51 (0.28) |
| Estimates vs assisted share, plain / with offsets | 0.33 / 0.23 | −0.01 / 0.03 |
| Same prior on both fits (seasons check): each zone's plain-fit prior (rim μ 0.375, τ 0.05; short μ 0.445, τ 0.01), plain / with offsets | 0.60 / 0.54 | 0.08 / −0.06 |
| Same, prior μ 0.20, τ 0.08 | 0.13 / 0.03 | 0.05 / 0.04 |
| Today's league f (regression across players) | 0.217 | 0.187 |

- **The checks:** each split fits each half on its own, with its own pooling. "Odd vs even" keeps neighbouring games (same role, same teammates) on both sides. "Seasons" doesn't, so it's the stricter check.
- **Something per player repeats at the rim, but only under the plain fit's pooling.**
  - **Where the drop comes from:** the drop from plain to offsets (0.59 to 0.09 across seasons) is the pooling's doing, not the offsets'. With the same prior on both fits, it's 0.60 vs 0.54. With a prior near the league's, it's 0.13 vs 0.03.
  - **Why the offsets can't remove it:** home and away are half and half for everyone, and over a season players meet much the same mix of defences, so the offsets can't remove a per-player effect that holds across seasons.
  - **What repeats:** most likely how each player's profile slopes near f ≈ 0.375–0.4, where that prior sits. Nothing in the simulation repeats like this (at most 0.18).
  - **It isn't a measured pass value:** it spans 0.02 of f, and it follows the assisted share (0.33), which the simulation shows the model does by itself (up to 0.19). Its origin is unexplained.
- **The pooled μ hits the cap (0.445) in two of the four fits** and jumps between fits, as in the "lineups" and "hot nights" rows. It is no evidence that the league's f is too low: that number comes from the regression across players, a different source of information, and this model can't check it.
- **About the offsets (selection):** each game gets the opponent's FG% allowed in the zone that season (leaving the game out), plus half the league's home/away gap.
  - **What they absorb:** FG% allowed partly reflects how many assisted shots a defence gives up (more passes, at the higher p_a). So the offsets absorb some of the very swing the model learns from, as well as opponent quality.
  - **What's missing:** there are no minutes or lineups in the data, so the "lineups" row of the simulation is the only check on lineups.

**Verdict:** keep the league's f at the rim and on short twos. `out/pbp_players.csv` lists every player's estimates and intervals, for the record only.

## Long twos and threes: tracking

- **The ratio:** each player's pull-up FG% over his catch-and-shoot FG%, from the raw tables in `data/tracking/raw/` (2025-26 and 2026-27 so far), summed over both seasons.
- **Who's in:** players with at least 30 attempts of each kind.
- **The page's league value** is the same ratio pooled within players (`paa/tracking.py`). Here each player's log ratio is shrunk toward the league's: log ratio_i ~ Normal(μ, τ² + his sampling variance), μ and τ by maximum likelihood.
- **His own f** is 1 − (today's league ratio) × e^(his shrunk log ratio − μ), so it averages to today's f. The credit uses it floored at 0, as the page's f is; the table below shows it before the floor.
- **The upper bound on τ** is the largest τ within 1.35 log-likelihood of the best, about a one-sided 95% bound.
- **Matching names:**
  - NBA.com names are matched to Basketball-Reference ids by full name (`data/players.json`), then by initial, surname and team (NBA.com's CHA, BKN and PHX are CHO, BRK and PHO), then by games played.
  - No name went unmatched in either season, and no match needed games played to differ by more than 3 (any that did would be listed under `matched_by_games_played_only` in `summary.json`).

| | Threes | Long twos |
|---|---|---|
| Players | 238 | 30 |
| Spread τ of the log ratio, best / upper bound | **0.00** / 0.05 | 0.08 / 0.16 |
| True f across players if τ were at the bound, 5th–95th | 0.07 to 0.21 | −0.23 to 0.28 |
| Players' shrunk f at the bound, 5th–95th (what estimates could show) | 0.12 to 0.16 | −0.08 to 0.19 |
| Median weight on a player's own ratio at the bound | 0.07 | 0.40 |
| Today's league f | 0.143 | 0.058 |
| Last season vs this season (30+ of each kind in both) | −0.00, 65 players (0.06 expected at the bound, noise 0.13) | too few players |

- **Threes:**
  - **No spread shows:** the raw ratios spread no more than sampling noise alone gives. A simulation with the real attempts and no true spread finds a spread of at most 0.024 in 90% of runs, so the method doesn't invent one.
  - **A real spread can't be ruled out:** the most it can be still allows true f from 0.07 to 0.21.
  - **It couldn't be measured anyway:** at that spread, each player's own ratio would get only 7% of the weight, so 90% of players' estimates would stay within about 0.02 of the league's (the extremes are 0.09 and 0.18). The season-to-season check has no power to tell these cases apart.
- **Long twos:**
  - **The estimate:** a spread of 0.08 is the best guess, but the likelihood gain over no spread is only 0.4, so it's no evidence.
  - **The simulation:** with the real attempts and a true spread of 0.08, it finds no spread in 45% of runs. The shrunk values correlate 0.30 with the truth, and their error is 0.078, the same as the league value's.
  - **The intervals:** when a spread is found, the 90% intervals hold the truth 79% of the time, so they're too narrow.
- **Caveat, as for the league value:** catch-and-shoot isn't the same as assisted, and pull-up isn't the same as unassisted. Pull-ups are also taken at different moments of the shot clock.

## What it would change

PAA with assists per game, qualified players only, with shares from this season and last as the page works them out.

**With each player's own share on long twos and threes** (league values at the rim and on short twos):

| | 2025-26 (268 players) | 2026-27 so far (253) |
|---|---|---|
| Own share as estimated: median / 90th pct / max change per game | 0.00 / 0.02 / 0.30 | 0.00 / 0.02 / 0.38 |
| Median / max rank moved | 0 / 29 | 0 / 20 |
| Own share shrunk at the upper τ: median / 90th pct / max change | 0.03 / 0.12 / 0.59 | 0.02 / 0.12 / 0.64 |
| Median / max rank moved | 2 / 57 | 2 / 33 |

Who moves, and by how much, comes from each player's tracking ratio, so it's in `out/local.json` and not in git.

**What is at stake at the rim and on short twos:** each watched player's own f there set to 0.10 or 0.30 instead of the league's (0.217 and 0.187), everyone else unchanged. PAA with assists per game, rank in brackets. Play-by-play only:

| | 2025-26: today | f 0.10 | f 0.30 | 2026-27: today | f 0.10 | f 0.30 |
|---|---|---|---|---|---|---|
| Wembanyama | 0.50 (81) | 1.32 (34) | −0.13 (149) | 1.18 (39) | 2.26 (15) | 0.35 (103) |
| Davis | not qualified | | | −0.38 (167) | 0.55 (83) | −1.16 (220) |
| Gobert | 0.73 (58) | 1.35 (32) | 0.26 (110) | −1.60 (237) | −1.13 (219) | −1.95 (246) |
| Antetokounmpo | 3.30 (5) | 4.33 (3) | 2.53 (9) | 3.04 (6) | 4.11 (3) | 2.17 (15) |
| Jokic | 5.74 (2) | 6.46 (1) | 5.01 (2) | 3.02 (7) | 3.69 (4) | 2.29 (14) |
| Gilgeous-Alexander | 5.82 (1) | 6.03 (2) | 5.64 (1) | 0.94 (58) | 1.23 (39) | 0.70 (71) |
| Curry | 2.24 (14) | 2.57 (9) | 1.94 (17) | 5.00 (1) | 5.25 (1) | 4.77 (1) |
| Duncan Robinson | 0.28 (108) | 0.44 (85) | 0.13 (119) | 0.60 (80) | 0.78 (67) | 0.44 (95) |

- **The swing is about 1.4 to 1.9 PAA per game for rim finishers** (Wembanyama, Davis, Antetokounmpo), 0.8 to 1.1 for Gobert, and 0.3 to 0.6 for shooters.
- **Whether that's worth chasing** depends on the data in the next section.

## What would answer it

- **Per-player at the rim** needs his FG% on shots after a pass, misses included, which play-by-play never gives.
- **NBA.com's per-player passing dashboards** (passes received, with the shots that followed) might give it. They would have to be copied by hand, one page per player, so only for a few players (Wembanyama, Davis, Gobert, Antetokounmpo). Not checked yet.
- **More tracking seasons** would narrow the upper bound on threes, but no single player's estimate could move much there anyway.
