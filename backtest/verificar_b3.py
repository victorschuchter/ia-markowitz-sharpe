"""Confere os retornos diários do Yahoo com o COTAHIST da B3 e corrige os dias errados.

Compara o retorno do Close do Yahoo (sem proventos) com o retorno do preço bruto da
B3, ajustado pelos eventos oficiais (desdobramento, grupamento, bonificação, cisão).
Classes de cada dia sinalizado:
  A  Yahoo confere com a B3                         -> mantém
  B  salto só no Yahoo (B3 não confirma)            -> usa o retorno da B3
  C  evento B3 (split/bonificação/cisão) que o Yahoo não ajustou -> usa o retorno B3 ajustado
  D  ambíguo (evento sem fator, salto só na B3, razão exata sem evento) -> não corrige
A parte de proventos do Adj Close do Yahoo é preservada em todos os casos.
Saídas: data/adj_close_corrigido.pkl e output/verificacao_b3.xlsx
"""
import numpy as np
import pandas as pd

import config as C
from b3_cotahist import fechamentos
from eventos_b3 import RAZAO, eventos, isin_para_ticker
from load_data import close, precos_yahoo

TOL = 0.05           # diferença máxima aceita entre retornos (5 p.p.)
SALTO = 0.40         # salto que sempre é conferido
RAZOES_SPLIT = [2, 3, 4, 5, 8, 10, 20, 25, 50, 100, 1.05, 1.1, 1.2, 1.25, 1.5]


def razao_exata(r: float) -> float | None:
    """Se 1+r for (quase) exatamente uma razão típica de desdobramento/grupamento."""
    for k in RAZOES_SPLIT:
        for alvo in (k, 1 / k):
            if abs((1 + r) / alvo - 1) < 0.003:
                return alvo
    return None


def classificar(ry: float, rb: float, ev: dict | None, preco_antes: float, ret_cisao=None):
    """Retorna (classe, retorno corrigido ou None, motivo)."""
    if ev:
        if ret_cisao is not None:
            ref = ret_cisao
        elif np.isnan(ev["razao"]):
            return "D", None, "evento sem fator (cisão sem ativo cotado, restituição, resgate)"
        else:
            ref = (1 + rb) * ev["razao"] - 1
        if abs(ry - ref) <= TOL:
            return "A", None, "Yahoo ajustou o evento corretamente"
        return "C", ref, "evento B3 não ajustado (ou mal ajustado) pelo Yahoo"
    if abs(ry - rb) <= TOL:
        if abs(rb) > 0.04 and preco_antes >= 1 and razao_exata(rb):
            return "D", None, "salto com razão exata de split/grupamento, sem evento registrado na B3"
        return "A", None, "Yahoo confere com a B3"
    if abs(ry) > abs(rb):
        return "B", rb, "salto só no Yahoo; B3 não confirma"
    return "D", None, "salto só na B3 (possível evento não registrado na API)"


def eventos_por_dia(ev: pd.DataFrame, tickers, datas: pd.DatetimeIndex) -> dict:
    """(data ex, ticker) -> {tipo, razao, cisoes=[(ticker novo, ações por ação)]}.
    Data ex = 1º pregão depois da data com."""
    out = {}
    for _, e in ev.iterrows():
        pos = datas.searchsorted(e["data_com"], side="right")
        if pos >= len(datas):
            continue
        for t in isin_para_ticker(e["isin"], tickers):
            x = out.setdefault((datas[pos], t), {"tipo": [], "razao": 1.0, "cisoes": [],
                                                  "cis": False, "sem_fator": False})
            x["tipo"].append(e["tipo"])
            if e["tipo"] in RAZAO:
                x["razao"] *= e["razao"]
            elif "CIS" in e["tipo"]:
                x["cis"] = True
                novo = isin_para_ticker(e["ativo_emitido"], tickers)
                if e["ativo_emitido"] != e["isin"] and novo:
                    x["cisoes"].append((novo[0], e["fator"] / 100))
            else:
                x["sem_fator"] = True
    for x in out.values():
        if x["sem_fator"] or (x["cis"] and not x["cisoes"]):
            x["razao"] = np.nan
        x["tipo"] = "+".join(sorted(set(x["tipo"])))
    return out


