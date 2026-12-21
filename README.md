# Points above average

How many points a player scores above the league average, per game and per play, for the current NBA and EuroLeague seasons, updated every morning. A toggle at the top of the page switches league (`?league=euroleague`).

The principles behind every metric here: [ETHOS.md](ETHOS.md).

## The stat

**PAA = the player's points − L × his plays − 0.18 × the steals he gave up**, with `L` the league's points per play. **PAA per game** is that over his games, and the leaderboard is ranked by it. **PAA per play** is his PAA over his plays.

Positive is better than average. If the league scores 1 point per play, a made 2 is +1, a made 2 followed by a miss is 0, and a turnover is −1.

A **play** ends with a field-goal attempt, a trip to the free-throw line or a turnover, and an offensive rebound starts a new one ([#45](https://github.com/tenache/points-above-average/issues/45)). A player's plays are his attempts plus his turnovers. An **attempt** is a field-goal attempt or a trip to the free-throw line:

- Two or three free throws in one trip count as one attempt, so 2/2 from the line equals a made 2.
- An and-one is one attempt: the extra free throw adds a point to the shot.
- Technical and flagrant free throws are left out, points included: they aren't the player's own shot. So are lone free throws after a take foul, an away-from-play foul, delay of game or defensive three seconds: the team picks who shoots them. A lone free throw after a loose-ball foul is the fouled player's own: one attempt.

A **turnover** is one the play-by-play charges to him ("Turnover by …"); it's a **steal** when the line says "steal by". Team turnovers (shot clock, 8 seconds, about 1.5 a game) belong to no player and are left out. A turnover costs `L`, like a miss. A steal costs `L + 0.18`: after a steal the other team's next play scores 0.18 points more than after a dead ball, a defensive rebound or a basket, while a dead-ball turnover hands over nothing extra ([research/turnovers](research/turnovers/), [research/plays](research/plays/)).

**L = (total points − 0.18 × total steals) ÷ total plays**, across every player this season. Taking the steals' extra out of the points keeps the league's PAA at exactly 0: the fast-break points are already in the scorers' points, so charging the 0.18 without it would put the league below 0. Counting plays from players' attempts and turnovers, rather than from the play-by-play's own plays, leaves out end-of-period holds and other plays that belong to no player (research/plays: 2% of plays, 99% explained).

### With assists (NBA)

**PAA with assists** shares each assisted basket between the passer and the shooter ([#20](https://github.com/tenache/points-above-average/issues/20)). For a made, assisted field goal worth `v` points from zone `z`:

- the **passer** gets `f_z × v`, with `f_z = 1 − p_u(z) / p_a(z)`, where `p_a` and `p_u` are the league's FG% on assisted and unassisted shots from that zone;
- the **shooter** gets `(1 − f_z) × v − L`, `L` being the league's points per play;
- on a miss the shooter gets `−L`, as in PAA, and the passer nothing. Free throws stay with the shooter.

Passer plus shooter is `v − L`, the basket's points above average, so nothing is counted twice: across the league, PAA with assists adds up to the same total as PAA (except passes by a player with no plays at all, who has no row). Per assisted attempt the passer averages `(p_a − p_u) × v`, the points the pass adds to the shot's chances.

`f` is worked out every build from this season and last season together (`data/seasons/`, `data/tracking/`):

| Zone | Source |
|---|---|
| At the rim, 0–3 ft | Play-by-play: a no-intercept fit of each player's attempts on his assisted and unassisted makes (attempts = assisted makes / `p_a` + unassisted makes / `p_u`), one row per player and season. Play-by-play only marks assists on makes, so `p_a` can't be counted directly. |
| Short twos, 4–9 ft | The same. |
| Twos from 10 ft | NBA.com tracking: pull-up FG% over catch-and-shoot FG%, each player compared with himself (Mantel–Haenszel), copied by hand ([docs/nba-tracking-tables.md](docs/nba-tracking-tables.md)). On jumpers the play-by-play fit is confounded by who shoots: good pull-up shooters are rarely assisted. |
| Threes | The same, for threes. |

On 2026-12-04 that gave 22% at the rim, 19% on short twos, 6% on long twos and 14% on threes. A share is never below 0. By default the page ranks by PAA, with PAA with assists in its own column; the **Without assists / With assists** toggle ([#28](https://github.com/tenache/points-above-average/issues/28)) switches which one ranks the page, and both columns stay.

- **The fit is unweighted on purpose.** Weighting each player by 1/attempts gives 19% and 15% at the rim and on short twos, but it moves weight to low-volume players, whose make counts are the noisiest, and noise in the makes pulls the fit toward 0. In a simulation with known shares and this data's attempt counts, the unweighted fit came out about 7–10% low (rim .196 for a true .217, short twos .173 for .186) and the weighted fit lower still (.176, .161). Even so, these two are rough: a 95% bootstrap over players gives about 15–28% at the rim and 7–27% on short twos.
- **Game lines with assists** use the same credit as the season rows, game by game, so a player's lines add up to his season total, except passes in a game where he had no play, which has no line (37.6 points over 72 such games so far this season, none of them anywhere near the 10-point minimum). They use this season's current shares, so unlike PAA a past night's number can move a little when the shares are worked out again. With assists, a game is also listed when his points plus his passes' share reach 10, so a passer's 6-point, many-assist night can show up.
- **No split without last season.** A few weeks of one season fit badly, so the column isn't shown until last season's games are saved (`--past-season`) and a tracking copy exists. When a season ends, run `--past-season` for it before the next season's first build.
- **Old copies are flagged** in the build log: last season's tracking copy if it was made before its last game, and this season's if it's more than 45 days older than the latest game (not once it's the season's final copy, all teams at 82 games).

### Steals (NBA)

PAA already charges every turnover to the player who lost the ball; the player who **made** the steal gets nothing there. Three leaderboard columns give him his side ([#74](https://github.com/tenache/points-above-average/issues/74)):

- **Stl / g**: his steals per game.
- **Stl+ / g** = (steals − e × chances) per game, in steals. Chances = his minutes with each team × that team's opponents' field-goal attempts and turnovers per minute (from the play-by-play; a trip to the line can't be stolen); e = the league's steals per chance, so it adds up to 0 over the league. Steals, minutes and the games they're divided by all come from the season totals page, so they're of the same games; on a day when the page has a game our saved games don't yet, his Games column is one short of it. A slight bias: forcing turnovers shortens the other team's plays, so a good stealer raises his own chances a little.
- **With ast + OReb + Stl / g** = With ast + OReb / g + `L` × Stl+ / g: a steal ends the other team's play with nothing, worth a play at the league average. Not `L + 0.18`: the fast break's extra is already in the points of whoever scores it. Every steal above average counts as the stealer's own, as with offensive rebounds; some come from a teammate's deflection, and gambling for steals has costs that aren't counted (fouls, an open defense when the reach misses).
- **A steal counts on both sides.** PAA charges it to the ball handler (`L + 0.18`) and this credits it to the stealer (`L`), as a missed shot is charged to the shooter and its offensive rebound credited to the rebounder. Counted above average, the league still adds up to 0, but one play's value is in two players' numbers.

Season table only, and not one of the main-number buttons: games have no minutes (see #71). The play-by-play's stealers are also saved per game line (`stl`, from games parsed after #74), for a per-game number later; the check compares them with the season totals once every game has them (the build log says how many don't). A player whose only event in a game is a steal now has a line for it, on the defense's team, so in games parsed after #74 that game counts in his games played, as a rebounder's already does (#51).

## What the page shows

- **Without assists / With assists** (NBA): which number ranks the page, PAA or PAA with assists. It changes the leaderboard's order, the tiles, Last night, Best games and the scatter's default axis, never which columns are shown. The choice is in the address (`?assists=1`), so a link opens the same view.
- **Leaderboard**, ranked by PAA per game (or with assists, by the toggle), with both numbers and both ranks shown (NBA): players with at least 5 points per *team* game (his season points over the games his team has played), so a good bench player can be compared with a star, and a player who stops playing drops off: 45 points in game 1 stays on the board for 9 team games.
- **Versus teammates**: the player's points per play minus the rest of his team's, each steal given up counting 0.18 points less, as in PAA.
- **Last night**: who did especially well and who did badly (ranked by each player's points above average in the game, with his PAA per play), among players with at least 10 points in the game (with assists: ranked by PAA with assists, counting his passes' share toward the 10).
- **Scatter plots**: plays or points per game against PAA per play, PAA per game, PAA per game with assists (NBA) or versus teammates.

## EuroLeague

Basketball-Reference has EuroLeague box scores but no play-by-play, so trips to the line can't be counted. There, an **attempt is estimated as FGA + 0.44 × FTA** (Basketball-Reference's own estimate of free-throw trips, as in true shooting), and technical free throws count as the shooter's own. Plays are those attempts plus the players' turnovers from the box score. Box scores don't say which turnovers were steals, so every turnover costs `L` and there's no steal extra. The minimums are scaled to the EuroLeague's lower scoring: 4 points per team game, 7 points for a single game.

Basketball-Reference often leaves players out of a EuroLeague box score. The lines it has are kept, and what each team is missing (its totals minus its players' lines) is saved with the game and reported on the page. A box score whose team totals don't match the final score is refused and tried again next run.

## Data

Play-by-play from [Basketball-Reference](https://www.basketball-reference.com/), fetched politely (one request every few seconds, as its `robots.txt` asks) and only once per game. Each game's counts are saved in `data/` (EuroLeague games in `data/euroleague/games/`, from its box scores, fetched after the NBA's).

Each NBA game also keeps every field-goal attempt in `shots`, one string per shot, `shooter|value|made|distance|kind|passer`: value is 2 or 3 whether it went in or not (around 22–24 ft, distance alone can't tell a long two from a three), made is 1 or 0, distance is in feet (0 "at rim"), kind is the page's words (`jump shot`, `layup`, `dunk`, `hook shot`), and passer is the player in "(assist by …)", empty otherwise. Play-by-play only names a passer on makes. Team heaves at the end of a period ("Team misses heave shot") name no player, so they're in neither `shots` nor anyone's attempts. A stat that needs another split of the shots can read them from `data/` without fetching anything again.

Each player's game line also has `tov` and `stl_tov`: his turnovers, and how many of them were steals; and `stl`, the steals he made (games parsed after #74). Games of 2023-24 and 2024-25 were saved before turnovers were read and don't have them; they're only used for the assist split, which doesn't need them.

NBA.com's tracking tables (potential assists, catch-and-shoot and pull-up shooting) can't be fetched automatically, so a person copies them about once a month: [docs/nba-tracking-tables.md](docs/nba-tracking-tables.md).

## Running it

- `python -m paa.update` fetches the games played since the last run and builds `site/data.json` and `site/euroleague.json`; `--no-fetch` only builds; `--reparse --cache cache` parses every saved game again (past seasons too) after a parser fix, from cached pages only; add `--fetch-missing` to fetch (politely) the pages the cache doesn't have (a whole past season is about 1,230 pages, 80 minutes). `--no-fetch --past-season 2026 --cache cache` fetches a finished season's regular-season games once (2025-26 here: every game before the first play-in game, without the NBA Cup final), for the averages that top up with last season, and checks that every team has 82. They're saved in `data/games/` too, and the page only reads this season's. The season's regular-season game ids go in `data/seasons/2026.json`: `data/games/` also holds play-in and playoff games of a season that was saved day by day, so use that list to tell its regular season apart (when a season ends, run `--past-season` for it once to write its list; games already saved aren't fetched again). For research on earlier seasons ([#31](https://github.com/tenache/points-above-average/issues/31)), the **Fetch a past season** workflow (Actions → Run workflow, with the end year; 2022 is the earliest supported, since earlier seasons had no April play-in to end the regular season by) does this in GitHub Actions, about 90–105 minutes a season, and commits the games; if it stops early, it commits what it has and a second run finishes the season. Run one season at a time, right after the daily update (see the workflow's comment). Its fetched pages are an artifact for 30 days: unpack them into `cache/` before a local `--reparse --cache cache`, which parses every saved season.
- The GitHub Action (`.github/workflows/update.yml`) runs every morning at 09:47 UTC (a quiet minute: GitHub often delays or drops timed runs at :00 and :30), commits new games in `data/`, and publishes `site/` on GitHub Pages once the repository variable `PAGES_ENABLED` is `true` (Pages needs a public repository on a free plan).
- Each season: set `SEASON_END_YEAR` and `SEASON_LABEL` in `paa/update.py`. GitHub turns off scheduled workflows after 60 days without commits, so after the summer the schedule has to be turned on again in the Actions tab.
