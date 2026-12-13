"""Alterar preços de hoje e do futuro não pode mudar nenhuma decisão tomada hoje."""
import numpy as np
import pandas as pd

from ai.make_prompt import montar
from engine import contexto, datas_rebalanceamento
from load_data import cdi_diario, precos
from strategies.markowitz_sem_ia import estrategia


def test_decisao_nao_ve_o_futuro():
    p = precos()
    cdi = cdi_diario(p.index)
    rng = np.random.default_rng(0)
    for d in datas_rebalanceamento(p.index)[::6]:
        i = p.index.get_loc(d)
        ctx = contexto(p, cdi, i)
        futuro = p.copy()
        futuro.iloc[i:] *= rng.uniform(0.2, 5.0, size=futuro.iloc[i:].shape)   # embaralha o futuro
        cdi2 = cdi.copy()
        cdi2.iloc[i:] *= 10
        ctx2 = contexto(futuro, cdi2, i)
        assert ctx.universo == ctx2.universo
        assert ctx.hist.index[-1] < d                     # última informação é de t-1
        assert estrategia(ctx) == estrategia(ctx2)
        assert montar(ctx, "livre", False, 1) == montar(ctx2, "livre", False, 1)


def test_primeira_janela_e_so_os_12_meses_de_2020():
    p = precos()
    cdi = cdi_diario(p.index)
    d0 = datas_rebalanceamento(p.index)[0]
    assert d0 == pd.Timestamp("2021-01-04")
    ctx = contexto(p, cdi, p.index.get_loc(d0))
    assert ctx.hist.index[0] >= pd.Timestamp("2020-01-04")
    assert ctx.hist.index[0] <= pd.Timestamp("2020-01-10")
    assert ctx.hist.index[-1] == pd.Timestamp("2020-12-30")      # último pregão de 2020
    assert len(ctx.universo) > 100


def test_prompt_anonimo_nao_vaza_tickers_nem_datas():
    p = precos()
    cdi = cdi_diario(p.index)
    d = datas_rebalanceamento(p.index)[4]
    ctx = contexto(p, cdi, p.index.get_loc(d))
    txt = montar(ctx, "markowitz", False, 5)
    assert not any(t in txt for t in p.columns)
    assert not any(str(a) in txt for a in range(2019, 2028))
