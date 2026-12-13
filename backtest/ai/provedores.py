"""Um adaptador por API (OpenAI, Google Gemini, Anthropic) com a mesma interface.

    chamar(prompt, esquema) -> (texto, metadados)

`texto` é a resposta do modelo exatamente como veio (nunca é corrigida aqui).
Erros viram ErroTemporario (vale repetir: limite de requisições, servidor, rede)
ou ErroDefinitivo (chave inválida, modelo inexistente, pedido inválido).
As chaves vêm só das variáveis de ambiente lidas pelos próprios SDKs.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
import time

ENV_CHAVE = {"openai": "OPENAI_API_KEY", "gemini": "GEMINI_API_KEY", "anthropic": "ANTHROPIC_API_KEY",
             "claude_code": "(login do Claude Code)"}


class ErroTemporario(Exception):
    pass


class ErroDefinitivo(Exception):
    pass


class ErroLimite(ErroDefinitivo):
    """Cota esgotada (assinatura ou faixa gratuita): parar e retomar mais tarde."""


def esquema(modo: str) -> dict:
    """Esquema JSON da resposta, igual para as três APIs (só forma; os códigos válidos
    não entram no esquema para que alucinações continuem mensuráveis pelo validador)."""
    if modo == "livre":
        item = {"type": "object", "properties": {"ativo": {"type": "string"}, "peso": {"type": "number"}},
                "required": ["ativo", "peso"], "additionalProperties": False}
        props = {"pesos": {"type": "array", "items": item}}
        obrig = ["pesos", "justificativa"]
    else:
        props = {"selecao": {"type": "array", "items": {"type": "string"}}}
        obrig = ["selecao", "justificativa"]
    props["justificativa"] = {"type": "string"}
    return {"type": "object", "properties": props, "required": obrig, "additionalProperties": False}


def _menciona_temperatura(e) -> bool:
    return "temperature" in str(e).lower()


class Provedor:
    provedor = ""

    def __init__(self, nome: str, modelo: str, opcoes: dict | None = None, sistema: str | None = None):
        self.nome, self.modelo, self.opcoes, self.sistema = nome, modelo, dict(opcoes or {}), sistema
        self.usa_temperatura = "temperatura" in self.opcoes
        self.observacoes = []

    def tem_chave(self) -> bool:
        return bool(os.environ.get(ENV_CHAVE[self.provedor]))

    def config_registrada(self) -> dict:
        cfg = {k: v for k, v in self.opcoes.items() if k != "temperatura"}
        cfg["temperatura"] = self.opcoes["temperatura"] if self.usa_temperatura else "padrão do modelo (não ajustável ou não usada)"
        cfg["prompt_sistema"] = self.sistema
        if self.observacoes:
            cfg["observacoes"] = sorted(set(self.observacoes))
        return cfg

    def chamar(self, prompt: str, esq: dict) -> tuple[str, dict]:
        inicio = time.time()
        texto, meta = self._chamar(prompt, esq)
        meta["latencia_s"] = round(time.time() - inicio, 2)
        return texto, meta


class OpenAIProvedor(Provedor):
    provedor = "openai"

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        import openai
        self.sdk = openai
        self.cliente = openai.OpenAI(max_retries=0, timeout=600) if self.tem_chave() else None

    def listar(self):
        return sorted(m.id for m in self.cliente.models.list())

    def _chamar(self, prompt, esq):
        o = self.sdk
        args = dict(model=self.modelo, input=prompt, max_output_tokens=self.opcoes.get("max_tokens", 16000),
                    text={"format": {"type": "json_schema", "name": "carteira", "schema": esq, "strict": True}})
        if self.sistema:
            args["instructions"] = self.sistema
        if self.opcoes.get("reasoning_effort"):
            args["reasoning"] = {"effort": self.opcoes["reasoning_effort"]}
        if self.usa_temperatura:
            args["temperature"] = self.opcoes["temperatura"]
        try:
            r = self.cliente.responses.create(**args)
        except o.BadRequestError as e:
            if self.usa_temperatura and _menciona_temperatura(e):
                self.usa_temperatura = False
                self.observacoes.append("modelo recusou o parâmetro temperature; coletado sem ele")
                return self._chamar(prompt, esq)
            raise ErroDefinitivo(f"pedido inválido: {e}") from e
        except (o.RateLimitError, o.APIConnectionError, o.APITimeoutError, o.InternalServerError) as e:
            raise ErroTemporario(str(e)) from e
        except o.APIStatusError as e:
            if e.status_code >= 500 or e.status_code in (408, 409, 429):
                raise ErroTemporario(str(e)) from e
            raise ErroDefinitivo(f"HTTP {e.status_code}: {e}") from e
        u = r.usage
        return r.output_text or "", {
            "modelo_devolvido": r.model, "id_resposta": r.id, "status": r.status,
            "motivo_parada": getattr(r.incomplete_details, "reason", None) if r.incomplete_details else "completo",
            "tokens_entrada": getattr(u, "input_tokens", None), "tokens_saida": getattr(u, "output_tokens", None),
        }


class GeminiProvedor(Provedor):
    provedor = "gemini"

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        from google import genai
        from google.genai import errors, types
        self.errors, self.types = errors, types
        self.cliente = genai.Client(api_key=os.environ[ENV_CHAVE["gemini"]]) if self.tem_chave() else None

    def listar(self):
        return sorted(m.name.removeprefix("models/") for m in self.cliente.models.list())

    def _chamar(self, prompt, esq):
        t = self.types
        cfg = dict(response_mime_type="application/json", response_json_schema=esq,
                   max_output_tokens=self.opcoes.get("max_tokens", 16000))
        if self.sistema:
            cfg["system_instruction"] = self.sistema
        if self.usa_temperatura:
            cfg["temperature"] = self.opcoes["temperatura"]
        if self.opcoes.get("thinking_level"):
            cfg["thinking_config"] = t.ThinkingConfig(thinking_level=self.opcoes["thinking_level"])
        try:
            r = self.cliente.models.generate_content(model=self.modelo, contents=prompt,
                                                     config=t.GenerateContentConfig(**cfg))
        except self.errors.ClientError as e:
            if e.code == 429:
                if re.search(r"per ?day|PerDay|daily", str(e), re.I):
                    raise ErroLimite(f"cota diária do Gemini esgotada; retome amanhã ({str(e)[:200]})") from e
                raise ErroTemporario(str(e)) from e
            if self.usa_temperatura and _menciona_temperatura(e):
                self.usa_temperatura = False
                self.observacoes.append("modelo recusou o parâmetro temperature; coletado sem ele")
                return self._chamar(prompt, esq)
            raise ErroDefinitivo(f"HTTP {e.code}: {e}") from e
        except self.errors.ServerError as e:
            raise ErroTemporario(str(e)) from e
        except (ConnectionError, TimeoutError) as e:
            raise ErroTemporario(str(e)) from e
        u = r.usage_metadata
        cand = r.candidates[0] if r.candidates else None
        try:
            texto = r.text or ""
        except ValueError:                       # bloqueio de segurança: sem texto
            texto = ""
        return texto, {
            "modelo_devolvido": r.model_version, "id_resposta": getattr(r, "response_id", None),
            "motivo_parada": str(cand.finish_reason) if cand else "sem candidato",
            "tokens_entrada": getattr(u, "prompt_token_count", None),
            "tokens_saida": (getattr(u, "candidates_token_count", 0) or 0) + (getattr(u, "thoughts_token_count", 0) or 0),
        }


class AnthropicProvedor(Provedor):
    provedor = "anthropic"

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        import anthropic
        self.sdk = anthropic
        # o SDK também aceita credenciais de perfil (`ant auth login`), então não exige a variável
        self.cliente = anthropic.Anthropic(max_retries=0, timeout=600)

    def tem_chave(self) -> bool:
        return True

    def listar(self):
        return sorted(m.id for m in self.cliente.models.list())

    def _chamar(self, prompt, esq):
        a = self.sdk
        args = dict(model=self.modelo, max_tokens=self.opcoes.get("max_tokens", 16000),
                    messages=[{"role": "user", "content": prompt}],
                    **({"system": self.sistema} if self.sistema else {}),
                    output_config={"effort": self.opcoes.get("effort", "medium"),
                                   "format": {"type": "json_schema", "schema": esq}})
        # Sem `fallbacks`: toda resposta precisa vir do modelo declarado; recusa vira rejeição.
        try:
            r = self.cliente.messages.create(**args)
        except a.AuthenticationError as e:
            raise ErroDefinitivo("credencial da Anthropic inválida ou ausente (ANTHROPIC_API_KEY)") from e
        except (a.NotFoundError, a.BadRequestError, a.PermissionDeniedError) as e:
            raise ErroDefinitivo(f"{type(e).__name__}: {e.message}") from e
        except (a.RateLimitError, a.APIConnectionError) as e:
            raise ErroTemporario(str(e)) from e
        except a.APIStatusError as e:
            if e.status_code >= 500 or e.status_code in (408, 409):
                raise ErroTemporario(str(e)) from e
            raise ErroDefinitivo(f"HTTP {e.status_code}: {e.message}") from e
        texto = next((b.text for b in r.content if b.type == "text"), "")
        meta = {"modelo_devolvido": r.model, "id_resposta": r.id, "id_requisicao": r._request_id,
                "motivo_parada": r.stop_reason,
                "tokens_entrada": r.usage.input_tokens, "tokens_saida": r.usage.output_tokens}
        if r.stop_reason == "refusal" and r.stop_details:
            meta["recusa"] = {"categoria": r.stop_details.category, "explicacao": r.stop_details.explanation}
        return texto, meta


def _versao(caminho: str) -> tuple:
    m = re.search(r"claude-code-(\d+)\.(\d+)\.(\d+)", caminho)
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)


def achar_claude_code() -> str | None:
    """Executável do Claude Code: CLAUDE_CODE_EXE, senão o mais novo da extensão do VS Code,
    senão o do npm/PATH."""
    if os.environ.get("CLAUDE_CODE_EXE"):
        return os.environ["CLAUDE_CODE_EXE"]
    ext = glob.glob(os.path.expanduser(r"~/.vscode/extensions/anthropic.claude-code-*/resources/native-binary/claude*"))
    ext = [c for c in ext if os.path.isfile(c)]
    if ext:
        return max(ext, key=_versao)
    npm = os.path.join(os.environ.get("APPDATA", ""), "npm", "node_modules", "@anthropic-ai", "claude-code", "bin", "claude.exe")
    return npm if os.path.isfile(npm) else shutil.which("claude")


class ClaudeCodeProvedor(Provedor):
    """Claude pela assinatura do usuário, via Claude Code em modo não interativo (`claude -p`).

    Cada chamada roda numa pasta temporária vazia, sem ferramentas, sem salvar sessão, sem
    configurações do usuário e com o prompt de sistema neutro no lugar do de programação.
    O Claude Code usa um modelo auxiliar pequeno para tarefas internas; ele é registrado nos
    metadados, e a resposta só é aceita se o modelo declarado tiver gerado a saída.
    """
    provedor = "claude_code"

    def __init__(self, *a, executavel=None, rodar=subprocess.run, **k):
        super().__init__(*a, **k)
        self.exe = executavel or achar_claude_code()
        self.rodar = rodar

    def tem_chave(self) -> bool:
        return bool(self.exe)

    def listar(self):
        return [f"{self.modelo} (Claude Code em {self.exe}; aceita apelidos como 'opus' ou nomes completos)"]

    def comando(self, esq) -> list[str]:
        return [self.exe, "-p", "--output-format", "json", "--json-schema", json.dumps(esq),
                "--model", self.modelo, "--effort", self.opcoes.get("effort", "medium"),
                "--system-prompt", self.sistema or "", "--tools", "", "--no-session-persistence",
                "--disable-slash-commands", "--strict-mcp-config", "--setting-sources", "",
                "--prompt-suggestions", "false"]

    def _chamar(self, prompt, esq):
        with tempfile.TemporaryDirectory(prefix="coleta_ia_") as pasta:
            try:
                r = self.rodar(self.comando(esq), input=prompt, capture_output=True, text=True,
                               encoding="utf-8", cwd=pasta, timeout=self.opcoes.get("timeout_s", 900))
            except subprocess.TimeoutExpired as e:
                raise ErroTemporario("Claude Code não respondeu dentro do tempo limite") from e
        try:
            o = json.loads(r.stdout)
        except (json.JSONDecodeError, TypeError) as e:
            raise ErroTemporario(f"saída inesperada do Claude Code (código {r.returncode}): {(r.stderr or r.stdout)[:300]}") from e
        msg = str(o.get("result") or "")
        if o.get("is_error"):
            status = o.get("api_error_status")
            if re.search(r"usage limit|limit reached|rate limit|resets? (at|in)", msg, re.I) and status in (None, 429):
                raise ErroLimite(f"limite da assinatura atingido; retome depois ({msg[:200]})")
            if status in (429, 500, 502, 503, 529) or status is None and "overloaded" in msg.lower():
                raise ErroTemporario(msg[:300])
            raise ErroDefinitivo(f"Claude Code: {msg[:300]}")
        uso = o.get("modelUsage") or {}
        do_modelo = uso.get(self.modelo) or next((v for k, v in uso.items() if v.get("canonicalModel") == self.modelo), None)
        if not do_modelo or not do_modelo.get("outputTokens"):
            raise ErroDefinitivo(f"a resposta não veio do modelo declarado ({self.modelo}); modelos usados: {sorted(uso)}")
        auxiliares = {k: {"tokens_entrada": v.get("inputTokens"), "tokens_saida": v.get("outputTokens")}
                      for k, v in uso.items() if v is not do_modelo}
        return msg, {
            "modelo_devolvido": do_modelo.get("canonicalModel", self.modelo), "modelos_auxiliares": auxiliares,
            "id_resposta": o.get("session_id"), "motivo_parada": o.get("terminal_reason"),
            "tokens_entrada": (do_modelo.get("inputTokens") or 0) + (do_modelo.get("cacheReadInputTokens") or 0)
                              + (do_modelo.get("cacheCreationInputTokens") or 0),
            "tokens_saida": do_modelo.get("outputTokens"), "custo_equivalente_usd": o.get("total_cost_usd"),
            "executavel": self.exe,
        }


CLASSES = {"openai": OpenAIProvedor, "gemini": GeminiProvedor, "anthropic": AnthropicProvedor,
           "claude_code": ClaudeCodeProvedor}


def criar(nome: str, cfg: dict, sistema: str | None = None) -> Provedor:
    return CLASSES[cfg["provedor"]](nome, cfg["modelo"], cfg.get("opcoes"), sistema=sistema)
