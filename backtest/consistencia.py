"""Variação entre repetições da mesma IA (hipótese H4 do pré-artigo).

Para cada grupo (modelo × modo × anon/real), compara as repetições:
  - desempenho: Sharpe, retorno ao ano e patrimônio final de cada repetição;
  - concordância das escolhas em cada data, média entre todos os pares de repetições:
      Jaccard = ações em comum / ações escolhidas por pelo menos uma
      sobreposição de pesos = 1 - ½ Σ|wᵢ - wⱼ|  (1 = carteiras idênticas)
Com poucas repetições a comparação é descritiva; não há teste formal.
"""
import json
from itertools import combinations

import numpy as np
import pandas as pd

import config as C


def jaccard(a, b) -> float:
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a | b else 1.0


def sobreposicao(wa: dict, wb: dict) -> float:
    chaves = set(wa) | set(wb)
    return 1 - 0.5 * sum(abs(wa.get(k, 0.0) - wb.get(k, 0.0)) for k in chaves)


def concordancia(pesos_por_rep: dict[str, dict]) -> pd.DataFrame:
    """pesos_por_rep: rep -> {data -> {ticker: peso}}. Uma linha por data."""
    reps = sorted(pesos_por_rep)
    datas = sorted({d for r in reps for d in pesos_por_rep[r]})
    linhas = []
    for d in datas:
        cart = [pesos_por_rep[r].get(d, {}) for r in reps]
        pares = list(combinations(cart, 2))
        linhas.append({
            "data": d, "n_reps": len(cart),
            "jaccard_medio": np.mean([jaccard(a, b) for a, b in pares]) if pares else np.nan,
            "sobreposicao_media": np.mean([sobreposicao(a, b) for a, b in pares]) if pares else np.nan,
        })
    return pd.DataFrame(linhas)


def _faixa(s: pd.Series, prefixo: str) -> dict:
    return {f"{prefixo}_mediana": s.median(), f"{prefixo}_min": s.min(), f"{prefixo}_max": s.max(),
            f"{prefixo}_desvio": s.std(ddof=1) if len(s) > 1 else np.nan}


