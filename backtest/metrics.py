"""Métricas de desempenho e teste de Ledoit-Wolf (2008) para diferença de Sharpe."""
import numpy as np
import pandas as pd
from scipy.stats import norm


def resumo(patrimonio: pd.Series, rf: pd.Series, capital: float | None = None) -> dict:
    """capital = valor aplicado no início (inclui o custo da 1ª compra no retorno total)."""
    r = patrimonio.pct_change().dropna()
    ex = r - rf.reindex(r.index)
    acum = patrimonio / patrimonio.cummax() - 1
    anos = len(r) / 252
    base = capital if capital is not None else patrimonio.iloc[0]
    return {
        "patrimonio_final": patrimonio.iloc[-1],
        "retorno_total_%": (patrimonio.iloc[-1] / base - 1) * 100,
        "retorno_anual_%": ((patrimonio.iloc[-1] / base) ** (1 / anos) - 1) * 100,
        "vol_anual_%": r.std() * np.sqrt(252) * 100,
        # anualização por sqrt(252), supondo retornos i.i.d. (Lo, 2002)
        "sharpe_anual": ex.mean() / ex.std() * np.sqrt(252),
        "max_drawdown_%": acum.min() * 100,
        "assimetria": r.skew(),
        "curtose": r.kurt(),
    }


def ledoit_wolf_teste(r1: np.ndarray, r2: np.ndarray) -> tuple[float, float]:
    """Diferença de Sharpe (diário) e p-valor bicaudal, erro-padrão HAC (Ledoit e Wolf, 2008)."""
    r1, r2 = np.asarray(r1), np.asarray(r2)
    T = len(r1)
    m1, m2 = r1.mean(), r2.mean()
    g1, g2 = (r1**2).mean(), (r2**2).mean()
    s1, s2 = g1 - m1**2, g2 - m2**2
    diff = m1 / np.sqrt(s1) - m2 / np.sqrt(s2)
    grad = np.array([g1 / s1**1.5, -g2 / s2**1.5, -m1 / (2 * s1**1.5), m2 / (2 * s2**1.5)])
    Y = np.column_stack([r1 - m1, r2 - m2, r1**2 - g1, r2**2 - g2])
    L = int(np.floor(4 * (T / 100) ** (2 / 9)))         # Newey-West, kernel de Bartlett
    psi = Y.T @ Y / T
    for k in range(1, L + 1):
        G = Y[k:].T @ Y[:-k] / T
        psi += (1 - k / (L + 1)) * (G + G.T)
    se = np.sqrt(grad @ psi @ grad / T)
    return diff, 2 * (1 - norm.cdf(abs(diff) / se))
