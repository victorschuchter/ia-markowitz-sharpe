import json

import numpy as np
import pandas as pd
import pytest

from consistencia import concordancia, h5, jaccard, sobreposicao
from strategies.ia import descobrir


def test_jaccard_e_sobreposicao():
    a = {"A": 0.5, "B": 0.5}
    assert jaccard(a, a) == 1 and sobreposicao(a, a) == pytest.approx(1)
    assert jaccard(a, {"C": 1.0}) == 0 and sobreposicao(a, {"C": 1.0}) == pytest.approx(0)
    b = {"A": 0.5, "C": 0.5}
    assert jaccard(a, b) == pytest.approx(1 / 3)
    assert sobreposicao(a, b) == pytest.approx(0.5)


def test_concordancia_media_dos_pares():
    d = pd.Timestamp("2021-01-04")
    reps = {"rep01": {d: {"A": 1.0}}, "rep02": {d: {"A": 1.0}}, "rep03": {d: {"B": 1.0}}}
    c = concordancia(reps)
    assert c.loc[0, "n_reps"] == 3
    assert c.loc[0, "jaccard_medio"] == pytest.approx(1 / 3)       # pares: (1,2)=1, (1,3)=0, (2,3)=0


def _resp(pasta, data="2021-01-04"):
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / f"{data}.json").write_text(json.dumps({"selecao": []}), encoding="utf-8")


def test_descobrir_repeticoes_e_formato_antigo(tmp_path):
    for k in range(1, 6):
        _resp(tmp_path / "claude" / "markowitz_anon" / f"rep{k:02d}")
    _resp(tmp_path / "gpt" / "livre_anon")                          # formato antigo: sem repNN
    (tmp_path / "gpt" / "outra_coisa").mkdir()                      # pasta ignorada
    achados = descobrir(tmp_path)
    claude = [a for a in achados if a["modelo"] == "claude"]
    assert len(claude) == 5 and len({a["grupo"] for a in claude}) == 1
    assert [a["rep"] for a in claude] == [f"rep{k:02d}" for k in range(1, 6)]
    gpt = [a for a in achados if a["modelo"] == "gpt"]
    assert len(gpt) == 1 and gpt[0]["rep"] == "rep01" and gpt[0]["subpasta"] == ""
    assert np.all([a["var"] == "anon" for a in achados])


def _grupo(modelo, modo, var, med, mn, mx):
    return {"modelo": modelo, "modo": modo, "var": var, "sharpe_com_mediana": med, "sharpe_com_min": mn,
            "sharpe_com_max": mx, "final_com_mediana": 2e6}


def test_h5_compara_real_com_anon():
    pg = pd.DataFrame([_grupo("claude", "livre", "anon", 0.20, 0.15, 0.25),
                       _grupo("claude", "livre", "real", 0.30, 0.28, 0.35),       # acima de todas as anon
                       _grupo("claude", "markowitz", "anon", 0.20, 0.15, 0.25),
                       _grupo("claude", "markowitz", "real", 0.18, 0.10, 0.22),
                       _grupo("gpt", "livre", "anon", 0.1, 0.1, 0.1)])          # sem real: fica de fora
    r = h5(pg).set_index("modo")
    assert len(r) == 2
    assert r.at["livre", "dif_sharpe_real_menos_anon"] == pytest.approx(0.10)
    assert r.at["livre", "real_melhor_fora_da_faixa"]
    assert r.at["markowitz", "dif_sharpe_real_menos_anon"] == pytest.approx(-0.02)
    assert not r.at["markowitz", "real_melhor_fora_da_faixa"]
    assert h5(pd.DataFrame()).empty
