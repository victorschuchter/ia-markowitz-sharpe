"""Testes de robustez e validação fora da amostra (Etapa 3 do artigo).

Cada cenário roda o mesmo backtest de run.py com UM parâmetro trocado (com_config) e
compara as carteiras pelas mesmas métricas e pelo teste de Ledoit-Wolf (2008):
  Custos       0 / 0,3% / 0,5% / 1% sobre o valor negociado          (todas as carteiras)
  Janela       3 / 6 / 12 meses de estimação                          (Markowitz sem IA e 1/N;
               as respostas das IAs foram dadas para o universo da janela de 12 meses)
  PesoMax      5% / 10% / 20% por ação                                (Markowitz sem IA, 1/N e IA + Markowitz;
               a IA livre recebeu o teto de 10% no prompt)
  Covariancia  Ledoit-Wolf × amostral (a do pré-artigo)              (Markowitz sem IA e IA + Markowitz)
  SemRJ        sem as empresas em recuperação judicial                (Markowitz sem IA e 1/N)
Fora da amostra: o backtest inteiro já é walk-forward (decisão em t-1, execução em t). Além disso,
  Subperiodos  2021–2023 (desenvolvimento) × 2024–2026 (confirmação), mesmas curvas
  PosCorte     antes × depois da data de corte do conhecimento do modelo (config.IA_CORTE)
Os parâmetros principais (config.py) foram fixados antes dos resultados; aqui só se mede a sensibilidade.
Saídas: output/robustez.xlsx e output/figuras/*.png
"""
from contextlib import contextmanager

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import config as C  # noqa: E402
from engine import contexto, datas_rebalanceamento, simular  # noqa: E402
from load_data import cdi_diario, ibovespa, precos  # noqa: E402
from metrics import ledoit_wolf_teste, resumo  # noqa: E402
from strategies import ia  # noqa: E402
from strategies.markowitz_sem_ia import estrategia as markowitz_sem_ia  # noqa: E402
from strategies.pesos_iguais import estrategia as pesos_iguais  # noqa: E402

MK, UN, IB = "Markowitz sem IA", "1/N (pesos iguais)", "Ibovespa"
SUBPERIODOS = [("2021–2023", "2021-01-04", "2023-12-31"), ("2024–2026", "2024-01-01", "2099-12-31")]
FIG_DIR = C.OUTPUT_DIR / "figuras"


@contextmanager
def com_config(**kw):
    """Troca atributos de config só dentro do bloco e restaura depois (mesmo com erro)."""
    antes = {k: getattr(C, k) for k in kw}
    try:
        for k, v in kw.items():
            setattr(C, k, v)
        yield
    finally:
        for k, v in antes.items():
            setattr(C, k, v)


def memo(f):
    cache = {}

    def g(ctx):
        if ctx.data not in cache:
            cache[ctx.data] = f(ctx)
        return cache[ctx.data]
    return g


def ias(var="anon", modos=("livre", "markowitz")):
    return [d for d in ia.descobrir() if d["var"] == var and d["modo"] in modos]


def curvas_cenario(p, cdi, custo, carteiras: dict, reps: list[dict]) -> dict[str, pd.Series]:
    """carteiras: nome -> estratégia sem IA; reps: repetições de IA a simular."""
    out = {}
    for nome, f in carteiras.items():
        out[nome] = simular(memo(f), p, cdi, custo=custo)[0]
    for d in reps:
        f = ia.criar(d["modelo"], d["modo"], reveal=(d["var"] == "real"), subpasta=d["subpasta"])
        out[d["nome"]] = simular(f, p, cdi, custo=custo)[0]
    return out


def excesso(curva: pd.Series, cdi: pd.Series) -> pd.Series:
    r = curva.pct_change().dropna()
    return r - cdi.reindex(r.index)


def recorte(curva: pd.Series, ini, fim) -> pd.Series:
    """Trecho [ini, fim] da curva, começando no último valor antes de ini (o retorno do 1º dia conta)."""
    i = curva.index.searchsorted(pd.Timestamp(ini))
    return curva.iloc[max(i - 1, 0):curva.index.searchsorted(pd.Timestamp(fim), side="right")]


