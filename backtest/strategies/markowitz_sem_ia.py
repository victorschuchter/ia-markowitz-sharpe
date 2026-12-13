"""Carteira de Markowitz sem IA: todo o universo líquido, pesos de Sharpe máximo."""
import numpy as np

import config as C
from markowitz import ledoit_wolf, max_sharpe


def pesos_markowitz(ctx, tickers):
    if not tickers:
        return {}
    ret = ctx.hist[tickers].pct_change(fill_method=None).iloc[1:].fillna(0).to_numpy()
    cov = ledoit_wolf(ret) if C.COVARIANCIA == "ledoit_wolf" else np.cov(ret, rowvar=False, ddof=0).reshape(len(tickers), -1)
    w = max_sharpe(ret.mean(axis=0), cov, rf=ctx.rf_diario,
                   w_max=C.PESO_MAX, seed=C.SEED)
    return {t: float(x) for t, x in zip(tickers, w) if x > 0}


def estrategia(ctx):
    return pesos_markowitz(ctx, ctx.universo)
