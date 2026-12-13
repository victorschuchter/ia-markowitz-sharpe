import numpy as np
import pandas as pd
import pytest

import config as C
from engine import Contexto
from robustez import com_config, metricas, recorte
from strategies.markowitz_sem_ia import pesos_markowitz
from strategies.pesos_iguais import estrategia as pesos_iguais


def test_com_config_restaura_mesmo_com_erro():
    antes = C.PESO_MAX
    with pytest.raises(RuntimeError):
        with com_config(PESO_MAX=0.5):
            assert C.PESO_MAX == 0.5
            raise RuntimeError
    assert C.PESO_MAX == antes


def _ctx(n=12, T=60, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2021-01-01", periods=T)
    cols = [f"A{i:02d}" for i in range(n)]
    hist = pd.DataFrame(100 * np.cumprod(1 + rng.normal(0.001, 0.02, (T, n)), axis=0), idx, cols)
    return Contexto(idx[-1], hist, cols, 0.0)


def test_pesos_iguais():
    w = pesos_iguais(_ctx())
    assert sum(w.values()) == pytest.approx(1) and len(set(w.values())) == 1


def test_covariancia_amostral_respeita_restricoes():
    ctx = _ctx()
    with com_config(COVARIANCIA="amostral"):
        w = pesos_markowitz(ctx, ctx.universo)
    assert sum(w.values()) == pytest.approx(1) and max(w.values()) <= C.PESO_MAX + 1e-6


def test_recorte_so_usa_o_trecho_e_o_dia_anterior():
    s = pd.Series(range(10), index=pd.bdate_range("2023-12-25", periods=10), dtype=float)
    r = recorte(s, "2024-01-01", "2024-01-03")
    assert r.index[0] == pd.Timestamp("2023-12-29") and r.index[-1] == pd.Timestamp("2024-01-03")


def test_placebo_sorteia_do_universo_com_tamanho_pedido_e_semente():
    from placebo import estrategia_sorteio
    ctx = _ctx(n=25)
    tam = {ctx.data: 12}
    escolhas = []
    for _ in range(2):
        f = estrategia_sorteio(tam, 7)
        with com_config(PESO_MAX=1.0):        # sem teto: todas as sorteadas podem receber peso
            w = f(ctx)
        assert set(w) <= set(ctx.universo) and len(w) <= 12
        escolhas.append(w)
    assert escolhas[0] == escolhas[1]                 # mesma semente, mesma carteira


def test_placebo_tamanho_exato(monkeypatch):
    import placebo
    monkeypatch.setattr(placebo, "pesos_markowitz", lambda ctx, t: {x: 1 / len(t) for x in t})
    ctx = _ctx(n=25)
    w = placebo.estrategia_sorteio({ctx.data: 12}, 3)(ctx)
    assert len(w) == 12 and set(w) <= set(ctx.universo)


def test_metricas_resume_repeticoes_pela_mediana():
    idx = pd.bdate_range("2021-01-01", periods=300)
    rng = np.random.default_rng(1)
    cdi = pd.Series(0.0001, index=idx)
    cur = {n: pd.Series(1e6 * np.cumprod(1 + rng.normal(0.0005 * k, 0.01, 300)), index=idx)
           for k, n in enumerate(["Ibovespa", "Markowitz sem IA", "r1", "r2", "r3"])}
    t = metricas(cur, cdi, {"r1": "G", "r2": "G", "r3": "G"}).set_index("carteira")
    assert t.at["G", "n_reps"] == 3
    assert t.at["G", "sharpe_min"] <= t.at["G", "sharpe_anual"] <= t.at["G", "sharpe_max"]
    assert 0 <= t.at["G", "p_vs_ibov"] <= 1
