"""Carteira tangente de Markowitz (máximo índice de Sharpe), long-only com peso máximo."""
import numpy as np
from scipy.optimize import minimize


def ledoit_wolf(X: np.ndarray) -> np.ndarray:
    """Covariância com encolhimento de Ledoit-Wolf (2004) para alvo identidade escalada.

    X: T x N retornos. Necessário porque com janela curta (T < N) a amostral é singular.
    """
    T, N = X.shape
    Xc = X - X.mean(axis=0)
    S = Xc.T @ Xc / T
    mu = np.trace(S) / N
    F = mu * np.eye(N)
    d2 = np.sum((S - F) ** 2)
    b2 = sum(np.sum((np.outer(x, x) - S) ** 2) for x in Xc) / T**2
    delta = min(b2, d2) / d2 if d2 > 0 else 1.0
    return delta * F + (1 - delta) * S


def max_sharpe(mu: np.ndarray, cov: np.ndarray, rf: float = 0.0, w_max: float = 0.10,
               n_starts: int = 5, seed: int = 42) -> np.ndarray:
    """max (w'mu - rf)/sqrt(w'Σw)  s.a.  Σw = 1, 0 <= w <= w_max."""
    n = len(mu)
    if n == 0:
        return np.array([])
    w_max = max(w_max, 1.0 / n)               # garante viabilidade com poucos ativos
    ex = mu - rf

    def neg_sharpe(w):
        v = np.sqrt(w @ cov @ w)
        return -(w @ ex) / v

    def grad(w):
        cw = cov @ w
        v = np.sqrt(w @ cw)
        return -(ex * v - (w @ ex) * cw / v) / v**2

    rng = np.random.default_rng(seed)
    starts = [np.full(n, 1.0 / n)]
    for _ in range(n_starts - 1):
        w0 = np.minimum(rng.dirichlet(np.ones(n)), w_max)
        starts.append(w0 / w0.sum())
    cons = [{"type": "eq", "fun": lambda w: w.sum() - 1, "jac": lambda w: np.ones(n)}]
    best, best_val = starts[0], neg_sharpe(starts[0])
    for w0 in starts:
        res = minimize(neg_sharpe, w0, jac=grad, method="SLSQP", bounds=[(0, w_max)] * n,
                       constraints=cons, options={"maxiter": 500, "ftol": 1e-12})
        w = np.clip(res.x, 0, w_max)
        w /= w.sum()
        if neg_sharpe(w) < best_val:
            best, best_val = w, neg_sharpe(w)
    best[best < 1e-6] = 0
    return best / best.sum()
