"""One-time fetch of the box score page of every game whose play-by-play is cached (#48): per-game
minutes, which the play-by-play pages don't have. Cached like every other page, so a rerun only asks
for what's missing.

python -m research.offensive_rebounds.fetch_boxscores
"""

from pathlib import Path

from paa import fetch

ROOT = Path(__file__).resolve().parents[2]


def main():
    fetcher = fetch.Fetcher(cache_dir=ROOT / "cache")
    ids = sorted(p.stem.rsplit("_", 1)[1] for p in (ROOT / "cache").glob("boxscores_pbp_*.html"))
    for n, game_id in enumerate(ids, 1):
        fetcher.get(f"/boxscores/{game_id}.html")
        if n % 100 == 0:
            print(f"{n}/{len(ids)} ({fetcher.requests_made} fetched)", flush=True)
    print(f"done: {len(ids)} games, {fetcher.requests_made} fetched", flush=True)


if __name__ == "__main__":
    main()
