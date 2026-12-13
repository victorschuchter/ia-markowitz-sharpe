"""Monta e executa notebook/analise_resultados.ipynb (resultados do backtest lidos dos arquivos de saída).

Uso (de dentro de Ias/): python notebook/criar_notebook.py
"""
from pathlib import Path

import nbformat as nbf
from nbclient import NotebookClient

AQUI = Path(__file__).resolve().parent
md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell

celulas = [
    md("""# IA × Markowitz × Ibovespa: análise dos resultados (B3, 2021–2026)

Este notebook reúne os resultados do backtest descrito no artigo (README do repositório). Ele **não refaz** a coleta
das IAs nem o backtest: lê os arquivos que `backtest/run.py`, `backtest/robustez.py` e `backtest/placebo.py` gravam
em `backtest/output/`, para que qualquer pessoa confira os números sem chamar nenhuma API.

**Desenho:** R$ 1 milhão aplicado em 04/01/2021, rebalanceamento trimestral, janela de 12 meses, peso máximo de 10%,
custo de 0,3%. Carteiras: IA livre (a IA escolhe ações e pesos), IA + Markowitz (a IA escolhe as ações, o código
calcula os pesos de Sharpe máximo), Markowitz sem IA e Ibovespa. Cada pedido à IA foi repetido 5 vezes, com códigos
anônimos (A001…) e, como controle do viés de antecipação, com os nomes reais."""),
    code("""from pathlib import Path
import json
import pandas as pd
from IPython.display import Image, display

RAIZ = Path.cwd().parent if Path.cwd().name == "notebook" else Path.cwd()
OUT = RAIZ / "backtest" / "output"
pd.set_option("display.max_columns", 30, "display.width", 200, "display.float_format", "{:,.3f}".format)
R = pd.read_excel(OUT / "resultados.xlsx", sheet_name=None)
B = pd.read_excel(OUT / "robustez.xlsx", sheet_name=None)
P = pd.read_excel(OUT / "placebo.xlsx", sheet_name=None)
V = pd.read_excel(OUT / "verificacao_b3.xlsx", sheet_name=None)
print("abas de resultados.xlsx:", [k for k in R if not k.startswith(("Operacoes_", "Pesos_"))])"""),
    md("## 1. Dados: verificação do Yahoo Finance com a B3\nRetornos diários do Yahoo comparados com o COTAHIST oficial. "
       "Classes: A = confere; B = erro só no Yahoo (usa B3); C = evento da B3 não ajustado (usa B3 ajustado); D = ambíguo (não corrigido)."),
    code("""print(V["Classificacao"]["classe"].value_counts().sort_index())
print("correlação mediana Yahoo × B3:", round(V["Resumo_por_ticker"]["corr_retornos_yahoo_b3"].median(), 4))"""),
    md("## 2. Desempenho das carteiras (com e sem custos)"),
    code("""res = R["Resumo"].set_index(R["Resumo"].columns[0])
principais = [c for c in res.index if " | rep" not in c]
res.loc[principais, ["patrimonio_final", "retorno_anual_%", "vol_anual_%", "sharpe_anual", "max_drawdown_%"]]"""),
    md("Para as IAs, cada repetição é uma carteira. Abaixo, a mediana e a faixa (pior–melhor) das 5 repetições, com custos:"),
    code("""R["Variacao_IA"][["grupo", "n_reps", "final_com_mediana", "sharpe_com_mediana", "sharpe_com_min", "sharpe_com_max",
                   "jaccard_medio", "sobreposicao_media", "rejeicoes_total"]]"""),
    code("display(Image(filename=str(OUT / 'figuras' / 'patrimonio_drawdown.png'), width=900))"),
    md("## 3. Testes de Ledoit e Wolf (2008): os Sharpes são diferentes? (H1–H3)\nH0: Sharpe iguais. Erro-padrão HAC (Newey-West)."),
    code("""t = R["Testes_Sharpe"].copy()
t["significativa_5%"] = t["p_valor"] < 0.05
t[~t["carteira"].str.contains(r"\\| rep0[1-5]", regex=True) | t["carteira"].str.contains("rep03")]"""),
    md("## 4. Placebo: a escolha de ações da IA é melhor que o acaso?\n1.000 seleções aleatórias do mesmo tamanho da escolha da IA, com os mesmos pesos de Markowitz e o mesmo custo."),
    code("""display(P["Distribuicao"])
P["Placebo_resumo"]"""),
    code("display(Image(filename=str(OUT / 'figuras' / 'placebo.png'), width=800))"),
    md("## 5. Variação entre repetições (H4) e viés de antecipação (H5)"),
    code("""display(R["H4"])
R["H5"]"""),
    md("## 6. Robustez e validação fora da amostra"),
    code("""rob = pd.concat([B[a] for a in ("Custos", "Janela", "PesoMax", "Covariancia", "SemRJ")], ignore_index=True)
rob.pivot_table(index=["teste", "variante"], columns="carteira", values="sharpe_anual", sort=False)"""),
    code("""B["Subperiodos"][["subperiodo", "carteira", "sharpe_anual", "retorno_anual_%", "p_vs_ibov", "p_vs_mk"]]"""),
    code("""B["PosCorte"][["trecho", "carteira", "dias", "retorno_no_trecho_%", "sharpe_anual"]]"""),
    code("display(Image(filename=str(OUT / 'figuras' / 'sharpe_custos.png'), width=800))"),
    md("## 7. Uma resposta da IA, como veio\nPrompt anônimo e resposta do Claude (IA + Markowitz, 04/01/2021, repetição 1). "
       "O mapa código → ticker de cada data está em `backtest/ai/mapas_anonimos.json`."),
    code("""resp = json.loads((RAIZ / "backtest/ai_decisions/claude/markowitz_anon/rep01/2021-01-04.json").read_text(encoding="utf-8"))
mapa = {c: t for t, c in json.loads((RAIZ / "backtest/ai/mapas_anonimos.json").read_text(encoding="utf-8"))["2021-01-04"].items()}
print(resp["justificativa"])
print("ações escolhidas:", ", ".join(f"{c}={mapa[c]}" for c in resp["selecao"]))"""),
    md("## 8. Como reproduzir tudo\nDentro de `backtest/`: `python run.py`, `python robustez.py`, `python placebo.py`; o artigo e o README saem de "
       "`python ../artigo/gerar_artigo.py`. Depois rode `python notebook/criar_notebook.py` (de dentro de `Ias/`) para atualizar este notebook."),
]

nb = nbf.v4.new_notebook(cells=celulas, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"},
                                                  "language_info": {"name": "python"}})
NotebookClient(nb, timeout=300, kernel_name="python3", resources={"metadata": {"path": str(AQUI)}}).execute()
nbf.write(nb, AQUI / "analise_resultados.ipynb")
print("Notebook executado e gravado em", AQUI / "analise_resultados.ipynb")