def metricas(curvas: dict, cdi: pd.Series, grupos: dict, capital=None) -> pd.DataFrame:
    """Uma linha por carteira (as repetições de IA viram faixa: mediana, pior, melhor).
    p-valores de Ledoit-Wolf da repetição mediana contra o Ibovespa e o Markowitz sem IA."""
    linhas = {n: resumo(c, cdi, capital) for n, c in curvas.items()}
    exc = {n: excesso(c, cdi) for n, c in curvas.items()}

    def p_contra(n, ref):
        if ref not in exc or n == ref:
            return np.nan
        a, b = exc[n].align(exc[ref], join="inner")
        return ledoit_wolf_teste(a.to_numpy(), b.to_numpy())[1]

    out = []
    for n in [n for n in curvas if n not in grupos]:
        out.append({"carteira": n, "n_reps": 1, **{k: linhas[n][k] for k in ("sharpe_anual", "retorno_anual_%",
                    "vol_anual_%", "max_drawdown_%", "patrimonio_final")},
                    "sharpe_min": np.nan, "sharpe_max": np.nan,
                    "p_vs_ibov": p_contra(n, IB), "p_vs_mk": p_contra(n, MK)})
    por_grupo = {}
    for n, g in grupos.items():
        if n in curvas:
            por_grupo.setdefault(g, []).append(n)
    for g, nomes in por_grupo.items():
        sh = pd.Series({n: linhas[n]["sharpe_anual"] for n in nomes}).sort_values()
        med = sh.index[(len(sh) - 1) // 2]
        out.append({"carteira": g, "n_reps": len(nomes), "sharpe_anual": sh.median(),
                    "retorno_anual_%": np.median([linhas[n]["retorno_anual_%"] for n in nomes]),
                    "vol_anual_%": np.median([linhas[n]["vol_anual_%"] for n in nomes]),
                    "max_drawdown_%": np.median([linhas[n]["max_drawdown_%"] for n in nomes]),
                    "patrimonio_final": np.median([linhas[n]["patrimonio_final"] for n in nomes]),
                    "sharpe_min": sh.min(), "sharpe_max": sh.max(),
                    "p_vs_ibov": p_contra(med, IB), "p_vs_mk": p_contra(med, MK)})
    return pd.DataFrame(out)


def rotulo(d):
    return f"{d['modelo'].capitalize()} – {ia.MODOS[d['modo']]}" + (" (nomes reais)" if d["var"] == "real" else "")


def descritivas(p, cdi, curvas, grupos) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """(carteiras: estatísticas dos retornos diários; ações: corte transversal; retornos por ano)."""
    medianas = {}
    for g in dict.fromkeys(grupos.values()):
        nomes = [n for n in grupos if grupos[n] == g]
        sh = pd.Series({n: resumo(curvas[n], cdi, C.CAPITAL_INICIAL)["sharpe_anual"] for n in nomes}).sort_values()
        medianas[g] = curvas[sh.index[(len(sh) - 1) // 2]]
    sel = {n: c for n, c in curvas.items() if n not in grupos} | medianas
    cart = []
    for n, c in sel.items():
        r = c.pct_change().dropna()
        cart.append({"carteira": n, "dias": len(r), "media_diaria_%": r.mean() * 100, "desvio_diario_%": r.std() * 100,
                     "assimetria": r.skew(), "curtose_excesso": r.kurt(), "min_%": r.min() * 100, "max_%": r.max() * 100,
                     "retorno_acumulado_%": (c.iloc[-1] / C.CAPITAL_INICIAL - 1) * 100})
    anos = {}
    for n, c in sel.items():
        anual = c.groupby(c.index.year).last()
        base = pd.concat([pd.Series([C.CAPITAL_INICIAL]), anual.iloc[:-1]]).to_numpy()
        anos[n] = (anual.to_numpy() / base - 1) * 100
    por_ano = pd.DataFrame(anos, index=sorted(next(iter(sel.values())).index.year.unique())).T

    datas = datas_rebalanceamento(p.index)
    tickers = sorted({t for d in datas for t in contexto(p, cdi, p.index.get_loc(d)).universo})
    r = p.loc[datas[0]:, tickers].pct_change(fill_method=None).iloc[1:]
    est = pd.DataFrame({"retorno_anual_%": r.mean() * 252 * 100, "vol_anual_%": r.std() * np.sqrt(252) * 100,
                        "assimetria": r.skew(), "curtose_excesso": r.kurt()})
    acoes = est.describe(percentiles=[0.05, 0.5, 0.95]).T[["count", "mean", "5%", "50%", "95%"]]
    acoes.columns = ["n_acoes", "media", "p5", "mediana", "p95"]
    return pd.DataFrame(cart), acoes, por_ano


# ---------- figuras ----------
CORES = {MK: "#2b2b2b", UN: "#8a8a8a", IB: "#b9b9b9"}
PALETA_IA = ["#d9622b", "#1b8a5a", "#6a5acd", "#c0392b", "#2c7fb8", "#b8860b"]


def _estilo(ax):
    ax.grid(color="#ecebe7", lw=0.6)
    for lado in ("top", "right"):
        ax.spines[lado].set_visible(False)
    ax.tick_params(colors="#52514e")


def figuras(curvas, grupos, sub, custos):
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
    gs = list(dict.fromkeys(grupos.values()))
    cor = {g: PALETA_IA[i % len(PALETA_IA)] for i, g in enumerate(gs)}
    estilos = {MK: "-", UN: "--", IB: ":"}

    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 8.2), sharex=True, gridspec_kw={"height_ratios": [3, 1.6]})
    for g in gs:
        cols = pd.DataFrame({n: curvas[n] for n in grupos if grupos[n] == g})
        a1.fill_between(cols.index, cols.min(axis=1) / 1e6, cols.max(axis=1) / 1e6, color=cor[g], alpha=0.18, lw=0)
        a1.plot(cols.index, cols.median(axis=1) / 1e6, color=cor[g], lw=1.8, label=f"{g} (mediana; faixa = repetições)")
        dd = cols.median(axis=1)
        a2.plot(dd.index, (dd / dd.cummax() - 1) * 100, color=cor[g], lw=1.2)
    for n in (MK, UN, IB):
        a1.plot(curvas[n].index, curvas[n] / 1e6, color=CORES[n], lw=1.6, ls=estilos[n], label=n)
        a2.plot(curvas[n].index, (curvas[n] / curvas[n].cummax() - 1) * 100, color=CORES[n], lw=1.1, ls=estilos[n])
    a1.set_ylabel("Patrimônio (R$ milhões)")
    a2.set_ylabel("Queda desde o pico (%)")
    a1.legend(frameon=False, fontsize=9, loc="upper left")
    for a in (a1, a2):
        _estilo(a)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "patrimonio_drawdown.png", dpi=200)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 4.6))
    ordem = [MK, UN, IB] + gs
    x = np.arange(len(ordem))
    for k, (nome_sp, _, _) in enumerate(SUBPERIODOS):
        t = sub[sub["subperiodo"] == nome_sp].set_index("carteira").reindex(ordem)
        ax.bar(x + (k - 0.5) * 0.38, t["sharpe_anual"], width=0.36, color=["#9fb7c9", "#3b6e8f"][k], label=nome_sp)
    ax.axhline(0, color="#52514e", lw=0.8)
    ax.set_xticks(x, [o.replace(" – ", "\n") for o in ordem], fontsize=8.5)
    ax.set_ylabel("Sharpe anualizado (com custos)")
    ax.legend(frameon=False)
    _estilo(ax)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "sharpe_subperiodos.png", dpi=200)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 4.4))
    for n in [MK, UN] + gs:
        t = custos[custos["carteira"] == n].sort_values("custo_%")
        ax.plot(t["custo_%"], t["sharpe_anual"], marker="o", lw=1.6, color=cor.get(n, CORES.get(n)),
                ls=estilos.get(n, "-"), label=n)
    ib = custos[custos["carteira"] == IB]["sharpe_anual"].iloc[0]
    ax.axhline(ib, color=CORES[IB], ls=":", lw=1.4, label=IB)
    ax.set_xlabel("Custo de transação (% do valor negociado)")
    ax.set_ylabel("Sharpe anualizado")
    ax.legend(frameon=False, fontsize=9)
    _estilo(ax)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "sharpe_custos.png", dpi=200)
    plt.close(fig)


