# NBA.com tracking tables: the monthly copy

The assist credit ([#20](https://github.com/tenache/points-above-average/issues/20)) needs to know how often assisted and unassisted jump shots go in. Basketball-Reference's play-by-play can't say, because it never marks an assist on a missed shot. NBA.com's tracking data can, but NBA.com refuses automated requests, so **a person copies three tables from a web browser, about once a month**. It took about 30 minutes the first time, for two seasons (six tables); a monthly copy is three tables, about 10–15 minutes. Anyone can do it with this page.

## When

- **Once a month during the regular season**, in the first week of the month.
- **Once after the regular season ends** (mid-April), so the season's final numbers are saved.
- **Once at the start of a new season (October)**, if the previous season's final copy wasn't done in April: copy last season's tables too (see [A new season](#a-new-season)).

## What you need

- A computer with a web browser (any one; these steps were written on Windows with Chrome).
- This repository on your computer, and Python 3 with the repository's packages. If you don't have them yet, open a terminal and run:

  ```
  git clone https://github.com/tenache/points-above-average.git
  cd points-above-average
  python -m pip install -r requirements.txt
  ```

  On a Mac, type `python3` wherever this page says `python`.

All commands below are run in a terminal **from the repository folder** (the folder that has `README.md` in it).

## The tables

Three tables per season. The links set the season, *Regular Season* and *Totals*.

**This season (2026-27):**

| Save it as | Open this page |
|---|---|
| `team-passing.txt` | https://www.nba.com/stats/teams/passing?Season=2026-27&SeasonType=Regular%20Season&PerMode=Totals |
| `player-catch-shoot.txt` | https://www.nba.com/stats/players/catch-shoot?Season=2026-27&SeasonType=Regular%20Season&PerMode=Totals |
| `player-pull-up.txt` | https://www.nba.com/stats/players/pullup?Season=2026-27&SeasonType=Regular%20Season&PerMode=Totals |

**Last season (2025-26), once only:**

| Save it as | Open this page |
|---|---|
| `team-passing.txt` | https://www.nba.com/stats/teams/passing?Season=2025-26&SeasonType=Regular%20Season&PerMode=Totals |
| `player-catch-shoot.txt` | https://www.nba.com/stats/players/catch-shoot?Season=2025-26&SeasonType=Regular%20Season&PerMode=Totals |
| `player-pull-up.txt` | https://www.nba.com/stats/players/pullup?Season=2025-26&SeasonType=Regular%20Season&PerMode=Totals |

What they hold, in plain words:

- **Team passing:** for each team, its assists and its *potential assists* (passes to a teammate who shoots right away, made or missed). Assists ÷ potential assists is how often an assisted shot goes in.
- **Player catch & shoot:** each player's jump shots from 10 feet or more, taken without a dribble. Close to "assisted".
- **Player pull-up:** each player's jump shots from 10 feet or more, taken after one dribble or more. Close to "unassisted".

## Steps

### 1. Get the latest version of the repository

```
git pull
```

### 2. Make the folder for the season

Each season's tables go in their own folder, `data/tracking/raw/<season>/`. Git ignores this folder: the tables are NBA.com's, so they stay on your computer and only the league numbers worked out from them go into this public repository.

Windows (PowerShell):

```
New-Item -ItemType Directory -Force data\tracking\raw\2026-27
```

Mac or Linux:

```
mkdir -p data/tracking/raw/2026-27
```

For last season, run the same command with `2025-26` instead of `2026-27`.

### 3. Copy each table

Do this for each row of the table above, one at a time.

1. **Open the text file** you'll paste into. Windows (PowerShell), for the first table:

   ```
   notepad data\tracking\raw\2026-27\team-passing.txt
   ```

   Notepad asks whether to create the file: click **Yes**. If the file is already there from last month, it opens with last month's text: select it all (Ctrl+A) and delete it.

   Mac: `touch data/tracking/raw/2026-27/team-passing.txt && open -e data/tracking/raw/2026-27/team-passing.txt`

2. **Open the page** from the table above in your browser.

3. **Check the filters** above the table. They should say:
   - **Season:** 2026-27 (or 2025-26 for last season)
   - **Season Type:** Regular Season
   - **Per Mode:** Totals

   If one is different, change it with its dropdown. The link is meant to set them, but the site sometimes ignores it.

4. **Player pages only: show every player.** Below the table there's a page selector (*Page 1 of 10*, say). Open it and pick **All**, the last option. Scroll to the bottom: the last names should start with Z. If the table stops at 50 rows (names starting with A or B), the page selector is still on page 1, and the parser will refuse the file.

5. **Copy the table, from its header to its last row.** Click just before the first column's name (*Team* or *PLAYER*), scroll to the bottom of the table, hold **Shift** and click just after the last number of the last row (or drag down instead of Shift+click), then press **Ctrl+C** (on a Mac, **Cmd+C**).

6. **Paste and save.** In the text file, press **Ctrl+V**, then **Ctrl+S** (on a Mac, **Cmd+V** and **Cmd+S**). Close the file. If your editor asks for an encoding, pick UTF-8.

### 4. Check the files are there

Windows (PowerShell):

```
Get-ChildItem data\tracking\raw\2026-27
```

Mac or Linux:

```
ls -l data/tracking/raw/2026-27
```

You should see three files, each bigger than a few KB. A file of 0 bytes means the paste didn't save: do that table again.

### 5. Work out the league numbers

```
python -m paa.tracking 2026-27
```

It reads the three files, checks them, prints the league numbers, and writes `data/tracking/2026-27.json`. It refuses, and saves nothing, when:

- a file is missing, empty, or not UTF-8;
- a table is from the wrong page (each table has its own columns), or two tables are in each other's files;
- a player table is missing pages (50 rows, fewer players than the saved games have, or fewer than the last copy);
- a table is from another season (games played don't match);
- one file is more than 3 days older than the others (it wasn't copied again).

The message says which table and why: copy that table again (step 3) and rerun.

### 6. Save them in the repository

```
git add data/tracking/2026-27.json
git commit -m "NBA.com tracking tables, 2026-27"
git push
```

Once the assist credit is live ([#20](https://github.com/tenache/points-above-average/issues/20)), the next daily update uses the new numbers and the page shows the date they were copied.

## A new season

In October, when a new season starts:

1. Set the new season in the app first: `SEASON_END_YEAR` and `SEASON_LABEL` in `paa/update.py`, committed and pushed, and the daily update's schedule turned back on in GitHub's Actions tab (see the README, *Running it*). The parser refuses a season after the one the app follows, and the new season's first copy needs its games saved by the daily update.
2. On this page, replace every `2026-27` with the new season (for example `2027-28`) and every `2025-26` with the season that just ended. That covers the links, the folder names and the commands. Commit the change.
3. If the season that just ended wasn't copied after its regular season ended, copy its three tables once more now, with its own season in the links and the folder. The parser checks that every team has played 82 games (for a shorter season, change `SEASON_GAMES` in `paa/tracking.py`).
