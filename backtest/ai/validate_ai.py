"""Validação rígida das respostas das IAs. Nada é corrigido: resposta inválida é rejeitada.

Formatos aceitos (JSON):
  modo "livre":     {"pesos": [{"ativo": "A001", "peso": 0.08}, ...], "justificativa": "..."}
                    (o formato antigo {"pesos": {"A001": 0.08, ...}} também é aceito)
  modo "markowitz": {"selecao": ["A001", ...], "justificativa": "..."}
"""
import json

import config as C


class RespostaInvalida(ValueError):
    pass


def _sem_duplicatas(pares):
    chaves = [k for k, _ in pares]
    dup = {k for k in chaves if chaves.count(k) > 1}
    if dup:
        raise RespostaInvalida(f"chaves duplicadas: {sorted(dup)}")
    return dict(pares)


def validar(texto: str, modo: str, permitidos: set[str]) -> dict[str, float] | list[str]:
    """Retorna pesos (livre) ou seleção (markowitz) já conferidos. Lança RespostaInvalida."""
    try:
        obj = json.loads(texto, object_pairs_hook=_sem_duplicatas)
    except json.JSONDecodeError as e:
        raise RespostaInvalida(f"JSON inválido: {e}") from e
    if not isinstance(obj, dict):
        raise RespostaInvalida("resposta deve ser um objeto JSON")

    if modo == "livre":
        pesos = obj.get("pesos")
        if isinstance(pesos, list):              # formato atual: [{"ativo": "A001", "peso": 0.1}, ...]
            if not all(isinstance(x, dict) and set(x) == {"ativo", "peso"} and isinstance(x["ativo"], str)
                       for x in pesos):
                raise RespostaInvalida('cada item de "pesos" deve ser {"ativo": "...", "peso": número}')
            nomes = [x["ativo"] for x in pesos]
            dup = sorted({n for n in nomes if nomes.count(n) > 1})
            if dup:
                raise RespostaInvalida(f"ativos repetidos em pesos: {dup}")
            pesos = {x["ativo"]: x["peso"] for x in pesos}
        if not isinstance(pesos, dict) or not pesos:
            raise RespostaInvalida('falta o campo "pesos" (lista não vazia)')
        codigos = list(pesos)
        _checar_codigos(codigos, permitidos)
        for k, w in pesos.items():
            if isinstance(w, bool) or not isinstance(w, (int, float)):
                raise RespostaInvalida(f"peso não numérico em {k}: {w!r}")
            if w < 0 or w > C.PESO_MAX + 1e-9:
                raise RespostaInvalida(f"peso fora de [0, {C.PESO_MAX}] em {k}: {w}")
        soma = sum(pesos.values())
        if abs(soma - 1) > C.IA_TOL_SOMA:
            raise RespostaInvalida(f"soma dos pesos = {soma:.4f} (deve ser 1)")
        return {k: float(w) / soma for k, w in pesos.items() if w > 0}

    if modo == "markowitz":
        sel = obj.get("selecao")
        if not isinstance(sel, list) or not all(isinstance(x, str) for x in sel):
            raise RespostaInvalida('falta o campo "selecao" (lista de códigos)')
        if len(set(sel)) != len(sel):
            raise RespostaInvalida("códigos repetidos na seleção")
        _checar_codigos(sel, permitidos)
        return sorted(sel)

    raise ValueError(f"modo desconhecido: {modo}")


def _checar_codigos(codigos, permitidos):
    fora = [c for c in codigos if c not in permitidos]
    if fora:
        raise RespostaInvalida(f"ativos inexistentes no universo desta data: {fora}")
    n = len(codigos)
    if not C.IA_MIN_ACOES <= n <= C.IA_MAX_ACOES:
        raise RespostaInvalida(f"{n} ações; exigido entre {C.IA_MIN_ACOES} e {C.IA_MAX_ACOES}")
