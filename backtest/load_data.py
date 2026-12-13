"""Carrega preços do xlsx, Ibovespa (^BVSP) e CDI diário, com cache em backtest/data/."""
import json
import time
import urllib.request
import warnings

import pandas as pd

import config as C

SEM_DADOS = {"NEOE3", "ODPV3", "NGRD3", "SHOW3", "EMAE4", "PTNT4"}


def _cache(name):
    C.DATA_DIR.mkdir(exist_ok=True)
    return C.DATA_DIR / f"{name}.pkl"


def precos() -> pd.DataFrame:
    """Preços ajustados usados no backtest: série corrigida pela B3 (verificar_b3.py) se
    existir e config.USAR_DADOS_CORRIGIDOS, senão a série original do Yahoo."""
    corrigido = _cache("adj_close_corrigido")
    if C.USAR_DADOS_CORRIGIDOS:
        if corrigido.exists():
            return pd.read_pickle(corrigido)
        warnings.warn("Série corrigida não encontrada (rode verificar_b3.py); usando Yahoo original.")
    return precos_yahoo()


def precos_yahoo() -> pd.DataFrame:
    """Adj Close (com proventos) do Yahoo, índice = datas, colunas = tickers."""
    return _aba("Adj_close_total", "adj_close")


def close() -> pd.DataFrame:
    """Close sem proventos (só desdobramentos), para medir o nível de preço (filtro de R$ 1)."""
    return _aba("Close", "close")


def nivel_precos() -> pd.DataFrame:
    """Preço nominal da época (para o filtro de R$ 1): fechamento bruto da B3; onde faltar,
    Close do Yahoo. O Close do Yahoo sozinho não serve, porque é refeito a cada grupamento futuro."""
    cl = close()
    path = C.DATA_DIR / "b3_close.pkl"
    if not path.exists():
        warnings.warn("COTAHIST não encontrado (rode b3_cotahist.py); filtro de preço usa o Yahoo.")
        return cl
    return pd.read_pickle(path).reindex(cl.index).ffill().combine_first(cl)


def _aba(aba: str, nome: str) -> pd.DataFrame:
    """Aba do xlsx (2021–2026) com 2020 do yfinance emendado antes."""
    path = _cache(nome)
    if path.exists():
        return pd.read_pickle(path)
    df = pd.read_excel(C.XLSX, sheet_name=aba, index_col=0)
    df.index = pd.to_datetime(df.index)
    df.index.name = "Data"
    df = df.drop(columns=[c for c in df.columns if c in SEM_DADOS])
    df = df.apply(pd.to_numeric, errors="coerce").dropna(axis=1, how="all").sort_index()
    campo = "Adj Close" if aba == "Adj_close_total" else "Close"
    df = _emendar_2020(df, yahoo_2020(df.columns)[campo], nome)
    df.to_pickle(path)
    return df


def yahoo_2020(tickers) -> pd.DataFrame:
    """Adj Close e Close de 2020 (+ 1ª semana de 2021 para a emenda) pelo yfinance."""
    path = _cache("yahoo_2020")
    if path.exists():
        return pd.read_pickle(path)
    import yfinance as yf
    raw = yf.download([f"{t}.SA" for t in tickers], start=C.INICIO_DADOS, end="2021-01-09",
                      auto_adjust=False, progress=False, threads=True)
    raw = raw[["Adj Close", "Close"]]
    raw.columns = pd.MultiIndex.from_tuples([(c, t.removesuffix(".SA")) for c, t in raw.columns])
    raw.index = pd.to_datetime(raw.index).tz_localize(None)
    raw.to_pickle(path)
    return raw


def _emendar_2020(xlsx: pd.DataFrame, yf: pd.DataFrame, nome: str) -> pd.DataFrame:
    """Coloca 2020 antes do xlsx: retornos do yfinance, nível encaixado no 1º pregão do xlsx."""
    d0 = xlsx.index[0]
    semana = xlsx.index[:5]
    yf = yf.reindex(columns=xlsx.columns)
    ok = yf.loc[d0].notna() & xlsx.loc[d0].notna()
    # confere se as duas fontes concordam na 1ª semana de 2021
    dif = (yf.reindex(semana).pct_change(fill_method=None)
           - xlsx.loc[semana].pct_change(fill_method=None)).abs().max()
    ruins = sorted(dif[ok & (dif > 0.01)].index)
    if ruins:
        warnings.warn(f"{nome}: yfinance e xlsx diferem > 1 p.p. na 1ª semana de 2021: {ruins}")
    antes = yf.loc[yf.index < d0, ok[ok].index] * (xlsx.loc[d0] / yf.loc[d0])[ok]
    # como no xlsx, dia sem negócio repete o último preço (não preenche antes do 1º preço)
    antes = antes.dropna(how="all").ffill()
    out = pd.concat([antes.reindex(columns=xlsx.columns), xlsx])
    out.index.name = "Data"
    return out


def ibovespa(datas: pd.DatetimeIndex) -> pd.Series:
    """Fechamento do ^BVSP alinhado às datas do backtest."""
    path = _cache("ibov")
    if path.exists():
        s = pd.read_pickle(path)
    else:
        import yfinance as yf
        raw = yf.download("^BVSP", start=str(datas[0].date()),
                          end=str((datas[-1] + pd.Timedelta(days=1)).date()),
                          auto_adjust=False, progress=False)
        if raw.empty:
            raise RuntimeError("Não foi possível baixar ^BVSP do Yahoo.")
        s = raw["Close"].squeeze()
        s.index = pd.to_datetime(s.index).tz_localize(None)
        s.name = "IBOV"
        s.to_pickle(path)
    return s.reindex(datas).ffill()


def cdi_diario(datas: pd.DatetimeIndex) -> pd.Series:
    """Taxa CDI diária (fração) por pregão. Fonte: BCB/SGS série 12 (sem valores de reserva)."""
    path = _cache("cdi")
    if path.exists():
        s = pd.read_pickle(path)
    else:
        url = ("https://api.bcb.gov.br/dados/serie/bcdata.sgs.12/dados?formato=json"
               f"&dataInicial={datas[0]:%d/%m/%Y}&dataFinal={datas[-1]:%d/%m/%Y}")
        for tentativa in range(5):
            try:
                with urllib.request.urlopen(url, timeout=60) as r:
                    rows = json.load(r)
                break
            except Exception as e:
                erro = e
                time.sleep(5 * (tentativa + 1))
        else:
            raise RuntimeError(f"CDI do BCB indisponível ({erro}). Tente de novo mais tarde.")
        s = pd.Series({pd.to_datetime(x["data"], dayfirst=True): float(x["valor"]) / 100
                       for x in rows}, name="CDI")
        s.to_pickle(path)
    if s.index[0] > datas[0] + pd.Timedelta(days=7):
        raise RuntimeError("Cache de CDI não cobre o início dos dados; apague data/cdi.pkl.")
    return s.reindex(datas).ffill()


if __name__ == "__main__":
    p = precos()
    print(f"{len(p)} pregões de {p.index[0].date()} a {p.index[-1].date()}, {p.shape[1]} tickers")
    ib = ibovespa(p.index)
    print(f"Ibovespa: {ib.first_valid_index().date()} → {ib.iloc[-1]:.0f} pts, {ib.isna().sum()} faltantes")
    cdi = cdi_diario(p.index)
    print(f"CDI acumulado no período: {(1 + cdi).prod() - 1:.1%}")
