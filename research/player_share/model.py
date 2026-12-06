"""The per-player model for rim and short twos (#34), shared by player_share.py and simulate.py.

One player, one zone. In game g he takes N shots there; a share pi_g of them come off a pass. Assisted
shots go in with p_a, unassisted ones with p_u, and f = 1 - p_u / p_a is what the pass adds (the
passer's share today, league-wide, in paa/stats.py). Play-by-play gives N, the assisted makes A and the
unassisted makes U, never which misses came off a pass.

With one pi for all his games, (N, A, U) only pins down pi x p_a and (1 - pi) x p_u: f isn't identified.
What identifies it is pi moving from game to game. A game with more passes moves A up and U down in the
ratio p_a : p_u, so the size of that swing against binomial noise says how much better his assisted shots
go in. pi_g ~ Beta(alpha, beta) per player; the likelihood sums over the unseen count of assisted shots.

Optionally a known offset c_g (opponent's defence in the zone, home or away) moves both FG% on the logit
scale, so games against weak defences don't pass for games with good passes.

profile() gives the profile log-likelihood of f on GRID; eb() pools players: f_i ~ Normal(mu, tau^2),
mu and tau by maximum marginal likelihood on the grid, then each player's posterior on the grid.
"""

import numpy as np
from scipy.optimize import minimize
from scipy.special import betaln, expit, gammaln, logit, logsumexp

GRID = np.round(np.arange(-0.35, 0.476, 0.05), 3)  # f values where the profile is worked out
FINE = np.round(np.arange(-0.35, 0.4751, 0.005), 4)  # where it's interpolated, for pooling
TAUS = np.concatenate([[0.0], np.geomspace(0.005, 0.4, 40)])


class Player:
    """One player's games in one zone, as the arrays the likelihood needs. Games with no shot there are
    dropped. Without offsets, identical (N, A, U) games are merged with a weight, which is much faster."""

    def __init__(self, n, a, u, c=None):
        n, a, u = (np.asarray(x, dtype=np.int64) for x in (n, a, u))
        keep = n > 0
        n, a, u = n[keep], a[keep], u[keep]
        if c is None:
            rows, w = np.unique(np.stack([n, a, u], 1), axis=0, return_counts=True)
            n, a, u, c = rows[:, 0], rows[:, 1], rows[:, 2], np.zeros(len(rows))
        else:
            c = np.asarray(c, dtype=float)[keep]
            w = np.ones(len(n))
        self.n, self.a, self.u, self.c, self.w = n, a, u, c, w.astype(float)
        k = np.arange(n.max() + 1)[None, :]
        nn, aa, uu = n[:, None], a[:, None], u[:, None]
        self.ok = (k <= nn) & (k >= aa) & (nn - k >= uu)
        kk = np.where(self.ok, k, 0)
        rest = np.where(self.ok, nn - k, 0)
        # Everything that doesn't depend on the parameters: binomial coefficients.
        self.const = (gammaln(nn + 1) - gammaln(kk + 1) - gammaln(rest + 1)
                      + gammaln(kk + 1) - gammaln(aa + 1) - gammaln(np.maximum(kk - aa, 0) + 1)
                      + gammaln(rest + 1) - gammaln(uu + 1) - gammaln(np.maximum(rest - uu, 0) + 1))
        self.k, self.rest, self.nn, self.aa, self.uu = kk, rest, nn, aa, uu
        self.shots = int((n * self.w).sum())

    def loglik(self, f, x, la, lb):
        """log L at f, with x = logit p_a, alpha = e^la, beta = e^lb."""
        pa = expit(x)
        pu = pa * (1 - f)
        if not 1e-4 < pu < 0.999:
            return -1e6 * (1 + abs(pu - 0.5))  # outside: steep, but with a slope back in
        alpha, beta = np.exp(la), np.exp(lb)
        lpa = np.log(expit(x + self.c))[:, None]
        lqa = np.log(expit(-(x + self.c)))[:, None]
        xu = logit(pu) + self.c
        lpu = np.log(expit(xu))[:, None]
        lqu = np.log(expit(-xu))[:, None]
        k, rest = self.k, self.rest
        terms = (self.const + betaln(k + alpha, rest + beta) - betaln(alpha, beta)
                 + self.aa * lpa + (k - self.aa) * lqa + self.uu * lpu + (rest - self.uu) * lqu)
        terms = np.where(self.ok, terms, -np.inf)
        return float((logsumexp(terms, axis=1) * self.w).sum())


def _start(p):
    made = (p.a + p.u) * p.w
    fg = made.sum() / max(p.shots, 1)
    ast = (p.a * p.w).sum() / max(made.sum(), 1)
    return np.array([logit(min(max(fg * 1.1, 0.05), 0.95)), np.log(max(ast, 0.05) * 20), np.log(max(1 - ast, 0.05) * 20)])


def _feasible(x, f):
    """A start where p_a and p_u = p_a (1 - f) are both under 0.97."""
    x = x.copy()
    x[0] = min(x[0], logit(0.97 / max(1, 1 - f)))
    return x


