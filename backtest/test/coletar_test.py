import json

import pytest

from ai import coletar as K
from ai import provedores as P
from strategies.ia import descobrir

CHAVE = "sk-segredo-que-nao-pode-vazar"


class Falsa(P.Provedor):
    provedor = "openai"

    def __init__(self, falhas_temporarias=0, definitivo_na=None):
        super().__init__("falsa", "modelo-falso-1", {"temperatura": 0})
        self.n, self.falhas, self.definitivo_na = 0, falhas_temporarias, definitivo_na
        self.api_key = CHAVE

    def _chamar(self, prompt, esq):
        self.n += 1
        if self.falhas:
            self.falhas -= 1
            raise P.ErroTemporario("429 limite")
        if self.definitivo_na and self.n >= self.definitivo_na:
            raise P.ErroDefinitivo("chave inválida")
        return '{"selecao": ["A001"], "justificativa": "teste"}', {
            "modelo_devolvido": "modelo-falso-1-2026", "tokens_entrada": 100, "tokens_saida": 10, "motivo_parada": "fim"}


@pytest.fixture
def prompts(tmp_path, monkeypatch):
    pasta = tmp_path / "prompts" / "markowitz_anon"
    pasta.mkdir(parents=True)
    for i, d in enumerate(["2021-01-04", "2021-04-01"], 1):
        (pasta / f"{i:02d}_{d}.txt").write_text("prompt de teste", encoding="utf-8")
    monkeypatch.setattr(K, "PROMPTS", tmp_path / "prompts")
    return tmp_path / "decisoes"


def test_coleta_grava_onde_o_backtest_le_e_retoma(prompts):
    raiz = prompts
    lista = K.tarefas("falsa", ["markowitz"], ["anon"], 3, raiz)
    assert len(lista) == 6
    feitas, erro = K.coletar(Falsa(), lista, raiz, paralelo=2, espera=lambda s: None)
    assert (feitas, erro) == (6, None)
    arq = raiz / "falsa" / "markowitz_anon" / "rep02" / "2021-04-01.json"
    assert arq.read_text(encoding="utf-8") == '{"selecao": ["A001"], "justificativa": "teste"}'   # sem alteração
    achados = descobrir(raiz)
    assert sorted(a["rep"] for a in achados) == ["rep01", "rep02", "rep03"]
    assert K.tarefas("falsa", ["markowitz"], ["anon"], 3, raiz) == []                          # retomar: nada pendente
    assert len(K.tarefas("falsa", ["markowitz"], ["anon"], 5, raiz)) == 4                      # só as repetições novas


def test_info_log_e_chave_nao_vaza(prompts):
    raiz = prompts
    K.coletar(Falsa(), K.tarefas("falsa", ["markowitz"], ["anon"], 1, raiz), raiz, 1, espera=lambda s: None)
    info = json.loads((raiz / "falsa" / "info.json").read_text(encoding="utf-8"))
    assert info["modelos_devolvidos"] == ["modelo-falso-1-2026"] and info["chamadas"] == 2
    assert info["tokens_entrada"] == 200 and info["config"]["temperatura"] == 0
    assert (raiz / "falsa" / "log_coleta.csv").exists()
    for arq in (raiz / "falsa").rglob("*"):
        if arq.is_file():
            assert CHAVE not in arq.read_text(encoding="utf-8")


def test_erro_temporario_repete_e_definitivo_para(prompts):
    raiz = prompts
    esperas = []
    feitas, erro = K.coletar(Falsa(falhas_temporarias=2), K.tarefas("falsa", ["markowitz"], ["anon"], 1, raiz),
                             raiz, 1, espera=esperas.append)
    assert feitas == 2 and erro is None and len(esperas) == 2
    raiz2 = raiz.parent / "outra"
    feitas, erro = K.coletar(Falsa(definitivo_na=2), K.tarefas("falsa", ["markowitz"], ["anon"], 3, raiz2),
                             raiz2, 1, espera=lambda s: None)
    assert feitas == 1 and "chave inválida" in erro


