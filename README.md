# Points above average

How many points a player scores above the league average, per game and per attempt, for the current NBA and EuroLeague seasons, updated every morning. A toggle at the top of the page switches league (`?league=euroleague`).

## The stat

**PAA per game = (the player's points − the league's points per attempt × his attempts) ÷ his games.** The leaderboard is ranked by it.

**PAA per attempt = the player's points per attempt − the league's points per attempt.**

Positive is better than average. If the league scores 1 point per attempt, a made 2 is +1, and a made 2 followed by a miss is 0.

An **attempt** is a field-goal attempt or a trip to the free-throw line:

- Two or three free throws in one trip count as one attempt, so 2/2 from the line equals a made 2.
- An and-one is one attempt: the extra free throw adds a point to the shot.
- Technical and flagrant free throws are left out, points included: they aren't the player's own shot. So are lone free throws after a take foul, an away-from-play foul, delay of game or defensive three seconds: the team picks who shoots them. A lone free throw after a loose-ball foul is the fouled player's own: one attempt.
- Turnovers don't count.

The league average is total points over total attempts, across every player this season, counted the same way.

## What the page shows

- **Leaderboard**, ranked by PAA per game: players with at least 5 points per *team* game (his season points over the games his team has played), so a good bench player can be compared with a star, and a player who stops playing drops off: 45 points in game 1 stays on the board for 9 team games.
- **Versus teammates**: the player's points per attempt minus the rest of his team's.
- **Last night**: who did especially well and who did badly (ranked by each player's points above average in the game, with his PAA per attempt), among players with at least 10 points in the game.
- **Scatter plots**: attempts or points per game against PAA per attempt, PAA per game or versus teammates.

## EuroLeague

Basketball-Reference has EuroLeague box scores but no play-by-play, so trips to the line can't be counted. There, an **attempt is estimated as FGA + 0.44 × FTA** (Basketball-Reference's own estimate of free-throw trips, as in true shooting), and technical free throws count as the shooter's own. The minimums are scaled to the EuroLeague's lower scoring: 4 points per team game, 7 points for a single game.

Basketball-Reference often leaves players out of a EuroLeague box score. The lines it has are kept, and what each team is missing (its totals minus its players' lines) is saved with the game and reported on the page. A box score whose team totals don't match the final score is refused and tried again next run.

## Data

Play-by-play from [Basketball-Reference](https://www.basketball-reference.com/), fetched politely (one request every few seconds, as its `robots.txt` asks) and only once per game. Each game's counts are saved in `data/` (EuroLeague games in `data/euroleague/games/`, from its box scores, fetched after the NBA's).

Each NBA game also keeps every field-goal attempt in `shots`, one string per shot, `shooter|value|made|distance|kind|passer`: value is 2 or 3 whether it went in or not (around 22–24 ft, distance alone can't tell a long two from a three), made is 1 or 0, distance is in feet (0 "at rim"), kind is the page's words (`jump shot`, `layup`, `dunk`, `hook shot`), and passer is the player in "(assist by …)", empty otherwise. Play-by-play only names a passer on makes. Team heaves at the end of a period ("Team misses heave shot") name no player, so they're in neither `shots` nor anyone's attempts. A stat that needs another split of the shots can read them from `data/` without fetching anything again.

NBA.com's tracking tables (potential assists, catch-and-shoot and pull-up shooting) can't be fetched automatically, so a person copies them about once a month: [docs/nba-tracking-tables.md](docs/nba-tracking-tables.md).

## Running it

- `python -m paa.update` fetches the games played since the last run and builds `site/data.json` and `site/euroleague.json`; `--no-fetch` only builds; `--reparse --cache cache` parses every saved game again (past seasons too) after a parser fix, from cached pages only; add `--fetch-missing` to fetch (politely) the pages the cache doesn't have (a whole past season is about 1,230 pages, 80 minutes). `--no-fetch --past-season 2026 --cache cache` fetches a finished season's regular-season games once (2025-26 here: every game before the first play-in game, without the NBA Cup final), for the averages that top up with last season, and checks that every team has 82. They're saved in `data/games/` too, and the page only reads this season's. The season's regular-season game ids go in `data/seasons/2026.json`: `data/games/` also holds play-in and playoff games of a season that was saved day by day, so use that list to tell its regular season apart (when a season ends, run `--past-season` for it once to write its list; games already saved aren't fetched again).
- The GitHub Action (`.github/workflows/update.yml`) runs every morning at 09:47 UTC (a quiet minute: GitHub often delays or drops timed runs at :00 and :30), commits new games in `data/`, and publishes `site/` on GitHub Pages once the repository variable `PAGES_ENABLED` is `true` (Pages needs a public repository on a free plan).
- Each season: set `SEASON_END_YEAR` and `SEASON_LABEL` in `paa/update.py`. GitHub turns off scheduled workflows after 60 days without commits, so after the summer the schedule has to be turned on again in the Actions tab.
