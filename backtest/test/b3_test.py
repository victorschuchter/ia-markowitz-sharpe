import numpy as np
import pandas as pd

import universe
from b3_cotahist import ler_linha
from eventos_b3 import isin_para_ticker
from verificar_b3 import classificar


def linha_cotahist(ticker="DASA3", data="20210407", preult=7199, fatcot=1, codbdi="02", tpmerc="010"):
    s = [" "] * 245
    def put(i, txt):
        s[i:i + len(txt)] = txt
    put(0, "01"); put(2, data); put(10, codbdi); put(12, ticker.ljust(12)); put(24, tpmerc)
    put(108, f"{preult:013d}"); put(152, f"{1000:018d}"); put(210, f"{fatcot:07d}")
    return "".join(s)


def test_parser_cotahist():
    r = ler_linha(linha_cotahist())
    assert r == {"data": pd.Timestamp("2021-04-07"), "ticker": "DASA3", "preult": 71.99,
                 "quatot": 1000, "fatcot": 1}
    assert ler_linha(linha_cotahist(tpmerc="070")) is None      # opções ficam de fora
    assert ler_linha(linha_cotahist(codbdi="96")) is None       # fracionário fica de fora


def test_isin_ignora_recibos_e_direitos():
    tickers = ["AMER3", "PCAR3", "SANB11", "SANB3", "SANB4"]
    assert isin_para_ticker("BRAMERACNOR6", tickers) == ["AMER3"]
    assert isin_para_ticker("BRAMERN01OR0", tickers) == []
    assert isin_para_ticker("BRSANBCDAM13", tickers) == ["SANB11"]
    assert isin_para_ticker("BRSANBACNPR1", tickers) == ["SANB4"]


def ev(tipo, razao, cisoes=()):
    return {"tipo": tipo, "razao": razao, "cisoes": list(cisoes)}


def test_classes():
    # A: Yahoo bate com a B3
    assert classificar(-0.43, -0.43, None, 5.5)[0] == "A"
    # B: salto só no Yahoo (UGPA3 28/06/2021)
    assert classificar(1.193, 0.011, None, 18.99)[:2] == ("B", 0.011)
    # C: grupamento 5:1 não ajustado (B3 +240% bruto -> -32% econômico)
    c, r, _ = classificar(2.404, 2.404, ev("GRUPAMENTO", 0.2), 0.47)
    assert c == "C" and np.isclose(r, 3.404 * 0.2 - 1)
    # A: desdobramento 1:2 que o Yahoo ajustou certo (BBAS3)
    assert classificar(-0.011, -0.506, ev("DESDOBRAMENTO", 2.0), 56.5)[0] == "A"
    # C: cisão com ativo cotado (PCAR3 -> ASAI3)
    assert classificar(1.123, -0.719, ev("CIS RED CAP", 1.0), 83.0, ret_cisao=0.141)[:2] == ("C", 0.141)
    # D: evento sem fator, salto só na B3 e razão exata sem evento
    assert classificar(-0.18, -0.18, ev("CIS RED CAP", np.nan), 29.67)[0] == "D"
    assert classificar(0.005, -0.086, None, 35.34)[0] == "D"
    assert classificar(-0.5, -0.5, None, 144.01)[0] == "D"
    # penny stock: 1 centavo = -50% é tick, não split
    assert classificar(-0.5, -0.5, None, 0.02)[0] == "A"


def test_filtro_preco_minimo_usa_so_a_vespera(monkeypatch):
    datas = pd.bdate_range("2021-01-04", periods=70)
    rng = np.random.default_rng(0)
    hist = pd.DataFrame(10 * np.cumprod(1 + rng.normal(0, 0.02, (70, 3)), axis=0),
                        index=datas, columns=["CARA3", "BARA3", "MEIO3"])
    nivel = pd.DataFrame({"CARA3": 10.0, "BARA3": 0.5, "MEIO3": 0.9}, index=datas)
    nivel.loc[datas[-1]:, "MEIO3"] = 5.0     # sobe só no dia da decisão: não pode contar
    monkeypatch.setattr(universe, "_nivel", nivel)
    assert universe.universo(hist.iloc[:-1]) == ["CARA3"]