def main():
    p = precos()
    cdi = cdi_diario(p.index)
    d0 = datas_rebalanceamento(p.index)[0]
    ibov = C.CAPITAL_INICIAL * ibovespa(p.index).loc[d0:] / ibovespa(p.index).loc[d0]
    sem_ia = {MK: markowitz_sem_ia, UN: pesos_iguais}
    anon, real = ias("anon"), ias("real")
    rot = {d["nome"]: rotulo(d) for d in anon + real}
    so_mk = [d for d in anon if d["modo"] == "markowitz"]
    abas = {}

    def tab(teste, variante, curvas, grupos_usados):
        t = metricas(curvas | {IB: ibov}, cdi, grupos_usados, C.CAPITAL_INICIAL)
        t.insert(0, "variante", variante)
        t.insert(0, "teste", teste)
        return t

    print("Custos...")
    base = None
    linhas = []
    for custo in (0.0, 0.003, 0.005, 0.01):
        cv = curvas_cenario(p, cdi, custo, sem_ia, anon)
        if custo == C.CUSTO_TRANSACAO:
            base = cv
        t = tab("Custos", f"{custo:.1%}".replace(".", ","), cv, {n: rot[n] for n in cv if n in rot})
        t.insert(2, "custo_%", custo * 100)
        linhas.append(t)
    abas["Custos"] = pd.concat(linhas, ignore_index=True)

    print("Janela...")
    linhas = []
    for m in (3, 6, 12):
        with com_config(JANELA_MESES=m):
            linhas.append(tab("Janela", f"{m} meses", curvas_cenario(p, cdi, C.CUSTO_TRANSACAO, sem_ia, []), {}))
    abas["Janela"] = pd.concat(linhas, ignore_index=True)

    print("Peso máximo...")
    linhas = []
    for w in (0.05, 0.10, 0.20):
        with com_config(PESO_MAX=w):
            cv = curvas_cenario(p, cdi, C.CUSTO_TRANSACAO, sem_ia, so_mk)
            linhas.append(tab("PesoMax", f"{w:.0%}", cv, {n: rot[n] for n in cv if n in rot}))
    abas["PesoMax"] = pd.concat(linhas, ignore_index=True)

    print("Covariância...")
    linhas = []
    for cov, nome in (("ledoit_wolf", "Ledoit-Wolf"), ("amostral", "Amostral")):
        with com_config(COVARIANCIA=cov):
            cv = curvas_cenario(p, cdi, C.CUSTO_TRANSACAO, {MK: markowitz_sem_ia}, so_mk)
            linhas.append(tab("Covariancia", nome, cv, {n: rot[n] for n in cv if n in rot}))
    abas["Covariancia"] = pd.concat(linhas, ignore_index=True)

    print("Sem recuperação judicial...")
    linhas = []
    for incl, nome in ((True, "Com RJ"), (False, "Sem RJ")):
        with com_config(INCLUIR_RECUPERACAO_JUDICIAL=incl):
            linhas.append(tab("SemRJ", nome, curvas_cenario(p, cdi, C.CUSTO_TRANSACAO, sem_ia, []), {}))
    abas["SemRJ"] = pd.concat(linhas, ignore_index=True)

    print("Subperíodos e pós-corte...")
    reais = curvas_cenario(p, cdi, C.CUSTO_TRANSACAO, {}, real)
    todas = base | reais | {IB: ibov}
    grupos = {n: rot[n] for n in todas if n in rot}
    linhas = []
    for nome_sp, ini, fim in SUBPERIODOS:
        cv = {n: recorte(c, ini, fim) for n, c in todas.items()}
        t = metricas(cv, cdi, grupos)
        t.insert(0, "subperiodo", nome_sp)
        t.insert(1, "inicio", cv[MK].index[1])
        t.insert(2, "fim", cv[MK].index[-1])
        linhas.append(t)
    abas["Subperiodos"] = sub = pd.concat(linhas, ignore_index=True)

    linhas = []
    for modelo, corte in C.IA_CORTE.items():
        corte = pd.Timestamp(corte)
        for trecho, ini, fim in (("antes do corte", d0, corte), ("depois do corte", corte + pd.Timedelta(days=1), p.index[-1])):
            cv = {n: recorte(c, ini, fim) for n, c in todas.items() if n not in grupos or grupos[n].lower().startswith(modelo)}
            if len(cv[MK]) < 3:
                continue
            t = metricas(cv, cdi, {n: g for n, g in grupos.items() if n in cv})
            r = {n: (c.iloc[-1] / c.iloc[0] - 1) * 100 for n, c in cv.items()}
            t["retorno_no_trecho_%"] = [np.median([r[n] for n in cv if grupos.get(n) == c]) if c not in cv else r[c]
                                        for c in t["carteira"]]
            t.insert(0, "trecho", trecho)
            t.insert(0, "modelo", modelo)
            t.insert(2, "inicio", cv[MK].index[1])
            t.insert(3, "fim", cv[MK].index[-1])
            t.insert(4, "dias", len(cv[MK]) - 1)
            linhas.append(t)
    abas["PosCorte"] = pd.concat(linhas, ignore_index=True) if linhas else pd.DataFrame()

    print("Estatísticas descritivas...")
    d_cart, d_acoes, d_anos = descritivas(p, cdi, base | {IB: ibov}, {n: rot[n] for n in base if n in rot})
    abas["Descritivas"] = d_cart
    abas["Descritivas_acoes"] = d_acoes.reset_index(names="estatistica")
    abas["Retorno_por_ano"] = d_anos.reset_index(names="carteira")

    with pd.ExcelWriter(C.OUTPUT_DIR / "robustez.xlsx") as xw:
        for nome, df in abas.items():
            df.to_excel(xw, sheet_name=nome, index=False)
    custos = abas["Custos"]
    figuras(base | {IB: ibov}, {n: rot[n] for n in base if n in rot}, sub, custos)

    pd.set_option("display.width", 220, "display.max_columns", 20)
    for nome in ("Custos", "Janela", "PesoMax", "Covariancia", "SemRJ", "Subperiodos", "PosCorte"):
        df = abas[nome]
        cols = [c for c in df.columns if c in ("teste", "variante", "subperiodo", "trecho", "carteira", "sharpe_anual",
                                               "sharpe_min", "sharpe_max", "retorno_anual_%", "p_vs_ibov", "p_vs_mk",
                                               "retorno_no_trecho_%")]
        print(f"\n== {nome} ==\n", df[cols].round(3).to_string(index=False))
    print(f"\nGravado em {C.OUTPUT_DIR / 'robustez.xlsx'} e {FIG_DIR}")


if __name__ == "__main__":
    main()
