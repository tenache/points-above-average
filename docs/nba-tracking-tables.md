# NBA.com tracking tables: the monthly copy

> **Status:** the parser, `paa/tracking.py`, is part of pull request [#23](https://github.com/tenache/points-above-average/pull/23). Until it's merged, run step 5 from that branch (`git checkout tracking-guide`).

The assist credit ([#20](https://github.com/tenache/points-above-average/issues/20)) needs to know how often assisted and unassisted jump shots go in. Basketball-Reference's play-by-play can't say, because it never marks an assist on a missed shot. NBA.com's tracking data can, but NBA.com refuses automated requests, so **a person copies three tables from a web browser, about once a month**. It took about 30 minutes the first time, for two seasons (six tables); a monthly copy is three tables, about 10–15 minutes. Anyone can do it with this page.

## When

- **Once a month during the regular season**, in the first week of the month.
- **Once after the regular season ends** (mid-April), so the season's final numbers are saved.
- **Once at the start of a new season (October)**, if the previous season's final copy wasn't done in April: copy last season's tables too (see [A new season](#a-new-season)).

## What you need

- A computer with a web browser (any one; these steps were written on Windows with Chrome).
- This repository on your computer, and Python 3. If you don't have the repository yet, open a terminal and run:

  ```
  git clone https://github.com/tenache/points-above-average.git
  cd points-above-average
  ```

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

   5. **Copy the whole page.** Click on an empty part of the page (not on a link or a button), then press **Ctrl+A** and **Ctrl+C** (on a Mac, **Cmd+A** and **Cmd+C**). It copies menus and other text too; that's fine, the parser finds the table.

6. **Paste and save.** In the text file, press **Ctrl+V**, then **Ctrl+S**. Close the file.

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

It reads the three files, checks them (30 teams, every player on one page and only once, no impossible numbers), prints the league numbers, and writes `data/tracking/2026-27.json`. If a check fails, it says which table and why: copy that table again (step 3) and rerun.

### 6. Save them in the repository

```
git add data/tracking/2026-27.json
git commit -m "NBA.com tracking tables, 2026-27"
git push
```

Once the assist credit is live ([#20](https://github.com/tenache/points-above-average/issues/20)), the next daily update uses the new numbers and the page shows the date they were copied.

## A new season

In October, when a new season starts:

1. In every link above, change the season (for example `2026-27` to `2027-28`). The season appears once in each link.
2. If the season that just ended wasn't copied after its regular season ended, copy its three tables once more now, with its own season in the links and the folder.
3. Update the two tables on this page to the new seasons, and commit the change.
