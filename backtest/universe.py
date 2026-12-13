"""Universo investível numa data, usando SÓ o histórico já conhecido (sem viés de sobrevivência)."""
import pandas as pd

import config as C

_nivel = None


def _niveis() -> pd.DataFrame:
    global _nivel
    if _nivel is None:
        from load_data import nivel_precos
        _nivel = nivel_precos()
    return _nivel


def universo(hist: pd.DataFrame) -> list[str]:
    """hist = preços até a véspera da decisão (janela). Retorna tickers líquidos.

    Liquidez: fração de pregões da janela com preço novo (no xlsx, dia sem negócio
    repete o último preço, então retorno exatamente zero indica falta de negócio).
    Preço mínimo: fechamento nominal da véspera >= PRECO_MIN (exclui penny stocks).
    """
    if len(hist) < 2:
        return []
    com_preco = hist.notna().all()           # precisa ter preço na janela inteira
    ret = hist.pct_change(fill_method=None).iloc[1:]
    negociou = (ret.fillna(0) != 0).mean()
    nivel = _niveis().loc[:hist.index[-1]].iloc[-1].reindex(hist.columns)
    ok = com_preco & (negociou >= C.LIQUIDEZ_MIN) & (nivel >= C.PRECO_MIN)
    tickers = [t for t in hist.columns[ok]]
    if not C.INCLUIR_RECUPERACAO_JUDICIAL:
        tickers = [t for t in tickers if t not in C.RECUPERACAO_JUDICIAL]
    return sorted(tickers)
