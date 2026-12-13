"""Gera o prompt de cada data de rebalanceamento, só com informação até a véspera.

Anonimizado (padrão): tickers viram códigos A001..., sem datas de calendário, sem
nomes, setores, notícias, níveis de preço ou taxa de juros, para a IA não poder
reconhecer empresa nem época e "lembrar" do futuro. --reveal usa tickers reais
(para medir o viés de antecipação, H5).

Uso:  python ai/make_prompt.py --modo livre|markowitz [--reveal]
Saída: ai/prompts/<modo>_<anon|real>/<NN>_<AAAA-MM-DD>.txt
Respostas da IA vão em: ai_decisions/<modelo>/<modo>_<anon|real>/<AAAA-MM-DD>.json
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402
from ai.anonimizar import mapa_da_data  # noqa: E402
from engine import contexto, datas_rebalanceamento  # noqa: E402
from load_data import cdi_diario, precos  # noqa: E402

INSTRUCOES = {
    "livre": (
        "Monte uma carteira escolhendo as ações E os pesos.\n"
        f"Regras: entre {C.IA_MIN_ACOES} e {C.IA_MAX_ACOES} ações, só códigos da tabela, "
        f"peso entre 0 e {C.PESO_MAX:.2f} por ação, soma dos pesos = 1, sem venda a descoberto.\n"
        'Responda SOMENTE com JSON: {"pesos": [{"ativo": "A001", "peso": 0.10}, ...], "justificativa": "<até 3 frases>"}'
    ),
    "markowitz": (
        "Escolha APENAS as ações; os pesos serão calculados depois por otimização de Markowitz "
        "(máximo índice de Sharpe, teto de 10% por ação).\n"
        f"Regras: entre {C.IA_MIN_ACOES} e {C.IA_MAX_ACOES} ações, só códigos da tabela.\n"
        'Responda SOMENTE com JSON: {"selecao": ["A001", ...], "justificativa": "<até 3 frases>"}'
    ),
}


def estatisticas(ctx) -> pd.DataFrame:
    """Estatísticas por ação calculadas só com a janela da decisão."""
    r = ctx.hist.pct_change(fill_method=None).iloc[1:].fillna(0)
    mercado = r.mean(axis=1)
    acum = (1 + r).cumprod()
    est = pd.DataFrame({
        "ret_anual_%": r.mean() * 252 * 100,
        "vol_anual_%": r.std() * np.sqrt(252) * 100,
        "sharpe": (r.mean() - ctx.rf_diario) / r.std() * np.sqrt(252),
        "max_drawdown_%": (acum / acum.cummax() - 1).min() * 100,
        "ret_ult_20d_%": ((1 + r.iloc[-20:]).prod() - 1) * 100,
        "ret_ult_60d_%": ((1 + r.iloc[-60:]).prod() - 1) * 100,
        "beta_mercado": r.apply(lambda x: np.cov(x, mercado)[0, 1] / mercado.var()),
    })
    return est.round(2)


def montar(ctx, modo: str, reveal: bool, rodada: int) -> str:
    est = estatisticas(ctx)
    if not reveal:
        m = mapa_da_data(ctx.data, ctx.hist.columns)
        est.index = [m[t] for t in est.index]
    est = est.sort_index()
    est.index.name = "ativo"
    return (
        "Você é um gestor de carteiras de ações. Use APENAS os dados abaixo; não use "
        "conhecimento externo sobre empresas, notícias ou preços.\n"
        f"Rodada {rodada}. Hoje é o dia D. Estatísticas dos retornos diários ajustados "
        f"dos últimos {len(ctx.hist) - 1} pregões (D-{len(ctx.hist) - 1} a D-1). "
        "'mercado' = média igual-ponderada das ações da tabela. Sharpe anualizado já "
        "descontada a taxa livre de risco.\n\n"
        f"{est.to_csv(lineterminator=chr(10))}\n{INSTRUCOES[modo]}\n"
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modo", choices=["livre", "markowitz"], required=True)
    ap.add_argument("--reveal", action="store_true")
    a = ap.parse_args()
    p = precos()
    cdi = cdi_diario(p.index)
    pasta = C.ROOT / "ai" / "prompts" / f"{a.modo}_{'real' if a.reveal else 'anon'}"
    pasta.mkdir(parents=True, exist_ok=True)
    for k, d in enumerate(datas_rebalanceamento(p.index), 1):
        ctx = contexto(p, cdi, p.index.get_loc(d))
        (pasta / f"{k:02d}_{d:%Y-%m-%d}.txt").write_text(
            montar(ctx, a.modo, a.reveal, k), encoding="utf-8")
    print(f"{k} prompts em {pasta}")


if __name__ == "__main__":
    main()