def main():
    adj, cl = precos_yahoo(), close()
    b3 = fechamentos(adj.columns).reindex(adj.index)
    comuns = [t for t in adj.columns if t in b3.columns and b3[t].notna().any()]
    sem_b3 = sorted(set(adj.columns) - set(comuns))
    print(f"{len(comuns)} tickers com dados B3; sem B3: {sem_b3}")

    ev = eventos(comuns)
    evd = eventos_por_dia(ev, comuns, adj.index)
    print(f"{len(ev)} eventos B3 desde 2020")

    r_adj = adj.pct_change(fill_method=None)
    r_cl = cl[adj.columns].ffill().pct_change(fill_method=None)
    b3f = b3[comuns].ffill()
    r_b3 = b3f.pct_change(fill_method=None)

    linhas = []
    for t in comuns:
        diff = (r_cl[t] - r_b3[t]).abs()
        dias = set(diff.index[(diff > TOL) | (r_cl[t].abs() > SALTO)])
        dias |= {d for (d, tk) in evd if tk == t}
        for d in sorted(dias):
            ry, rb = r_cl.at[d, t], r_b3.at[d, t]
            if np.isnan(ry) or np.isnan(rb):
                continue
            e = evd.get((d, t))
            antes = b3f[t].shift().at[d]
            ret_cisao = None
            if e and e["cisoes"] and not np.isnan(e["razao"]):
                novos = [(tk, q) for tk, q in e["cisoes"] if not np.isnan(b3.at[d, tk])]
                if len(novos) == len(e["cisoes"]):
                    valor = b3.at[d, t] * e["razao"] + sum(q * b3.at[d, tk] for tk, q in novos)
                    ret_cisao = valor / antes - 1
            classe, corr, motivo = classificar(ry, rb, e, antes, ret_cisao)
            linhas.append({"ticker": t, "data": d.date(), "ret_yahoo": ry, "ret_b3_bruto": rb,
                           "evento_b3": e["tipo"] if e else "", "classe": classe,
                           "ret_corrigido": corr, "motivo": motivo,
                           "b3_preco_antes": antes, "b3_preco_dia": b3.at[d, t]})
    tab = pd.DataFrame(linhas)

    # aplica correções B e C mantendo o componente de proventos do Yahoo
    r_novo = r_adj.copy()
    for _, l in tab[tab["classe"].isin(["B", "C"])].iterrows():
        d = pd.Timestamp(l["data"])
        provento = (1 + r_adj.at[d, l["ticker"]]) / (1 + r_cl.at[d, l["ticker"]])
        r_novo.at[d, l["ticker"]] = (1 + l["ret_corrigido"]) * provento - 1
    novo = adj.bfill().iloc[0] * (1 + r_novo.fillna(0)).cumprod()
    novo = novo.where(adj.notna())
    novo.to_pickle(C.DATA_DIR / "adj_close_corrigido.pkl")

    contar = lambda m: tab[m].groupby("ticker").size()  # noqa: E731
    resumo = pd.DataFrame({
        "corr_retornos_yahoo_b3": {t: r_cl[t].corr(r_b3[t]) for t in comuns},
        "dias_sinalizados": contar(tab["classe"].notna()),
        "corrigidos": contar(tab["classe"].isin(["B", "C"])),
        "pendentes_manual": contar(tab["classe"] == "D"),
        "ret_total_yahoo": adj.ffill().iloc[-1] / adj.bfill().iloc[0] - 1,
        "ret_total_corrigido": novo.ffill().iloc[-1] / novo.bfill().iloc[0] - 1,
    }).fillna({"dias_sinalizados": 0, "corrigidos": 0, "pendentes_manual": 0})
    resumo = resumo.sort_values(["corrigidos", "pendentes_manual"], ascending=False)

    C.OUTPUT_DIR.mkdir(exist_ok=True)
    with pd.ExcelWriter(C.OUTPUT_DIR / "verificacao_b3.xlsx") as xw:
        resumo.to_excel(xw, sheet_name="Resumo_por_ticker")
        tab.to_excel(xw, sheet_name="Classificacao", index=False)
        tab[tab["classe"].isin(["B", "C"])].to_excel(xw, sheet_name="Correcoes_aplicadas", index=False)
        tab[tab["classe"] == "D"].to_excel(xw, sheet_name="Pendentes_manual", index=False)
        ev.to_excel(xw, sheet_name="Eventos_B3", index=False)
        pd.DataFrame({"ticker_sem_dados_B3": sem_b3}).to_excel(xw, sheet_name="Sem_B3", index=False)

    print(tab["classe"].value_counts().sort_index().to_string())
    print("Controle (correlação dos retornos Yahoo x B3):",
          {t: round(float(resumo.at[t, "corr_retornos_yahoo_b3"]), 4) for t in ["VALE3", "PETR4", "ITUB4"]})
    print("Resultados em output/verificacao_b3.xlsx; série corrigida em data/adj_close_corrigido.pkl")


if __name__ == "__main__":
    main()
