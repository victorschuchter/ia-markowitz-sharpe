"""Mapas anônimos por data e dados do jogo "Você × IA"."""
import json

import pytest

import config as C
import site_html
from ai import anonimizar
from ai.fixar_mapas import linhas_prompt
from ai.make_prompt import estatisticas
from engine import contexto, datas_rebalanceamento

PROMPTS = C.ROOT / "ai" / "prompts" / "livre_anon"
pytestmark = pytest.mark.skipif(not (PROMPTS.exists() and anonimizar.MAPAS.exists()), reason="prompts não gerados")


def test_mapa_da_data_e_fixo_e_exige_o_mesmo_universo(tmp_path, monkeypatch):
    monkeypatch.setattr(anonimizar, "MAPAS", tmp_path / "m.json")
    a = anonimizar.mapa_da_data("2021-01-04", ["X", "Y", "Z"])
    assert anonimizar.mapa_da_data("2021-01-04", ["Z", "Y", "X"]) == a       # gravado, não refeito
    b = anonimizar.mapa_da_data("2021-04-01", ["X", "Y", "W"])                # outra data não mexe na primeira
    assert json.loads((tmp_path / "m.json").read_text())["2021-01-04"] == a and set(b) == {"X", "Y", "W"}
    with pytest.raises(ValueError):
        anonimizar.mapa_da_data("2021-01-04", ["X", "Y"])


@pytest.fixture(scope="module")
def dados():
    from load_data import cdi_diario, ibovespa, precos
    p = precos()
    datas = datas_rebalanceamento(p.index)
    ib = ibovespa(p.index).loc[datas[0]:]
    return p, cdi_diario(p.index), datas, site_html._jogo(p, ib, datas, p.index[-1])


def test_mapa_gravado_reproduz_o_prompt_enviado(dados):
    """Cada código do prompt, decodificado pelo mapa gravado, tem exatamente as estatísticas da linha."""
    p, cdi, datas, _ = dados
    mapas = json.loads(anonimizar.MAPAS.read_text(encoding="utf-8"))
    for d in (datas[0], datas[5], datas[-1]):
        ctx = contexto(p, cdi, p.index.get_loc(d))
        est = estatisticas(ctx)
        inv = anonimizar.inverso(mapas[f"{d:%Y-%m-%d}"])
        for modo in ("livre", "markowitz"):
            arq = next((C.ROOT / "ai" / "prompts" / f"{modo}_anon").glob(f"*_{d:%Y-%m-%d}.txt"))
            for r in linhas_prompt(arq):
                assert est.loc[inv[r[0]]].tolist() == r[1:]


def test_tabela_do_jogo_igual_ao_prompt_e_ao_universo(dados):
    p, cdi, datas, j = dados
    assert len(j["rodadas"]) == len(datas)
    for k in (0, len(datas) // 2, len(datas) - 1):
        r = j["rodadas"][k]
        arq = next(PROMPTS.glob(f"*_{r['data']:%Y-%m-%d}.txt"))
        assert [l[0] for l in r["linhas"]] == [l[0] for l in linhas_prompt(arq)]
        uni = contexto(p, cdi, p.index.get_loc(r["data"])).universo
        assert sorted(r["mapa"].values()) == sorted(uni)


def test_precos_param_na_proxima_data(dados):
    p, _, datas, j = dados
    for k, r in enumerate(j["rodadas"]):
        fim = datas[k + 1] if k + 1 < len(datas) else p.index[-1]
        assert r["dias"][0] == r["data"] and r["dias"][-1] == fim
        assert all(len(s) == len(r["dias"]) and s[0] == 1.0 for s in r["p"])


def test_compra_e_segura_bate_com_o_preco(dados):
    """Espelho da função JS jogoCaminho: sem custo, valor final = Σ w·P(fim)/P(início) + caixa."""
    p, _, _, j = dados
    r = j["rodadas"][1]
    cods = [l[0] for l in r["linhas"]][:4]
    w = {r["mapa"][c]: 0.2 for c in cods}                      # 80% investido, 20% em caixa
    esperado = sum(0.2 * p[t].ffill().loc[r["ate"]] / p[t].ffill().loc[r["data"]] for t in w) + 0.2
    linha = {r["mapa"][l[0]]: i for i, l in enumerate(r["linhas"])}
    calculado = sum(wt * r["p"][linha[t]][-1] for t, wt in w.items()) + 0.2
    assert calculado == pytest.approx(esperado, rel=1e-3)
