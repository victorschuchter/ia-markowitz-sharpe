"""Eventos corporativos oficiais (desdobramento, grupamento, bonificação, cisão...) pela API da B3."""
import base64
import json
import re
import time
import urllib.request

import pandas as pd

import config as C

URL = ("https://sistemaswebb3-listados.b3.com.br/listedCompaniesProxy/CompanyCall/"
       "GetListedSupplementCompany/{}")
# Fator da B3 -> novas ações por ação antiga
RAZAO = {
    "GRUPAMENTO": lambda f: f,                 # 0,01 = 100 viram 1
    "DESDOBRAMENTO": lambda f: 1 + f / 100,    # 100 = +100% de ações (1 vira 2)
    "BONIFICACAO": lambda f: 1 + f / 100,      # 10 = +10% de ações
}


def emissor(ticker: str) -> str:
    return re.sub(r"\d+$", "", ticker)


def _consultar(emp: str) -> list[dict]:
    q = base64.b64encode(json.dumps({"issuingCompany": emp, "language": "pt-br"}).encode()).decode()
    req = urllib.request.Request(URL.format(q), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.load(r)
    d = d[0] if isinstance(d, list) and d else d
    return (d or {}).get("stockDividends") or []


def eventos(tickers) -> pd.DataFrame:
    """Uma linha por evento: ticker (pelo ISIN), data_com, tipo, fator, razao (NaN se não for split)."""
    path = C.DATA_DIR / "eventos_b3.csv"
    if path.exists():
        return pd.read_csv(path, parse_dates=["data_com"])
    linhas, falhas = [], []
    for emp in sorted({emissor(t) for t in tickers}):
        for tentativa in range(3):
            try:
                evs = _consultar(emp)
                break
            except Exception as e:
                erro = e
                time.sleep(2)
        else:
            falhas.append(emp)
            print(f"  {emp}: falha na API ({erro})")
            continue
        for ev in evs:
            data = pd.to_datetime(ev.get("lastDatePrior"), dayfirst=True, errors="coerce")
            if pd.isna(data) or data.year < 2020:
                continue
            tipo = (ev.get("label") or "").upper().replace("Ç", "C").replace("Ã", "A")
            fator = float(str(ev.get("factor", "nan")).replace(".", "").replace(",", "."))
            isin = ev.get("isinCode", "")
            linhas.append({
                "emissor": emp, "isin": isin, "ativo_emitido": ev.get("assetIssued", ""),
                "data_com": data, "tipo": tipo, "fator": fator,
                "razao": RAZAO[tipo](fator) if tipo in RAZAO else float("nan"),
            })
        time.sleep(0.2)
    df = pd.DataFrame(linhas, columns=["emissor", "isin", "ativo_emitido", "data_com", "tipo", "fator", "razao"])
    # o mesmo evento aparece uma vez por ativo emitido (ação, recibo, direito): conta uma vez
    df = df.drop_duplicates(["isin", "ativo_emitido", "data_com", "tipo"])
    if not falhas:                             # só grava cache completo
        df.to_csv(path, index=False)
    return df


def isin_para_ticker(isin: str, tickers) -> list[str]:
    """BRPCARACNOR3 -> PCAR3. ISIN: BR + emissor(4) + tipo(ACN=ação; UNT/CDA=unit) + OR/PR/PA... ."""
    if not isinstance(isin, str) or len(isin) != 12:
        return []
    emp, tipo, esp = isin[2:6], isin[6:9], isin[9:11]
    classe = {"OR": "3", "PR": "4", "PA": "5", "PB": "6", "PC": "7", "PD": "8"}.get(esp)
    cands = [t for t in tickers if emissor(t) == emp]
    if tipo in ("UNT", "CDA"):
        return [t for t in cands if t.endswith("11")]
    if tipo != "ACN":                          # recibos, direitos, debêntures: não é a ação
        return []
    return [t for t in cands if classe and t == emp + classe]