def profile(p, grid=GRID):
    """Profile log-likelihood of f on the grid (nuisance p_a, alpha, beta maximised at each point),
    plus the nuisance values at the best grid point."""
    out = np.empty(len(grid))
    x0 = _start(p)
    best = (-np.inf, None)
    order = np.argsort(np.abs(grid - 0.2))  # start near the league value and walk outwards
    starts = {}
    for i in order:
        f = grid[i]
        near = min(starts, key=lambda j: abs(grid[j] - f)) if starts else None
        x = _feasible(starts[near] if near is not None else x0, f)
        bounds = [(-6, 6), (np.log(0.05), np.log(2000)), (np.log(0.05), np.log(2000))]
        res = None
        for x1 in (x, _feasible(x0, f)):  # the neighbour's answer, and a fresh start
            r = minimize(lambda v: -p.loglik(f, *v), x1, method="L-BFGS-B", bounds=bounds)
            if res is None or r.fun < res.fun:
                res = r
        out[i] = -res.fun
        starts[i] = res.x
        if out[i] > best[0]:
            best = (out[i], res.x)
    x, la, lb = best[1]
    a, b = np.exp(la), np.exp(lb)
    return out, {"p_a": float(expit(x)), "pi": float(a / (a + b)), "kappa": float(a + b)}


def fine(prof, grid=GRID):
    """The profile interpolated onto FINE (shape-preserving, so no overshoot between grid points), floored
    60 below its peak: a likelihood ratio of e^-60 is zero either way, and the floor keeps one bad point
    from bending the curve."""
    from scipy.interpolate import PchipInterpolator
    return PchipInterpolator(grid, np.maximum(prof, prof.max() - 60))(FINE)


def eb(profiles):
    """Pool players' profile log-likelihoods (rows, on FINE): f_i ~ Normal(mu, tau^2).
    Returns mu, tau, the log-likelihood ratio of the best tau against tau = 0, and posteriors."""
    L = np.asarray(profiles)
    L = L - L.max(axis=1, keepdims=True)
    lik = np.exp(L)
    best = (-np.inf, None, None)
    at_zero = -np.inf
    for tau in TAUS:
        for mu in FINE[(FINE > -0.2) & (FINE < 0.45)][::2]:
            if tau == 0:
                # Every player has f = mu exactly: the marginal is his likelihood at mu.
                i = np.argmin(np.abs(FINE - mu))
                m = np.log(lik[:, i] + 1e-300).sum()
                at_zero = max(at_zero, m)
            else:
                prior = np.exp(-0.5 * ((FINE - mu) / tau) ** 2)
                prior /= prior.sum()
                m = np.log(lik @ prior + 1e-300).sum()
            if m > best[0]:
                best = (m, mu, tau)
    _, mu, tau = best
    if tau == 0:
        post = np.zeros_like(lik)
        post[:, np.argmin(np.abs(FINE - mu))] = 1
    else:
        prior = np.exp(-0.5 * ((FINE - mu) / tau) ** 2)
        post = lik * prior
        post /= post.sum(axis=1, keepdims=True)
    return {"mu": float(mu), "tau": float(tau), "lr_vs_tau0": float(best[0] - at_zero), "post": post}


def posterior(profiles, mu, tau):
    """Posteriors on FINE under a given prior Normal(mu, tau^2), for comparing fits under one prior."""
    L = np.asarray(profiles)
    lik = np.exp(L - L.max(axis=1, keepdims=True))
    post = lik * np.exp(-0.5 * ((FINE - mu) / tau) ** 2)
    return post / post.sum(axis=1, keepdims=True)


def summarise(post):
    """Posterior mean and 90% interval for each row of posteriors on FINE."""
    cdf = np.cumsum(post, axis=1)
    mean = post @ FINE
    lo = FINE[np.argmax(cdf >= 0.05, axis=1)]
    hi = FINE[np.argmax(cdf >= 0.95, axis=1)]
    return mean, lo, hi


def mle(prof_fine):
    """The f where the interpolated profile peaks, and its 90% likelihood interval (drop of 1.35)."""
    i = int(np.argmax(prof_fine))
    inside = FINE[prof_fine >= prof_fine[i] - 1.353]
    return float(FINE[i]), float(inside.min()), float(inside.max())


def simulate(n, f, pa, pi, kappa, rng, shift_sd=0.0, pi_shift=0.0, hot_sd=0.0):
    """One player's games: N shots per game (the real counts), his true f, p_a, mean pi and kappa.
    Confounding, all on the logit scale and per game: z ~ N(0, 1) moves both FG% by shift_sd x z and the
    pass share by pi_shift x z (a good-passing lineup that also gets better shots); hot_sd adds a hot or
    cold night to both FG% that has nothing to do with passing."""
    n = np.asarray(n)
    g = len(n)
    z = rng.standard_normal(g)
    pis = rng.beta(pi * kappa, (1 - pi) * kappa, g)
    if pi_shift:
        pis = expit(logit(np.clip(pis, 1e-6, 1 - 1e-6)) + pi_shift * z)
    move = shift_sd * z + hot_sd * rng.standard_normal(g)
    pu = pa * (1 - f)
    k = rng.binomial(n, pis)
    a = rng.binomial(k, expit(logit(pa) + move))
    u = rng.binomial(n - k, expit(logit(pu) + move))
    return a, u
