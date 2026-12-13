"""Simulador: compra/venda nas datas de rebalanceamento, sem acesso a preços futuros.

Regra de tempo: a decisão da data t usa preços até o pregão ANTERIOR (t-1) e é
executada no fechamento de t. A estratégia nunca recebe o DataFrame completo.
"""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

import config as C
from universe import universo


@dataclass
class Contexto:
    data: pd.Timestamp            # data da execução (a estratégia não vê o preço dela)
    hist: pd.DataFrame            # preços do universo, janela até t-1
    universo: list[str]
    rf_diario: float              # CDI médio diário na janela (conhecido em t-1)
    pesos_atuais: dict[str, float] = field(default_factory=dict)


def contexto(precos: pd.DataFrame, cdi: pd.Series, i: int, atuais=None) -> Contexto:
    """Tudo o que se sabe antes de decidir no pregão i: preços e CDI dos últimos
    JANELA_MESES meses, até i-1 (o dia i fica de fora)."""
    d = precos.index[i]
    ini = precos.index.searchsorted(d - pd.DateOffset(months=C.JANELA_MESES))
    janela = precos.iloc[ini:i]
    uni = universo(janela)
    return Contexto(d, janela[uni].copy(), uni, float(cdi.iloc[ini:i].mean()), atuais or {})


def datas_rebalanceamento(datas: pd.DatetimeIndex) -> list[pd.Timestamp]:
    """1º pregão de cada trimestre a partir de INICIO_BACKTEST."""
    s = pd.Series(datas, index=datas)
    primeiros = s.groupby(datas.to_period("Q")).head(1)
    return [d for d in primeiros if d >= pd.Timestamp(C.INICIO_BACKTEST)]


def simular(estrategia, precos: pd.DataFrame, cdi: pd.Series, custo: float = C.CUSTO_TRANSACAO,
            capital: float = C.CAPITAL_INICIAL, lote: int = C.LOTE):
    """Retorna (patrimônio diário a partir de INICIO_BACKTEST, log de operações, pesos por data)."""
    datas = precos.index
    px = precos.ffill()                       # para marcar a mercado; decisões usam hist sem ffill
    rebal = set(datas_rebalanceamento(datas))
    i0 = datas.searchsorted(pd.Timestamp(C.INICIO_BACKTEST))   # antes disso: só histórico
    caixa, qtd = capital, pd.Series(0.0, index=precos.columns)
    patrimonio, log, pesos_hist = [], [], {}

    for i in range(i0, len(datas)):
        d = datas[i]
        if i > i0:
            caixa *= 1 + cdi.iloc[i]          # caixa rende CDI
        valor_acoes = float((qtd * px.iloc[i].fillna(0)).sum())
        if d in rebal:
            total = caixa + valor_acoes
            atuais = {t: q * px.iloc[i][t] / total for t, q in qtd.items() if q > 0}
            ctx = contexto(precos, cdi, i, atuais)
            alvo = estrategia(ctx)
            _checar(alvo, ctx.universo)
            preco_hoje = px.iloc[i]
            nova = pd.Series(0.0, index=precos.columns)
            for t, w in alvo.items():
                q = w * total / preco_hoje[t]
                nova[t] = np.floor(q / lote) * lote if lote > 1 else q
            negociado = float(((nova - qtd).abs() * preco_hoje.fillna(0)).sum())
            custos = custo * negociado
            caixa = total - float((nova * preco_hoje.fillna(0)).sum()) - custos
            qtd = nova
            valor_acoes = float((qtd * preco_hoje.fillna(0)).sum())
            log.append({"data": d, "n_acoes": int((qtd > 0).sum()), "giro": negociado / total,
                        "custos": custos, "patrimonio": caixa + valor_acoes})
            pesos_hist[d] = alvo
        patrimonio.append(caixa + valor_acoes)

    return pd.Series(patrimonio, index=datas[i0:], name="patrimonio"), pd.DataFrame(log), pesos_hist


def _checar(alvo: dict, uni: list[str]):
    fora = set(alvo) - set(uni)
    if fora:
        raise ValueError(f"Estratégia escolheu ativos fora do universo: {sorted(fora)}")
    w = np.array(list(alvo.values())) if alvo else np.array([0.0])
    teto = max(C.PESO_MAX, 1 / len(w))       # com menos de 10 ações o teto vira 1/n
    if (w < -1e-9).any() or (w > teto + 1e-6).any() or w.sum() > 1 + 1e-6:
        raise ValueError("Pesos inválidos (negativo, acima do teto ou soma > 1).")