def analisar(grupos: dict, tabela: pd.DataFrame, testes: pd.DataFrame, pesos: dict, rejeicoes: list):
    """grupos: nome da estratégia -> metadados (grupo, modelo, modo, var, rep).
    Retorna (por_repeticao, por_grupo, concordancia_por_data, h4)."""
    if not grupos:
        vazio = pd.DataFrame()
        return vazio, vazio, vazio, vazio
    n_rej = pd.Series([r["carteira"] for r in rejeicoes], dtype=object).value_counts()

    por_rep = []
    for nome, g in grupos.items():
        linha = {"grupo": g["grupo"], "modelo": g["modelo"], "modo": g["modo"], "var": g["var"],
                 "rep": g["rep"], "estrategia": nome, "rejeicoes": int(n_rej.get(nome, 0))}
        for custo in ("sem", "com"):
            col = f"{nome} ({custo} custos)"
            linha[f"sharpe_{custo}"] = tabela.at[col, "sharpe_anual"]
            linha[f"ret_anual_{custo}"] = tabela.at[col, "retorno_anual_%"]
            linha[f"final_{custo}"] = tabela.at[col, "patrimonio_final"]
        for ref, chave in (("Ibovespa", "ibov"), ("Markowitz sem IA (com custos)", "mk")):
            t = testes[(testes["carteira"] == f"{nome} (com custos)") & (testes["contra"] == ref)]
            linha[f"dif_sharpe_vs_{chave}"] = t["dif_sharpe_anual"].iloc[0] if len(t) else np.nan
            linha[f"p_vs_{chave}"] = t["p_valor"].iloc[0] if len(t) else np.nan
        por_rep.append(linha)
    por_rep = pd.DataFrame(por_rep)

    conc, por_grupo = [], []
    for grupo, df in por_rep.groupby("grupo", sort=False):
        c = concordancia({r: pesos[n] for r, n in zip(df["rep"], df["estrategia"])})
        c.insert(0, "grupo", grupo)
        conc.append(c)
        linha = {"grupo": grupo, "modelo": df["modelo"].iloc[0], "modo": df["modo"].iloc[0],
                 "var": df["var"].iloc[0], "n_reps": len(df)}
        for custo in ("sem", "com"):
            linha |= _faixa(df[f"sharpe_{custo}"], f"sharpe_{custo}")
            linha |= _faixa(df[f"final_{custo}"], f"final_{custo}")
            linha[f"ret_anual_{custo}_mediana"] = df[f"ret_anual_{custo}"].median()
        for chave in ("ibov", "mk"):
            linha[f"dif_sharpe_vs_{chave}_mediana"] = df[f"dif_sharpe_vs_{chave}"].median()
            linha[f"reps_significativas_vs_{chave}"] = int((df[f"p_vs_{chave}"] < 0.05).sum())
        linha["jaccard_medio"] = c["jaccard_medio"].mean()
        linha["sobreposicao_media"] = c["sobreposicao_media"].mean()
        linha["rejeicoes_total"] = int(df["rejeicoes"].sum())
        linha["rejeicoes_por_rep"] = df["rejeicoes"].mean()
        por_grupo.append(linha)
    por_grupo = pd.DataFrame(por_grupo)
    conc = pd.concat(conc, ignore_index=True) if conc else pd.DataFrame()

    # H4: para o mesmo modelo e variante, IA livre varia mais que IA + Markowitz?
    h4 = []
    for (modelo, var), df in por_grupo.groupby(["modelo", "var"]):
        lv, mk = df[df["modo"] == "livre"], df[df["modo"] == "markowitz"]
        if len(lv) and len(mk):
            lv, mk = lv.iloc[0], mk.iloc[0]
            h4.append({"modelo": modelo, "var": var,
                       "desvio_sharpe_livre": lv["sharpe_com_desvio"], "desvio_sharpe_ia_markowitz": mk["sharpe_com_desvio"],
                       "jaccard_livre": lv["jaccard_medio"], "jaccard_ia_markowitz": mk["jaccard_medio"],
                       "livre_varia_mais": bool(lv["sharpe_com_desvio"] > mk["sharpe_com_desvio"]
                                                and lv["jaccard_medio"] < mk["jaccard_medio"])})
    return por_rep, por_grupo, conc, pd.DataFrame(h4)


def h5(por_grupo: pd.DataFrame) -> pd.DataFrame:
    """H5: com os tickers reais a IA se sai melhor que com os anonimizados (sinal de memória do período)?
    Compara as medianas das repetições de cada (modelo, modo) com custos."""
    out = []
    if por_grupo.empty:
        return pd.DataFrame(out)
    for (modelo, modo), df in por_grupo.groupby(["modelo", "modo"], sort=False):
        an, re = df[df["var"] == "anon"], df[df["var"] == "real"]
        if not (len(an) and len(re)):
            continue
        an, re = an.iloc[0], re.iloc[0]
        out.append({"modelo": modelo, "modo": modo,
                    "sharpe_anon_mediana": an["sharpe_com_mediana"], "sharpe_anon_min": an["sharpe_com_min"],
                    "sharpe_anon_max": an["sharpe_com_max"],
                    "sharpe_real_mediana": re["sharpe_com_mediana"], "sharpe_real_min": re["sharpe_com_min"],
                    "sharpe_real_max": re["sharpe_com_max"],
                    "dif_sharpe_real_menos_anon": re["sharpe_com_mediana"] - an["sharpe_com_mediana"],
                    "final_anon_mediana": an["final_com_mediana"], "final_real_mediana": re["final_com_mediana"],
                    "real_melhor_fora_da_faixa": bool(re["sharpe_com_mediana"] > an["sharpe_com_max"])})
    return pd.DataFrame(out)


def info_modelos() -> dict:
    """Conteúdo de ai_decisions/<modelo>/info.json (versão, temperatura, datas da coleta), se houver."""
    out = {}
    if C.AI_DECISIONS_DIR.exists():
        for arq in sorted(C.AI_DECISIONS_DIR.glob("*/info.json")):
            try:
                out[arq.parent.name] = json.loads(arq.read_text(encoding="utf-8"))
            except json.JSONDecodeError as e:
                out[arq.parent.name] = {"erro": f"info.json inválido: {e}"}
    return out