class Rodada:
    """Substitui subprocess.run e devolve uma saída do Claude Code."""

    def __init__(self, saida: dict):
        self.saida, self.chamadas = saida, []

    def __call__(self, cmd, **kw):
        self.chamadas.append((cmd, kw))
        return type("R", (), {"stdout": json.dumps(self.saida), "stderr": "", "returncode": 0})()


def _saida_ok(**extra):
    o = {"is_error": False, "result": '{"selecao": ["A001"], "justificativa": "x"}', "session_id": "s1",
         "terminal_reason": "completed", "total_cost_usd": 0.05,
         "modelUsage": {"claude-opus-5-5": {"canonicalModel": "claude-opus-5-5", "inputTokens": 10, "outputTokens": 50,
                                            "cacheReadInputTokens": 0, "cacheCreationInputTokens": 900},
                        "claude-haiku-5-5": {"canonicalModel": "claude-haiku-5-5", "inputTokens": 1200, "outputTokens": 25}}}
    o.update(extra)
    return o


def _cc(saida):
    rodar = Rodada(saida)
    return P.ClaudeCodeProvedor("claude", "claude-opus-5-5", {"effort": "medium"}, sistema="neutro",
                                executavel="claude.exe", rodar=rodar), rodar


def test_claude_code_comando_isolado(tmp_path):
    prov, rodar = _cc(_saida_ok())
    texto, meta = prov.chamar("PROMPT", P.esquema("markowitz"))
    assert texto == '{"selecao": ["A001"], "justificativa": "x"}'
    assert meta["modelo_devolvido"] == "claude-opus-5-5" and "claude-haiku-5-5" in meta["modelos_auxiliares"]
    cmd, kw = rodar.chamadas[0]
    assert kw["input"] == "PROMPT"                                   # prompt via stdin
    i = cmd.index("--tools")
    assert cmd[i + 1] == ""                                          # sem ferramentas
    assert cmd[cmd.index("--system-prompt") + 1] == "neutro"
    assert cmd[cmd.index("--model") + 1] == "claude-opus-5-5" and "--fallback-model" not in cmd
    assert "--no-session-persistence" in cmd
    assert "coleta_ia_" in kw["cwd"] and "Trabalho" not in kw["cwd"]   # pasta temporária, fora do projeto


def test_claude_code_erros():
    prov, _ = _cc(_saida_ok(is_error=True, api_error_status=None,
                            result="Claude AI usage limit reached|1734000000"))
    with pytest.raises(P.ErroLimite):
        prov.chamar("p", P.esquema("markowitz"))
    prov, _ = _cc(_saida_ok(is_error=True, api_error_status=400, result="API Error: 400 does not support this model"))
    with pytest.raises(P.ErroDefinitivo):
        prov.chamar("p", P.esquema("markowitz"))
    prov, _ = _cc(_saida_ok(is_error=True, api_error_status=529, result="Overloaded"))
    with pytest.raises(P.ErroTemporario):
        prov.chamar("p", P.esquema("markowitz"))
    so_haiku = _saida_ok()
    so_haiku["modelUsage"].pop("claude-opus-5-5")
    prov, _ = _cc(so_haiku)
    with pytest.raises(P.ErroDefinitivo, match="modelo declarado"):
        prov.chamar("p", P.esquema("markowitz"))


def test_limite_para_a_coleta_e_permite_retomar(prompts):
    raiz = prompts
    prov, _ = _cc(_saida_ok(is_error=True, api_error_status=None, result="usage limit reached, resets at 18h"))
    feitas, erro = K.coletar(prov, K.tarefas("claude", ["markowitz"], ["anon"], 2, raiz), raiz, 1, espera=lambda s: None)
    assert feitas == 0 and "retome" in erro
    assert len(K.tarefas("claude", ["markowitz"], ["anon"], 2, raiz)) == 4   # nada gravado: tudo continua pendente


def test_esquemas_estritos():
    for modo in ("livre", "markowitz"):
        e = P.esquema(modo)
        assert e["additionalProperties"] is False and set(e["required"]) == set(e["properties"])
    item = P.esquema("livre")["properties"]["pesos"]["items"]
    assert item["additionalProperties"] is False and item["required"] == ["ativo", "peso"]
