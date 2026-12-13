import json

import pytest

from ai.validate_ai import RespostaInvalida, validar

UNIV = {f"A{k:03d}" for k in range(1, 51)}
DEZ = [f"A{k:03d}" for k in range(1, 11)]


def livre(pesos):
    return json.dumps({"pesos": pesos, "justificativa": "x"})


def lista(pares):
    return json.dumps({"pesos": [{"ativo": a, "peso": w} for a, w in pares], "justificativa": "x"})


def test_resposta_valida_passa():
    assert validar(livre({c: 0.1 for c in DEZ}), "livre", UNIV) == {c: 0.1 for c in DEZ}
    assert validar(lista([(c, 0.1) for c in DEZ]), "livre", UNIV) == {c: 0.1 for c in DEZ}


@pytest.mark.parametrize("texto", [
    lista([(c, 0.1) for c in DEZ[:9]] + [(DEZ[0], 0.1)]),                    # ativo repetido na lista
    lista([(c, 0.1) for c in DEZ[:9]] + [("Z999", 0.1)]),                    # ativo inventado
    json.dumps({"pesos": [{"ativo": "A001"}] + [{"ativo": c, "peso": 0.1} for c in DEZ[1:]]}),  # item sem peso
])
def test_formato_lista_invalido_e_rejeitado(texto):
    with pytest.raises(RespostaInvalida):
        validar(texto, "livre", UNIV)
    assert validar(json.dumps({"selecao": DEZ}), "markowitz", UNIV) == DEZ


@pytest.mark.parametrize("texto,modo", [
    (livre({**{c: 0.1 for c in DEZ[:9]}, "Z999": 0.1}), "livre"),          # ativo inventado
    (livre({**{c: 0.1 for c in DEZ[:9]}, "PETR4": 0.1}), "livre"),         # ticker real no modo anônimo
    (livre({**{c: 0.085 for c in DEZ[:8]}, DEZ[8]: 0.15, DEZ[9]: 0.17}), "livre"),  # peso > 10%
    (livre({c: 0.09 for c in DEZ}), "livre"),                               # soma 0,9
    (livre({**{c: 0.1 for c in DEZ[:9]}, DEZ[9]: -0.1}), "livre"),          # negativo
    (livre({c: 0.2 for c in DEZ[:5]}), "livre"),                            # poucas ações
    ('{"pesos": {"A001": 0.1, "A001": 0.1}}', "livre"),                     # duplicata
    (json.dumps({"selecao": DEZ + ["A001"]}), "markowitz"),                 # repetido
    (json.dumps({"selecao": DEZ[:9] + ["A999"]}), "markowitz"),             # fora do universo
    ("Claro! Aqui está a carteira: ...", "livre"),                          # não é JSON
    (livre({c: "10%" for c in DEZ}), "livre"),                              # peso texto
])
def test_respostas_invalidas_sao_rejeitadas(texto, modo):
    with pytest.raises(RespostaInvalida):
        validar(texto, modo, UNIV)
