"""Baixa e lê o COTAHIST (séries históricas oficiais da B3) de 2020 a 2026.

Layout de largura fixa (registro tipo 01), posições 0-indexadas:
  DATA [2:10]  CODBDI [10:12]  CODNEG [12:24]  TPMERC [24:27]
  PREULT [108:121] (2 casas decimais)  QUATOT [152:170]  FATCOT [210:217]
Preço bruto, sem ajuste por proventos nem por desdobramentos.
"""
import io
import urllib.request
import zipfile

import pandas as pd

import config as C

URL = "https://bvmf.bmfbovespa.com.br/InstDados/SerHist/COTAHIST_A{ano}.ZIP"
ANOS = range(2020, 2027)
B3_DIR = C.DATA_DIR / "b3"
# 02 lote padrão; 05 sancionadas; 06 concordatárias; 07/08 recuperação extra/judicial
CODBDI_OK = {"02", "05", "06", "07", "08"}


def baixar(ano: int):
    B3_DIR.mkdir(parents=True, exist_ok=True)
    destino = B3_DIR / f"COTAHIST_A{ano}.ZIP"
    if not destino.exists():
        print(f"baixando {destino.name}...")
        tmp = destino.with_suffix(".part")
        req = urllib.request.Request(URL.format(ano=ano), headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
            while bloco := r.read(1 << 20):
                f.write(bloco)
        tmp.rename(destino)
    return destino


def ler_linha(linha: str) -> dict | None:
    if not linha.startswith("01") or linha[24:27] != "010" or linha[10:12] not in CODBDI_OK:
        return None
    return {
        "data": pd.Timestamp(linha[2:10]),
        "ticker": linha[12:24].strip(),
        "preult": int(linha[108:121]) / 100,
        "quatot": int(linha[152:170]),
        "fatcot": int(linha[210:217]),
    }


def ler(ano: int, tickers: set[str]) -> pd.DataFrame:
    linhas = []
    with zipfile.ZipFile(baixar(ano)) as z:
        with z.open(z.namelist()[0]) as f:
            for raw in io.TextIOWrapper(f, encoding="latin-1"):
                if raw[12:24].strip() in tickers and (r := ler_linha(raw)):
                    linhas.append(r)
    return pd.DataFrame(linhas)


def fechamentos(tickers) -> pd.DataFrame:
    """Preço de fechamento bruto por cota unitária (PREULT/FATCOT), datas × tickers."""
    path = C.DATA_DIR / "b3_close.pkl"
    if path.exists():
        return pd.read_pickle(path)
    df = pd.concat([ler(a, set(tickers)) for a in ANOS], ignore_index=True)
    df["preco"] = df["preult"] / df["fatcot"]
    # se houver mais de um CODBDI no mesmo dia, fica o de maior quantidade
    df = df.sort_values("quatot").drop_duplicates(["data", "ticker"], keep="last")
    out = df.pivot(index="data", columns="ticker", values="preco").sort_index()
    out.to_pickle(path)
    return out


if __name__ == "__main__":
    from load_data import precos_yahoo
    y = precos_yahoo()
    b3 = fechamentos(y.columns)
    faltam = sorted(set(y.columns) - set(b3.columns))
    print(f"B3: {len(b3)} pregões de {b3.index[0].date()} a {b3.index[-1].date()}, "
          f"{b3.shape[1]} de {y.shape[1]} tickers do xlsx; sem dados B3: {faltam}")
