"""Gera o site (um único HTML com os dados embutidos) a partir dos resultados do run.py.

Saídas em output/site/:
  index.html     página completa, abre com duplo clique
  artifact.html  mesmo conteúdo sem <html>/<head>, para publicar como página do claude.ai
"""
import json
import math
from datetime import datetime

import numpy as np
import pandas as pd

import config as C

TEMPLATE = C.ROOT / "site_template.html"
SITE_DIR = C.OUTPUT_DIR / "site"
CAMPOS = {"patrimonio_final": "final", "retorno_total_%": "ret_total", "retorno_anual_%": "ret_anual",
          "vol_anual_%": "vol", "sharpe_anual": "sharpe", "max_drawdown_%": "max_dd"}


def _limpo(x):
    """Converte para tipos JSON (NaN -> null, numpy -> python, datas -> texto)."""
    if isinstance(x, dict):
        return {str(k): _limpo(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_limpo(v) for v in x]
    if isinstance(x, (pd.Timestamp, datetime)):
        return f"{x:%Y-%m-%d}"
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return None if math.isnan(x) else round(float(x), 6)
    return x


def _trimestre(d: pd.Timestamp) -> str:
    return f"{(d.month - 1) // 3 + 1}T{d:%y}"


def _carteiras(nome, pesos, log, px, datas_rebal, fim):
    """Uma entrada por rebalanceamento: pesos alvo e retorno/contribuição até o próximo."""
    out = []
    linhas_log = {pd.Timestamp(r["data"]): r for r in log.to_dict("records")} if len(log) else {}
    for k, d in enumerate(datas_rebal):
        prox = datas_rebal[k + 1] if k + 1 < len(datas_rebal) else fim
        alvo = pesos.get(d, {})
        itens = []
        for t, w in sorted(alvo.items(), key=lambda x: -x[1]):
            r = px.at[prox, t] / px.at[d, t] - 1
            itens.append({"t": t, "w": w, "ret": r, "contrib": w * r})
        info = linhas_log.get(d, {})
        out.append({"data": d, "ate": prox, "n": len(itens), "giro": info.get("giro"),
                    "custos": info.get("custos"), "patrimonio": info.get("patrimonio"),
                    "itens": itens})
    return out


def _tabela_prompt(arq) -> tuple[list[str], list[list]]:
    """Colunas e linhas do CSV embutido no prompt (exatamente o que a IA recebeu)."""
    linhas = arq.read_text(encoding="utf-8").splitlines()
    i = next(k for k, l in enumerate(linhas) if l.startswith("ativo,"))
    cols = linhas[i].split(",")
    rows = []
    for l in linhas[i + 1:]:
        if not l.strip():
            break
        c = l.split(",")
        rows.append([c[0]] + [float(x) for x in c[1:]])
    return cols, rows


def _jogo(precos, ibov, datas_rebal, fim):
    """Dados do jogo "Você × IA": tabela anônima de cada rodada, preços do trimestre seguinte
    (relativos ao dia da compra) por código, Ibovespa e as justificativas das IAs."""
    from ai.anonimizar import MAPAS
    pasta = C.ROOT / "ai" / "prompts" / "livre_anon"
    if not pasta.exists() or not MAPAS.exists():
        return None
    mapas = json.loads(MAPAS.read_text(encoding="utf-8"))
    px = precos.ffill()
    rodadas = []
    for k, d in enumerate(datas_rebal):
        arq = next(pasta.glob(f"*_{d:%Y-%m-%d}.txt"), None)
        if arq is None or f"{d:%Y-%m-%d}" not in mapas:
            continue
        cod2t = {c: t for t, c in mapas[f"{d:%Y-%m-%d}"].items()}
        cols, rows = _tabela_prompt(arq)
        prox = datas_rebal[k + 1] if k + 1 < len(datas_rebal) else fim
        trecho = px.loc[d:prox, [cod2t[r[0]] for r in rows]]
        rel = (trecho / trecho.iloc[0]).round(4)
        ib = ibov.loc[d:prox]
        rodadas.append({"data": d, "ate": prox, "colunas": cols, "linhas": rows, "dias": list(trecho.index),
                        "mapa": {r[0]: cod2t[r[0]] for r in rows},
                        "p": [rel[c].tolist() for c in rel.columns],
                        "ibov": (ib / ib.iloc[0]).round(4).tolist()})
    just = {}
    for arq in C.AI_DECISIONS_DIR.glob("*/*_anon/rep*/*.json"):
        try:
            txt = json.loads(arq.read_text(encoding="utf-8")).get("justificativa", "")
        except (json.JSONDecodeError, AttributeError):
            continue
        modelo, modo = arq.parts[-4], arq.parts[-3].rsplit("_", 1)[0]
        just.setdefault(modelo, {}).setdefault(modo, {}).setdefault(arq.stem, {})[arq.parts[-2]] = txt
    return {"rodadas": rodadas, "justificativas": just, "custo": C.CUSTO_TRANSACAO,
            "regras": {"min": C.IA_MIN_ACOES, "max": C.IA_MAX_ACOES, "peso_max": C.PESO_MAX, "tol": C.IA_TOL_SOMA}}


def _b3():
    arq = C.OUTPUT_DIR / "verificacao_b3.xlsx"
    if not arq.exists():
        return None
    tab = pd.read_excel(arq, sheet_name="Classificacao")
    pend = tab[tab["classe"] == "D"]
    relevantes = pend[(pend["ret_yahoo"].abs() > 0.15) & (pend["b3_preco_antes"] >= 1)]
    return {
        "classes": tab["classe"].value_counts().to_dict(),
        "pendentes_total": len(pend),
        "relevantes": relevantes[["ticker", "data", "ret_yahoo", "ret_b3_bruto", "evento_b3", "motivo"]]
        .fillna("").to_dict("records"),
    }


def gerar(curvas, tabela, testes, logs, pesos, rejeicoes, precos, datas_rebal, fronteira=None,
          grupos=None, por_grupo=None, conc=None, h4=None, h5=None, info=None):
    px = precos.ffill()
    fim = curvas.index[-1]
    dd = curvas / curvas.cummax() - 1
    marcos = list(datas_rebal) + [fim]

    def serie(col):
        return {"curva": curvas[col].round(0).tolist(), "dd": (dd[col] * 100).round(2).tolist(),
                "resumo": {v: tabela.at[col, k] for k, v in CAMPOS.items()},
                "trimestres": [(curvas.at[b, col] / curvas.at[a, col] - 1) * 100
                               for a, b in zip(marcos[:-1], marcos[1:])]}

    grupos = grupos or {}
    estrategias, slot = [], 0
    for nome in [n for n in logs if n not in grupos]:
        estrategias.append({
            "id": f"e{len(estrategias)}", "nome": nome, "tipo": "markowitz", "slot": slot,
            "sem": serie(f"{nome} (sem custos)"), "com": serie(f"{nome} (com custos)"),
            "carteiras": _carteiras(nome, pesos[nome], logs[nome], px, datas_rebal, fim),
        })
        slot += 1

    # IAs: um grupo (modelo × modo × anon/real) vira uma estratégia; a curva mostrada é a
    # da repetição mediana pelo Sharpe, com a faixa entre a menor e a maior repetição.
    por_nome_grupo = {}
    for nome, g in grupos.items():
        por_nome_grupo.setdefault(g["grupo"], []).append(nome)
    for grupo, nomes in por_nome_grupo.items():
        nomes = sorted(nomes, key=lambda n: grupos[n]["rep"])
        e = {"id": f"e{len(estrategias)}", "nome": grupo, "tipo": "ia", "slot": slot, "n_reps": len(nomes),
             "reps": {grupos[n]["rep"]: _carteiras(n, pesos[n], logs[n], px, datas_rebal, fim) for n in nomes}}
        for custo in ("sem", "com"):
            cols = [f"{n} ({custo} custos)" for n in nomes]
            ordem = sorted(cols, key=lambda c: tabela.at[c, "sharpe_anual"])
            mediana = ordem[(len(ordem) - 1) // 2]
            s = serie(mediana)
            s["rep_mediana"] = grupos[nomes[cols.index(mediana)]]["rep"]
            s["banda"] = {"min": curvas[cols].min(axis=1).round(0).tolist(),
                          "max": curvas[cols].max(axis=1).round(0).tolist()}
            s["faixa"] = {"final_min": tabela.loc[cols, "patrimonio_final"].min(),
                          "final_max": tabela.loc[cols, "patrimonio_final"].max(),
                          "sharpe_min": tabela.loc[cols, "sharpe_anual"].min(),
                          "sharpe_max": tabela.loc[cols, "sharpe_anual"].max()}
            e[custo] = s
        e["rep_mediana"] = e["com"]["rep_mediana"]
        e["carteiras"] = e["reps"][e["rep_mediana"]]
        estrategias.append(e)
        slot += 1
    ib = serie("Ibovespa")
    estrategias.append({"id": "ibov", "nome": "Ibovespa", "tipo": "ibov", "slot": None,
                        "sem": ib, "com": ib, "carteiras": []})
    reps_cols = {f"{n} (com custos)" for n in grupos}
    testes = testes[~testes["carteira"].isin(reps_cols)]
    registros = lambda df: df.to_dict("records") if df is not None and len(df) else []  # noqa: E731

    dados = {
        "meta": {"capital": C.CAPITAL_INICIAL, "inicio": curvas.index[0], "fim": fim,
                 "janela_meses": C.JANELA_MESES, "peso_max": C.PESO_MAX, "custo": C.CUSTO_TRANSACAO,
                 "preco_min": C.PRECO_MIN, "liquidez_min": C.LIQUIDEZ_MIN,
                 "gerado_em": datetime.now()},
        "datas": list(curvas.index),
        "trimestres": [_trimestre(d) for d in datas_rebal],
        "estrategias": estrategias,
        "testes": testes.to_dict("records"),
        "fronteira": fronteira,
        "b3": _b3(),
        "rejeicoes": rejeicoes,
        "variacao": registros(por_grupo),
        "concordancia": registros(conc),
        "h4": registros(h4),
        "h5": registros(h5),
        "info_modelos": info or {},
        "repeticoes_esperadas": C.IA_REPETICOES,
        "jogo": _jogo(precos, curvas["Ibovespa"], list(datas_rebal), fim),
    }
    js = json.dumps(_limpo(dados), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    pagina = TEMPLATE.read_text(encoding="utf-8").replace("/*__DADOS__*/null", js)

    SITE_DIR.mkdir(parents=True, exist_ok=True)
    (SITE_DIR / "artifact.html").write_text(pagina, encoding="utf-8")
    completa = ('<!doctype html>\n<html lang="pt-BR">\n<head>\n<meta charset="utf-8">\n'
                '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
                f"</head>\n<body>\n{pagina}\n</body>\n</html>\n")
    (SITE_DIR / "index.html").write_text(completa, encoding="utf-8")
    kb = (SITE_DIR / "index.html").stat().st_size / 1024
    print(f"Site gerado em {SITE_DIR / 'index.html'} ({kb:,.0f} KB)")
