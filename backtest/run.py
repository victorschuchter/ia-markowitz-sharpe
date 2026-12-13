"""Roda o backtest de todas as carteiras e grava os resultados em backtest/output/.

Carteiras: Markowitz sem IA, Ibovespa e, para cada modelo com respostas em
ai_decisions/<modelo>/<modo>_<anon|real>/repNN/, uma carteira por repetição da IA.
"""
import pandas as pd

import config as C
import consistencia
import fronteira
import site_html as site
from engine import datas_rebalanceamento, simular
from load_data import cdi_diario, ibovespa, precos
from metrics import ledoit_wolf_teste, resumo
from strategies import ia
from strategies.markowitz_sem_ia import estrategia as markowitz_sem_ia


def memo(f):
    cache = {}

    def g(ctx):
        if ctx.data not in cache:
            cache[ctx.data] = f(ctx)
        return cache[ctx.data]
    return g


def estrategias():
    """(estratégias nome -> função, metadados das repetições de IA nome -> grupo/modelo/modo/rep)."""
    est, grupos = {"Markowitz sem IA": memo(markowitz_sem_ia)}, {}
    for d in ia.descobrir():
        est[d["nome"]] = ia.criar(d["modelo"], d["modo"], reveal=(d["var"] == "real"), subpasta=d["subpasta"])
        grupos[d["nome"]] = d
    n = pd.Series([g["grupo"] for g in grupos.values()], dtype=object).value_counts()
    for grupo, k in n.items():
        if k < C.IA_REPETICOES:
            print(f"Aviso: {grupo} tem {k} de {C.IA_REPETICOES} repetições.")
    return est, grupos


def main():
    p = precos()
    cdi = cdi_diario(p.index)
    ibov = ibovespa(p.index)
    d0 = datas_rebalanceamento(p.index)[0]        # 1ª compra = INICIO_BACKTEST
    print(f"Capital R$ {C.CAPITAL_INICIAL:,.0f}; 1ª compra em {d0.date()}; rebalanceamento "
          f"trimestral; janela de {C.JANELA_MESES} meses (histórico desde {p.index[0].date()})\n")

    curvas, logs, pesos, rejeicoes = {}, {}, {}, []
    est, grupos = estrategias()
    for nome, f in est.items():
        for custo, sufixo in [(0.0, "sem custos"), (C.CUSTO_TRANSACAO, "com custos")]:
            pat, log, w = simular(f, p, cdi, custo=custo)
            curvas[f"{nome} ({sufixo})"] = pat
            if custo:
                logs[nome], pesos[nome] = log, w
        vistas = {(r["data"], r["motivo"]) for r in getattr(f, "rejeicoes", [])}   # 2 simulações, mesmas respostas
        rejeicoes += [{"carteira": nome, "data": d, "motivo": m} for d, m in sorted(vistas)]

    curvas["Ibovespa"] = C.CAPITAL_INICIAL * ibov.loc[d0:] / ibov.loc[d0]
    curvas = pd.DataFrame(curvas)

    # Métricas a partir da 1ª compra, igual para todas
    aval = curvas.loc[d0:]
    tabela = pd.DataFrame({c: resumo(aval[c], cdi, C.CAPITAL_INICIAL) for c in aval}).T
    exc = aval.pct_change().dropna().sub(cdi.loc[aval.index[1:]], axis=0)
    testes = []
    for c in aval.columns:
        for ref in ["Ibovespa", "Markowitz sem IA (com custos)"]:
            if c != ref and ("com custos" in c or c == "Ibovespa"):
                d, pv = ledoit_wolf_teste(exc[c], exc[ref])
                testes.append({"carteira": c, "contra": ref, "dif_sharpe_anual": d * 252**0.5, "p_valor": pv})
    testes = pd.DataFrame(testes)

    pd.set_option("display.width", 200, "display.max_columns", 20)
    print(tabela.round(2).to_string(), "\n")
    print("Teste de Ledoit-Wolf (H0: Sharpe iguais)\n", testes.round(3).to_string(index=False))
    if rejeicoes:
        print(f"\n{len(rejeicoes)} respostas de IA rejeitadas (ver output/resultados.xlsx)")
    por_rep, por_grupo, conc, h4 = consistencia.analisar(grupos, tabela, testes, pesos, rejeicoes)
    info = consistencia.info_modelos()
    if len(por_grupo):
        print("\nVariação entre repetições (com custos):")
        print(por_grupo[["grupo", "n_reps", "sharpe_com_mediana", "sharpe_com_min", "sharpe_com_max",
                         "sharpe_com_desvio", "jaccard_medio", "sobreposicao_media", "rejeicoes_total"]]
              .round(3).to_string(index=False))
    if len(h4):
        print("\nH4 (IA livre varia mais que IA + Markowitz?):\n", h4.round(3).to_string(index=False))
    h5 = consistencia.h5(por_grupo)
    if len(h5):
        print("\nH5 (nomes reais × anonimizados, Sharpe com custos):\n", h5.round(3).to_string(index=False))

    C.OUTPUT_DIR.mkdir(exist_ok=True)
    curvas.to_csv(C.OUTPUT_DIR / "equity_curves.csv")
    tabela.to_csv(C.OUTPUT_DIR / "resumo.csv")
    with pd.ExcelWriter(C.OUTPUT_DIR / "resultados.xlsx") as xw:
        tabela.to_excel(xw, sheet_name="Resumo")
        testes.to_excel(xw, sheet_name="Testes_Sharpe", index=False)
        curvas.to_excel(xw, sheet_name="Patrimonio")
        for k, (nome, log) in enumerate(logs.items()):
            log.to_excel(xw, sheet_name=f"Operacoes_{k}", index=False)
            pd.DataFrame(pesos[nome]).T.fillna(0).to_excel(xw, sheet_name=f"Pesos_{k}")
        pd.DataFrame({"aba": [f"Operacoes_{k} / Pesos_{k}" for k in range(len(logs))],
                      "carteira": list(logs)}).to_excel(xw, sheet_name="Indice_abas", index=False)
        pd.DataFrame(rejeicoes or [{"carteira": "-", "data": "-", "motivo": "nenhuma"}]) \
            .to_excel(xw, sheet_name="Rejeicoes_IA", index=False)
        if len(por_grupo):
            por_grupo.to_excel(xw, sheet_name="Variacao_IA", index=False)
            por_rep.to_excel(xw, sheet_name="Variacao_IA_por_rep", index=False)
            conc.to_excel(xw, sheet_name="Concordancia_IA", index=False)
            if len(h4):
                h4.to_excel(xw, sheet_name="H4", index=False)
            if len(h5):
                h5.to_excel(xw, sheet_name="H5", index=False)
        if info:
            pd.DataFrame(info).T.to_excel(xw, sheet_name="Info_modelos")
    print(f"\nResultados gravados em {C.OUTPUT_DIR}")
    f = fronteira.main()
    site.gerar(curvas, tabela, testes, logs, pesos, rejeicoes, p, datas_rebalanceamento(p.index), f,
               grupos=grupos, por_grupo=por_grupo, conc=conc, h4=h4, h5=h5, info=info)


if __name__ == "__main__":
    main()
