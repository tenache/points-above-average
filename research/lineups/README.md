# Lineups, for #52 (#54)

`python -m research.lineups.lineups` from the repo root (`out/check.json`). Nothing here changes the page.

## The question

#52 asks how much of an offensive rebound the rebounder earned. Answering it needs to know who was on the floor for every miss: for the five who could rebound it, and for the five who could take it away. Basketball-Reference's play-by-play lists substitutions, but not who starts each quarter.

## How

- **Who starts a quarter.** The box score has a table for each quarter (and overtime) with every player's minutes in it. Its "Starters" group is the game's starters in every quarter, not that quarter's. A player with minutes in a quarter who has no substitution row there, or whose first one takes him out, started it.
- **From there,** each "X enters the game for Y" row swaps one player for his team. A row's lineups are the ones on the floor when it happened, in page order: a substitution at the same second as a play counts for the rows after it.
- **Stints** run from one substitution to the next, and give each player's rebuilt seconds in each quarter.

## Check (fixed in #54 before it ran on real games)

- Exactly five per team at every moment: starters that aren't five, or a substitution that brings in a player already on the floor (or takes out one who isn't), is a problem.
- Rebuilt seconds per player and quarter (overtime too) within 30 s of the quarter table's, for at least 99% of player-quarters over the 1,566 cached games. A player-quarter on only one side counts as a miss.
- If it fails, the misses are listed and explained before anything uses the lineups.

## Results

**First run: it failed.** 98.95% of 117,255 player-quarters were within 30 s, and 39 games had problems. Two causes, both in the code:
1. **Periods were counted, not read.** Periods came from counting header rows. 23 pages reopen a finished period for a late row, which repeats its header and pushed every later row into the wrong period. The late rows: 20 instant replays, 3 technical fouls, and 2 plays (202611070POR).
   - Now the period is read from the header's id. In a reopened period only its 0:00 rows stay there: 202611070POR has two 3rd-quarter plays under a repeated q2 header.
   - The page's parser had the same bug (#55, PR #56).
   - So did the research reader. It's fixed here too: across the 23 pages, the only change is one possession's start in 202611070POR, from "period" to "unknown". Both kinds are left out of every comparison in #43, #46 and #48, so their saved results don't move.
2. **A substitution at a quarter's first second** (before play) takes out a player with 0 seconds there. He now counts as a starter of that quarter, but only at that second; a 0-second player taken out later is still a problem.

**Now:**
- **Minutes:** 99.91% of 116,799 player-quarters are within 30 s, which passes the 99% bar. Outside the problem games below it's 99.98%.
- **"Exactly five at every moment" still fails, in 17 games (1.1%):**
  - 15 quarters where more than five start: a player enters with no substitution row. Traced in 202510240DAL, where two players come into the 4th quarter with none.
  - 202610220OKC: a Denver player is subbed out three times, but has no seconds in the box score's quarters.
  - 202611180DAL: three 4th-quarter substitutions are stamped 24:00.

**Decision** (proposed here before #52's pre-registration, and changed in review from whole games to quarters). The misses are explained: they're errors in Basketball-Reference's pages, not in the method. #52 leaves out every game-quarter, for both teams, with a problem or a player-quarter beyond the 30 s already fixed: 33 game-quarters in 25 games (about 0.5% of all quarters), listed in `out/check.json` as `excluded_quarters`. Each quarter is rebuilt from its own table, so a bad quarter says nothing about the rest of the game, and no second threshold is picked after the run. The lineups are used everywhere else.
