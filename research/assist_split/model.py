"""Players' values shrunk from the other folds, the absence sums, and the team-game regression (#37)."""

import numpy as np

from research.assist_split.data import FOLDS

PRIOR_GAMES = 10  # a player's per-game covariance is pulled toward the pooled one with this many games' weight
BOOT = 2000


def moments(vals, ps_rows, n_ps):
    """Per player-season: games, mean of the value columns and their per-game covariance (n-1)."""
    d = vals.shape[1]
    n = np.bincount(ps_rows, minlength=n_ps).astype(float)
    total = np.stack([np.bincount(ps_rows, vals[:, j], n_ps) for j in range(d)], 1)
    mean = total / np.maximum(n, 1)[:, None]
    dev = vals - mean[ps_rows]
    cov = np.empty((n_ps, d, d))
    for i in range(d):
        for j in range(i, d):
            cov[:, i, j] = cov[:, j, i] = np.bincount(ps_rows, dev[:, i] * dev[:, j], n_ps)
    cov /= np.maximum(n - 1, 1)[:, None, None]
    return n, mean, cov


def per_game_cov(n, mean, cov, att_col=0):
    """Each player's per-game covariance, pulled toward the pooled one (scaled by his attempts, since
    a player who shoots more swings more) with PRIOR_GAMES games' weight."""
    ok = n >= PRIOR_GAMES
    scale = np.maximum(mean[:, att_col], 1) / mean[ok, att_col].mean()
    pooled = cov[ok].mean(0)[None] * scale[:, None, None]
    w = np.maximum(n - 1, 0)[:, None, None]
    return (w * cov + PRIOR_GAMES * pooled) / (w + PRIOR_GAMES)


def shrink(mean, noise, keep):
    """Empirical Bayes: each player's mean ~ N(true, noise), true ~ N(mu, sigma), fitted on the rows in
    keep. Returns posterior means and covariances for every row (rows with no games get mu, sigma)."""
    mu = mean[keep].mean(0)
    sigma = np.cov(mean[keep].T) - noise[keep].mean(0)
    w, v = np.linalg.eigh(sigma)
    sigma = (v * np.maximum(w, 1e-6 * w.max())) @ v.T  # keep it a covariance
    gain = np.linalg.solve(sigma[None] + noise, np.broadcast_to(sigma, noise.shape))  # (sigma+noise)^-1 sigma
    post = mu + np.einsum("nij,nj->ni", gain.transpose(0, 2, 1), mean - mu)
    post_cov = sigma[None] - np.einsum("ij,njk->nik", sigma, gain)
    return post, post_cov, mu, sigma


def fold_values(vals, ps_rows, pg_season, pg_fold, ps_season, folds=FOLDS):
    """(n_ps, folds, d): each tracked player-season's shrunk values from his games outside each fold,
    shrunk within his season. vals: per-game values (n_pg, d); ps_rows: the player-season row of each
    player game (−1 if untracked)."""
    n_ps, d = len(ps_season), vals.shape[1]
    out = np.empty((n_ps, folds, d))
    tracked = ps_rows >= 0
    for k in range(folds):
        use = tracked & (pg_fold != k)
        n, mean, cov = moments(vals[use], ps_rows[use], n_ps)
        noise = per_game_cov(n, mean, cov) / np.maximum(n, 1)[:, None, None]
        noise[n == 0] = 1e6 * np.eye(d)  # no games: the season's average
        for s in np.unique(ps_season):
            rows = ps_season == s
            post, *_ = shrink(mean[rows], noise[rows], n[rows] >= 2)
            out[rows, k] = post
    return out


