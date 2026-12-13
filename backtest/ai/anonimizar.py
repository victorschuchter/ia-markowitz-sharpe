"""Códigos anônimos (A001...) de cada data de rebalanceamento, gravados em disco e nunca refeitos.

ai/mapas_anonimos.json guarda, para cada data, o mapa ticker -> código usado no prompt daquela
data. O mesmo mapa é usado para ler a resposta da IA (strategies/ia.py) e no site.
Datas novas ganham um mapa sorteado com semente fixa, gravado na primeira vez.

Histórico: até 12/12/2026 havia um único arquivo (mapa_anonimo.json) refeito sempre que surgia
um ticker novo, o que tornava o mapa dependente da ordem das chamadas. Os mapas dos prompts já
enviados foram reconstruídos por ai/fixar_mapas.py (cada linha do prompt casa com uma única ação).
"""
import json

import numpy as np
import pandas as pd

import config as C

MAPAS = C.ROOT / "ai" / "mapas_anonimos.json"


def _ler() -> dict:
    return json.loads(MAPAS.read_text(encoding="utf-8")) if MAPAS.exists() else {}


def mapa_da_data(data, tickers) -> dict[str, str]:
    """Mapa ticker -> código da data. Se já existe, exige o mesmo conjunto de tickers."""
    chave = f"{pd.Timestamp(data):%Y-%m-%d}"
    todos = _ler()
    if chave in todos:
        m = todos[chave]
        if set(m) != set(tickers):
            raise ValueError(f"Universo de {chave} difere do mapa gravado ({len(m)} × {len(set(tickers))} ações).")
        return m
    semente = C.SEED + pd.Timestamp(data).toordinal()
    ordem = np.random.default_rng(semente).permutation(sorted(tickers))
    m = {str(t): f"A{k + 1:03d}" for k, t in enumerate(ordem)}
    todos[chave] = m
    MAPAS.write_text(json.dumps(todos, indent=1, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    return m


def inverso(m: dict[str, str]) -> dict[str, str]:
    return {v: k for k, v in m.items()}
