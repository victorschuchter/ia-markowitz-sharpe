"""Lista saltos de preço suspeitos (possível desdobramento/grupamento não ajustado pelo Yahoo).

Critério: |retorno diário| > 40% num dia em que o Ibovespa variou menos de 5% e sem
evento na aba Desdobramentos. Não corrige nada: gera output/saltos_suspeitos.csv
para conferência manual com o COTAHIST/B3.
"""
import pandas as pd

import config as C
from load_data import ibovespa, precos

LIMITE = 0.40


def main():
    p = precos()
    ib = ibovespa(p.index).pct_change()
    r = p.pct_change(fill_method=None).stack()
    r = r[r.abs() > LIMITE]
    desd = pd.read_excel(C.XLSX, sheet_name="Desdobramentos")
    eventos = {(t, pd.Timestamp(d).normalize()) for t, d in zip(desd["Ticker"], desd["Data"])}
    linhas = [{"data": d.date(), "ticker": t, "retorno_dia": round(x, 3), "ibov_dia": round(ib[d], 3)}
              for (d, t), x in r.items() if abs(ib[d]) < 0.05 and (t, d) not in eventos]
    out = pd.DataFrame(linhas).sort_values(["ticker", "data"])
    C.OUTPUT_DIR.mkdir(exist_ok=True)
    out.to_csv(C.OUTPUT_DIR / "saltos_suspeitos.csv", index=False)
    print(f"{len(out)} saltos suspeitos em {out['ticker'].nunique()} tickers → output/saltos_suspeitos.csv")


if __name__ == "__main__":
    main()