def season_values(vals, ps_rows, ps_season):
    """Whole-season shrunk values and their posterior covariances, plus per-game covariances, per
    tracked player-season (for the simulation's true values and noise, and the previous-season check)."""
    n_ps, d = len(ps_season), vals.shape[1]
    tracked = ps_rows >= 0
    n, mean, cov = moments(vals[tracked], ps_rows[tracked], n_ps)
    pgc = per_game_cov(n, mean, cov)
    noise = pgc / np.maximum(n, 1)[:, None, None]
    post, post_cov = np.empty((n_ps, d)), np.empty((n_ps, d, d))
    priors = {}
    for s in np.unique(ps_season):
        rows = ps_season == s
        post[rows], post_cov[rows], mu, sigma = shrink(mean[rows], noise[rows], n[rows] >= 2)
        priors[int(s)] = (mu, sigma)
    return {"n": n, "mean": mean, "post": post, "post_cov": post_cov, "per_game_cov": pgc, "priors": priors}


def absence_sums(pairs, values, fold, n_tg):
    """(n_tg, d): per team game, the sum of its absent players' values. values: (n_ps, folds, d) by
    fold, or (n_ps, d) when they don't depend on the game's fold."""
    rows, ps = pairs[:, 0], pairs[:, 1]
    v = values[ps, fold[rows]] if values.ndim == 3 else values[ps]
    out = np.zeros((n_tg, v.shape[1]))
    np.add.at(out, rows, v)
    return out


def nuisance(tg):
    """Columns besides the absences: home, rest (team and opponent, 0 and 1 day against 2 or more) and
    each opponent's season level (one opponent per season left out)."""
    cols = [tg["home"].astype(float)]
    for key in ("rest", "opp_rest"):
        for r in (0, 1):
            cols.append((tg[key] == r).astype(float))
    for s in np.unique(tg["season"]):
        for o in sorted(set(tg["opp"][tg["season"] == s]))[1:]:
            cols.append(((tg["season"] == s) & (tg["opp"] == o)).astype(float))
    return np.stack(cols, 1)


def demean(x, group):
    """x minus its mean within each group (the team's level)."""
    _, g = np.unique(group, return_inverse=True)
    n = np.bincount(g)
    if x.ndim == 1:
        return x - (np.bincount(g, x) / n)[g]
    return x - np.stack([np.bincount(g, x[:, j]) / n for j in range(x.shape[1])], 1)[g]


class Fit:
    """y = group level + nuisance + (−S) b + e, by least squares; b is what the team loses per unit of
    its absent players' values. Rows are grouped by offence team for the bootstrap, which resamples
    teams (franchises, all seasons together)."""

    def __init__(self, y, S, Z, group, cluster, rows=None):
        rows = np.arange(len(y)) if rows is None else rows
        X = demean(np.hstack([-S[rows], Z[rows]]), group[rows])
        self.k = S.shape[1]
        X = X[:, np.r_[np.ones(self.k, bool), np.abs(X[:, self.k:]).max(0) > 1e-12]]  # drop unused nuisance columns
        yd = demean(y[rows], group[rows])
        self.X, self.y = X, yd
        self.teams, t = np.unique(cluster[rows], return_inverse=True)
        self.xtx = np.stack([X[t == i].T @ X[t == i] for i in range(len(self.teams))])
        self.xty = np.stack([X[t == i].T @ yd[t == i] for i in range(len(self.teams))])
        self.coef = self.solve(np.ones(len(self.teams)))
        self.resid = yd - X @ self.coef

    def solve(self, w):
        a = np.tensordot(w, self.xtx, 1)
        b = np.tensordot(w, self.xty, 1)
        try:
            return np.linalg.solve(a, b)
        except np.linalg.LinAlgError:
            return np.linalg.lstsq(a, b, rcond=None)[0]

    @property
    def b(self):
        return self.coef[:self.k]

    def boot(self, rng, reps=BOOT):
        """(reps, k) bootstrap draws of b."""
        counts = rng.multinomial(len(self.teams), np.full(len(self.teams), 1 / len(self.teams)), size=reps)
        a = np.einsum("rt,tij->rij", counts.astype(float), self.xtx)
        b = np.einsum("rt,ti->ri", counts.astype(float), self.xty)
        return np.linalg.solve(a, b[..., None])[..., 0][:, :self.k]


def interval(draws, q=(5, 95)):
    lo, hi = np.percentile(draws, q, axis=0)
    return lo, hi
