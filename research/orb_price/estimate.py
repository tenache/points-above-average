"""The estimator of #52 (README, *Method*): a lineup-level two-stage least squares slope within team-season,
with the other half's rates as instruments, and a bootstrap that resamples games within each half.

It reads cells: (team, offensive five, defending five, units, the five's offensive rebounds) per game,
plus each player's counts per game (units on offence, offensive rebounds, units on defence, defensive
rebounds). Cells are exact: x, z and their instruments are constant inside one, so weighting by units
gives the unit-level estimate.
"""

import numpy as np


class Data:
    """A dataset as arrays: games sorted by id, alternating between half 0 and half 1."""

    def __init__(self, games, big):
        games = sorted(games, key=lambda g: g["id"])
        players = sorted({p for g in games for p in g["counts"]})
        index = {p: i for i, p in enumerate(players)}
        team_seasons = sorted({(g["season"], c[0]) for g in games for c in g["cells"]}, key=str)
        ts_index = {ts: i for i, ts in enumerate(team_seasons)}
        self.ids = players
        self.players, self.games = len(players), len(games)
        self.team_seasons = len(team_seasons)
        self.game_half = np.arange(len(games)) % 2
        rows = [(g, p, *c) for g, game in enumerate(games) for p, c in game["counts"].items()]
        self.count_g = np.array([r[0] for r in rows])
        self.count_p = np.array([index[r[1]] for r in rows])
        self.counts = np.array([r[2:] for r in rows], dtype=float)  # offence units, orb, defence units, drb
        self.half = []
        for h in (0, 1):
            cells = [(g, game["season"], *c) for g, game in enumerate(games) if g % 2 == h for c in game["cells"]]
            self.half.append({
                "g": np.array([c[0] for c in cells]),
                "ts": np.array([ts_index[(c[1], c[2])] for c in cells]),
                "off": np.array([[index[p] for p in c[3]] for c in cells]),
                "def": np.array([[index[p] for p in c[4]] for c in cells]),
                "big": np.array([[(c[1], p) in big for p in c[3]] for c in cells]),
                "n": np.array([c[5] for c in cells], dtype=float),
                "y": np.array([c[6] for c in cells], dtype=float),
            })

    def rates(self, m, h):
        """Each player's offensive and defensive excess rates per unit in half h, with game weights m. A
        player with no units there counts as average (0)."""
        weight = m[self.count_g] * (self.game_half[self.count_g] == h)
        out = []
        for units, boards in ((0, 1), (2, 3)):
            u = np.bincount(self.count_p, weight * self.counts[:, units], self.players)
            b = np.bincount(self.count_p, weight * self.counts[:, boards], self.players)
            e = b.sum() / u.sum()
            out.append(np.where(u > 0, b / np.maximum(u, 1e-12) - e, 0.0))
        return out


def _columns(cells, rates, split, opponent):
    x_rates, z_rates = rates
    x = x_rates[cells["off"]]
    parts = [(x * cells["big"]).sum(1), (x * ~cells["big"]).sum(1)] if split else [x.sum(1)]
    return np.column_stack(parts + ([z_rates[cells["def"]].sum(1)] if opponent else []))


def _demean(a, w, ts, groups):
    total = np.bincount(ts, w, groups)
    means = np.column_stack([np.bincount(ts, w * a[:, j], groups) for j in range(a.shape[1])])
    means /= np.where(total > 0, total, 1.0)[:, None]
    return a - means[ts]


def fit(data, m=None, split=False, opponent=True, defence=None):
    """{"coef": [s, z] or [s_big, s_rest, z] (no z without the opponent), "reliability": x's, plus the bigs'
    and the rest's if split}.

    Both directions are pooled: units in one half, with that half's rates as regressors and the other
    half's as instruments. Every sum is demeaned within team-season (each half's cells on their own, so
    team-season x half), so e and how hard a team crashes drop out. `defence`, for a check in run.py,
    replaces the defenders' measured rates with given values (one per player, in data.ids' order)."""
    m = np.ones(data.games) if m is None else m
    rates = [data.rates(m, h) for h in (0, 1)]
    if defence is not None:
        rates = [(x_rates, defence) for x_rates, _ in rates]
    parts = 2 if split else 1
    k = parts + opponent
    zx, zy = np.zeros((k, k)), np.zeros(k)
    rel = np.zeros((1 + parts if split else 1, 2))  # rows: x, then the parts; columns: cov(same, other), var(other)
    for h in (0, 1):
        cells = data.half[h]
        w = cells["n"] * m[cells["g"]]
        boards = cells["y"] * m[cells["g"]]
        x = _demean(_columns(cells, rates[h], split, opponent), w, cells["ts"], data.team_seasons)
        z = _demean(_columns(cells, rates[1 - h], split, opponent), w, cells["ts"], data.team_seasons)
        zx += (z * w[:, None]).T @ x
        zy += z.T @ boards
        x_total, z_total = x[:, :parts].sum(1), z[:, :parts].sum(1)
        rel[0] += [(w * x_total * z_total).sum(), (w * z_total ** 2).sum()]
        for j in range(len(rel) - 1):
            rel[j + 1] += [(w * x[:, j] * z[:, j]).sum(), (w * z[:, j] ** 2).sum()]
    return {"coef": np.linalg.solve(zx, zy), "reliability": rel[:, 0] / rel[:, 1]}


def bootstrap(data, reps, rng, split=False, opponent=True):
    """The coefficients of `reps` fits, each on games resampled with replacement within each half."""
    halves = [np.flatnonzero(data.game_half == h) for h in (0, 1)]
    out = []
    for _ in range(reps):
        m = np.zeros(data.games)
        for games in halves:
            m[games] = np.bincount(rng.integers(0, len(games), len(games)), minlength=len(games))
        out.append(fit(data, m, split, opponent)["coef"])
    return np.array(out)
