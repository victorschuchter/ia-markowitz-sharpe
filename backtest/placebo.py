"""Placebo de seleção aleatória (identificação de H2): a escolha de ações da IA é melhor que o acaso?

Em cada data de rebalanceamento, sorteia do universo o MESMO número de ações que a IA + Markowitz
(repetição mediana, prompts anônimos) escolheu naquela data e calcula os pesos com o mesmo otimizador
(pesos_markowitz), o mesmo teto e o mesmo custo. Repete N_SORTEIOS vezes com semente fixa.
p-valor empírico = fração de sorteios com Sharpe >= o da carteira (com custos).
Saídas: output/placebo.xlsx e output/figuras/placebo.png. Rodar depois de run.py.
"""
import json
import os
from concurrent.futures import ProcessPoolExecutor

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import config as C  # noqa: E402
from engine import simular  # noqa: E402
from metrics import resumo  # noqa: E402
from strategies.markowitz_sem_ia import pesos_markowitz  # noqa: E402

N_SORTEIOS = 1000
GRUPO = "claude | IA + Markowitz | anon"
_P = _CDI = None


def tamanhos_ia(grupo: str = GRUPO, raiz=None) -> tuple[str, dict]:
    """(repetição mediana pelo Sharpe com custos, {data: nº de ações escolhidas})."""
    raiz = raiz or C.AI_DECISIONS_DIR
    rep = pd.read_excel(C.OUTPUT_DIR / "resultados.xlsx", sheet_name="Variacao_IA_por_rep")
    rep = rep[rep["grupo"] == grupo].sort_values("sharpe_com")
    mediana = rep.iloc[(len(rep) - 1) // 2]
    modelo, modo, var = [s.strip() for s in grupo.split("|")]
    pasta = raiz / modelo / f"{'markowitz' if 'Markowitz' in modo else 'livre'}_{var}" / mediana["rep"]
    n = {pd.Timestamp(a.stem): len(json.loads(a.read_text(encoding="utf-8"))["selecao"]) for a in pasta.glob("*.json")}
    return mediana["estrategia"], n


def estrategia_sorteio(tamanhos: dict, semente: int):
    rng = np.random.default_rng(semente)

    def f(ctx):
        n = min(tamanhos.get(ctx.data, 0), len(ctx.universo))
        escolha = sorted(rng.choice(ctx.universo, size=n, replace=False)) if n else []
        return pesos_markowitz(ctx, list(escolha))
    return f


def _iniciar():
    global _P, _CDI
    from load_data import cdi_diario, precos
    _P = precos()
    _CDI = cdi_diario(_P.index)


def _um(args):
    k, tamanhos = args
    curva = simular(estrategia_sorteio(tamanhos, C.SEED + k), _P, _CDI, custo=C.CUSTO_TRANSACAO)[0]
    r = resumo(curva, _CDI, C.CAPITAL_INICIAL)
    return {"sorteio": k, "sharpe_anual": r["sharpe_anual"], "retorno_anual_%": r["retorno_anual_%"],
            "vol_anual_%": r["vol_anual_%"], "patrimonio_final": r["patrimonio_final"]}


def main():
    nome_med, tamanhos = tamanhos_ia()
    print(f"Tamanhos da seleção: repetição mediana {nome_med}; {min(tamanhos.values())} a "
          f"{max(tamanhos.values())} ações por data. {N_SORTEIOS} sorteios...")
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) - 1), initializer=_iniciar) as ex:
        sorteios = pd.DataFrame(list(ex.map(_um, [(k, tamanhos) for k in range(N_SORTEIOS)], chunksize=10)))

    res = pd.read_excel(C.OUTPUT_DIR / "resultados.xlsx", sheet_name="Resumo", index_col=0)
    alvo = {c[:-len(" (com custos)")]: res.at[c, "sharpe_anual"] for c in res.index
            if c.endswith("(com custos)") and ("IA + Markowitz" in c or c.startswith("Markowitz sem IA"))}
    s = sorteios["sharpe_anual"]
    linhas = [{"carteira": n, "sharpe_anual": v, "percentil_%": (s < v).mean() * 100, "p_empirico": (s >= v).mean()}
              for n, v in alvo.items()]
    vp = pd.read_excel(C.OUTPUT_DIR / "resultados.xlsx", sheet_name="Variacao_IA").set_index("grupo")
    for g in vp.index:
        if "IA + Markowitz" in g:
            v = vp.at[g, "sharpe_com_mediana"]
            linhas.append({"carteira": f"{g} (mediana)", "sharpe_anual": v, "percentil_%": (s < v).mean() * 100,
                           "p_empirico": (s >= v).mean()})
    resumo_df = pd.DataFrame(linhas)
    dist = pd.DataFrame([{"n_sorteios": len(s), "media": s.mean(), "desvio": s.std(), "p5": s.quantile(0.05),
                          "mediana": s.median(), "p95": s.quantile(0.95), "repeticao_base": nome_med}])
    with pd.ExcelWriter(C.OUTPUT_DIR / "placebo.xlsx") as xw:
        resumo_df.to_excel(xw, sheet_name="Placebo_resumo", index=False)
        dist.to_excel(xw, sheet_name="Distribuicao", index=False)
        sorteios.to_excel(xw, sheet_name="Placebo", index=False)
        pd.Series(tamanhos, name="n_acoes").rename_axis("data").reset_index().to_excel(xw, sheet_name="Tamanhos", index=False)

    d = C.OUTPUT_DIR / "figuras"
    d.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
    fig, ax = plt.subplots(figsize=(10, 4.6))
    ax.hist(s, bins=40, color="#c9cfd6", edgecolor="white")
    marcas = [("Markowitz sem IA", "#2b2b2b", "-"),
              (f"{GRUPO} (mediana)", "#1b8a5a", "-"),
              (f"{GRUPO.replace('anon', 'real')} (mediana)", "#d9622b", "--")]
    for nome, cor, ls in marcas:
        lin = resumo_df[resumo_df["carteira"] == nome]
        if len(lin):
            v = lin["sharpe_anual"].iloc[0]
            rot = nome.replace("claude | IA + Markowitz | anon (mediana)", "Claude IA + Markowitz (anônimo)") \
                      .replace("claude | IA + Markowitz | real (mediana)", "Claude IA + Markowitz (nomes reais)")
            ax.axvline(v, color=cor, ls=ls, lw=2, label=f"{rot}: {v:.2f}".replace(".", ","))
    ax.set_xlabel("Sharpe anual com custos (seleção aleatória + Markowitz)")
    ax.set_ylabel("Número de sorteios")
    ax.legend(frameon=False, fontsize=9)
    ax.grid(color="#ecebe7", lw=0.6)
    for lado in ("top", "right"):
        ax.spines[lado].set_visible(False)
    fig.tight_layout()
    fig.savefig(d / "placebo.png", dpi=200)
    plt.close(fig)

    print(dist.round(3).to_string(index=False))
    print(resumo_df.round(3).to_string(index=False))
    print(f"Gravado em {C.OUTPUT_DIR / 'placebo.xlsx'}")


if __name__ == "__main__":
    main()
