"""Gráfico da fronteira eficiente da 1ª carteira, com as mesmas estimativas do backtest.

Pontos: ações do universo; curva: fronteira long-only com teto de 10% (mesmas
restrições do otimizador); laranja: carteira de máximo Sharpe (a comprada) e a
linha que sai da taxa livre de risco com inclinação = Sharpe.
Saída: output/fronteira_<data>.png
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from scipy.optimize import minimize  # noqa: E402

import config as C  # noqa: E402
from engine import contexto, datas_rebalanceamento  # noqa: E402
from load_data import cdi_diario, precos  # noqa: E402
from markowitz import ledoit_wolf, max_sharpe  # noqa: E402

SUPERFICIE, TINTA, TINTA_2 = "#fcfcfb", "#0b0b0b", "#52514e"
VERDE, LARANJA, CINZA = "#1baf7a", "#eb6834", "#a8a7a2"


def min_var(cov, w_max, alvo=None, mu=None):
    n = len(cov)
    cons = [{"type": "eq", "fun": lambda w: w.sum() - 1}]
    if alvo is not None:
        cons.append({"type": "eq", "fun": lambda w: w @ mu - alvo})
    res = minimize(lambda w: w @ cov @ w, np.full(n, 1 / n), jac=lambda w: 2 * cov @ w,
                   method="SLSQP", bounds=[(0, w_max)] * n, constraints=cons,
                   options={"maxiter": 500, "ftol": 1e-14})
    return res.x


def calcular(i_rebal: int = 0) -> dict:
    """Números da fronteira (risco e retorno anuais em %) com as estimativas do backtest."""
    p = precos()
    cdi = cdi_diario(p.index)
    d = datas_rebalanceamento(p.index)[i_rebal]
    ctx = contexto(p, cdi, p.index.get_loc(d))
    ret = ctx.hist.pct_change(fill_method=None).iloc[1:].fillna(0).to_numpy()
    mu, cov, rf = ret.mean(0), ledoit_wolf(ret), ctx.rf_diario
    anual = lambda m, v: (float(np.sqrt(v * 252) * 100), float(m * 252 * 100))  # noqa: E731

    w_mv = min_var(cov, C.PESO_MAX)
    w_ms = max_sharpe(mu, cov, rf=rf, w_max=C.PESO_MAX, seed=C.SEED)
    mu_max = np.sort(mu)[-int(1 / C.PESO_MAX):].mean()           # maior retorno viável com o teto
    alvos_sup = np.linspace(w_mv @ mu, mu_max * 0.999, 40)
    alvos_inf = np.linspace(w_mv @ mu - 0.4 * (w_mv @ mu - mu.min()), w_mv @ mu, 10)
    sup = [anual(a, w @ cov @ w) for a in alvos_sup for w in [min_var(cov, C.PESO_MAX, a, mu)]]
    inf = [anual(a, w @ cov @ w) for a in alvos_inf for w in [min_var(cov, C.PESO_MAX, a, mu)]]
    vol_ac = np.sqrt(np.diag(cov) * 252) * 100
    x_ms, y_ms = anual(w_ms @ mu, w_ms @ cov @ w_ms)
    rf_a = float(rf * 252 * 100)
    return {
        "data": d, "ini": ctx.hist.index[0], "fim": ctx.hist.index[-1], "n_ret": len(ret),
        "acoes": [{"ticker": t, "risco": float(v), "retorno": float(m * 252 * 100), "peso": float(w)}
                  for t, v, m, w in zip(ctx.universo, vol_ac, mu, w_ms)],
        "superior": sup, "inferior": inf,
        "min_var": anual(w_mv @ mu, w_mv @ cov @ w_mv), "max_sharpe": (x_ms, y_ms),
        "rf": rf_a, "sharpe": (y_ms - rf_a) / x_ms,
    }


def main(i_rebal: int = 0):
    f = calcular(i_rebal)
    d = f["data"]
    sup, inf = f["superior"], f["inferior"]
    acoes = ([a["risco"] for a in f["acoes"]], [a["retorno"] for a in f["acoes"]])
    x_mv, y_mv = f["min_var"]
    x_ms, y_ms = f["max_sharpe"]
    rf_a, sharpe = f["rf"], f["sharpe"]
    mu = acoes[0]

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
    fig, ax = plt.subplots(figsize=(10, 6.2), facecolor=SUPERFICIE)
    ax.set_facecolor(SUPERFICIE)
    ax.scatter(*acoes, s=18, color=CINZA, edgecolor=SUPERFICIE, linewidth=0.6, zorder=2)
    ax.plot(*zip(*inf), color=TINTA_2, lw=1.2, ls=(0, (3, 3)), zorder=3)
    ax.plot(*zip(*sup), color=VERDE, lw=2.2, zorder=4)
    x_fim = max(sup[-1][0], x_ms) * 1.15
    ax.plot([0, x_fim], [rf_a, rf_a + sharpe * x_fim], color=LARANJA, lw=2, zorder=3)
    ax.scatter([0], [rf_a], s=70, color=LARANJA, edgecolor=SUPERFICIE, linewidth=2, zorder=5, clip_on=False)
    ax.scatter([x_mv], [y_mv], s=70, color=VERDE, edgecolor=SUPERFICIE, linewidth=2, zorder=5)
    ax.scatter([x_ms], [y_ms], s=110, color=LARANJA, edgecolor=SUPERFICIE, linewidth=2, zorder=6)

    br = lambda x, casas: f"{x:.{casas}f}".replace(".", ",")  # noqa: E731  (decimal com vírgula)
    caixa = dict(boxstyle="round,pad=0.25", fc=SUPERFICIE, ec="none", alpha=0.9)
    rot = dict(color=TINTA, fontsize=10, zorder=7, bbox=caixa)
    linha = dict(arrowstyle="-", color=TINTA_2, lw=0.8)
    ax.annotate(f"Máximo Sharpe (carteira comprada)\nretorno {br(y_ms, 0)}% · risco {br(x_ms, 0)}% · "
                f"Sharpe {br(sharpe, 2)}", (x_ms, y_ms), xytext=(22, -40), textcoords="offset points",
                arrowprops=linha, **rot)
    ax.annotate(f"Mínima variância\nretorno {br(y_mv, 0)}% · risco {br(x_mv, 0)}%", (x_mv, y_mv),
                xytext=(16, 8), textcoords="offset points", va="bottom", **rot)
    ax.annotate(f"Taxa livre de risco\n(CDI {br(rf_a, 1)}% a.a.)", (0, rf_a), xytext=(10, -70),
                textcoords="offset points", va="top", arrowprops=linha, **rot)
    xs, ys = sup[-1]
    ax.annotate("Fronteira eficiente", (xs, ys), xytext=(6, 0), textcoords="offset points",
                va="center", **rot)
    ax.annotate(f"Inclinação = Sharpe ({br(sharpe, 2)})", (x_fim, rf_a + sharpe * x_fim), xytext=(-4, 6),
                textcoords="offset points", ha="right", **rot)
    k = int(np.argmax(acoes[0]))
    ax.annotate(f"Ações individuais ({len(mu)})", (acoes[0][k], acoes[1][k]), xytext=(-6, 10),
                textcoords="offset points", ha="right", color=TINTA_2, fontsize=10)

    ax.set_xlabel("Risco (volatilidade anual, %)", color=TINTA_2)
    ax.set_ylabel("Retorno esperado (média anual, %)", color=TINTA_2)
    ax.set_xlim(left=0)
    ax.axhline(0, color="#d6d5d0", lw=0.8, zorder=1)
    ax.grid(color="#ecebe7", lw=0.6)
    for lado in ("top", "right"):
        ax.spines[lado].set_visible(False)
    for lado in ("left", "bottom"):
        ax.spines[lado].set_color("#c9c8c2")
    ax.tick_params(colors=TINTA_2)
    ini, fim = f["ini"], f["fim"]
    ax.set_title(f"Fronteira eficiente na 1ª carteira ({d:%d/%m/%Y})", loc="left", color=TINTA,
                 fontsize=13, pad=26)
    ax.text(0, 1.02, f"Estimada com {f['n_ret']} retornos diários de {ini:%d/%m/%Y} a {fim:%d/%m/%Y}; "
            f"covariância Ledoit-Wolf; sem venda a descoberto; peso máximo {C.PESO_MAX:.0%} por ação.",
            transform=ax.transAxes, color=TINTA_2, fontsize=9)
    fig.tight_layout()
    C.OUTPUT_DIR.mkdir(exist_ok=True)
    out = C.OUTPUT_DIR / f"fronteira_{d:%Y-%m-%d}.png"
    fig.savefig(out, dpi=160, facecolor=SUPERFICIE)
    print(f"Gráfico salvo em {out}")
    return f


if __name__ == "__main__":
    main()
