"""Reconstrói, a partir dos prompts já enviados, o mapa código -> ticker de cada data.

Cada linha do prompt anônimo traz 7 estatísticas da ação na janela; recalculando-as com os
tickers reais, cada código casa com exatamente uma ação. O script falha se alguma linha não
casar ou casar com mais de uma, e grava ai/mapas_anonimos.json (só datas ainda não gravadas).
Uso (de dentro de backtest/): python ai/fixar_mapas.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402
from ai.anonimizar import MAPAS  # noqa: E402
from ai.make_prompt import estatisticas  # noqa: E402
from engine import contexto, datas_rebalanceamento  # noqa: E402
from load_data import cdi_diario, precos  # noqa: E402

PASTA = C.ROOT / "ai" / "prompts"


def linhas_prompt(arq: Path) -> list[list]:
    linhas = arq.read_text(encoding="utf-8").splitlines()
    i = next(k for k, l in enumerate(linhas) if l.startswith("ativo,"))
    out = []
    for l in linhas[i + 1:]:
        if not l.strip():
            break
        c = l.split(",")
        out.append([c[0]] + [float(x) for x in c[1:]])
    return out


def reconstruir() -> dict:
    p = precos()
    cdi = cdi_diario(p.index)
    mapas = json.loads(MAPAS.read_text(encoding="utf-8")) if MAPAS.exists() else {}
    for d in datas_rebalanceamento(p.index):
        chave = f"{d:%Y-%m-%d}"
        ctx = contexto(p, cdi, p.index.get_loc(d))
        est = estatisticas(ctx)
        por_stats = {}
        for t, r in zip(est.index, est.values.tolist()):
            por_stats.setdefault(tuple(r), []).append(t)
        achados = {}
        for modo in ("livre", "markowitz"):
            arq = next((PASTA / f"{modo}_anon").glob(f"*_{chave}.txt"), None)
            if arq is None:
                continue
            for r in linhas_prompt(arq):
                ts = por_stats.get(tuple(r[1:]), [])
                if len(ts) != 1:
                    raise SystemExit(f"{chave} {modo}: código {r[0]} casa com {len(ts)} ações {ts}")
                if achados.get(r[0], ts[0]) != ts[0]:
                    raise SystemExit(f"{chave}: código {r[0]} aponta para ações diferentes nos dois modos")
                achados[r[0]] = ts[0]
        if not achados:
            continue
        if sorted(achados.values()) != sorted(ctx.universo):
            raise SystemExit(f"{chave}: o prompt não cobre exatamente o universo da data")
        novo = {t: c for c, t in achados.items()}
        if chave in mapas and mapas[chave] != novo:
            raise SystemExit(f"{chave}: mapa gravado difere do reconstruído")
        mapas[chave] = novo
        print(f"{chave}: {len(novo)} códigos reconstruídos")
    MAPAS.write_text(json.dumps(mapas, indent=1, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    return mapas


if __name__ == "__main__":
    reconstruir()
    print(f"Gravado em {MAPAS}")
