"""Parâmetros do backtest. Definidos antes de rodar (não ajustar depois de ver resultados)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
XLSX = ROOT.parent / "Precos_Yahoo_2021_2026.xlsx"
DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "output"
AI_DECISIONS_DIR = ROOT / "ai_decisions"

CAPITAL_INICIAL = 1_000_000.0

# Janela de estimação: últimos 12 meses de calendário antes da decisão.
# O xlsx começa em 04/01/2021; os preços de 2020 vêm do yfinance (load_data)
# e servem só de histórico para a primeira carteira.
JANELA_MESES = 12
INICIO_DADOS = "2020-01-01"
INICIO_BACKTEST = "2021-01-04"   # R$ 1.000.000 aplicado no 1º pregão de 2021

REBALANCE_FREQ = "QS"        # início de cada trimestre (1º pregão de jan/abr/jul/out)
PESO_MAX = 0.10              # peso máximo por ação
CUSTO_TRANSACAO = 0.003      # 0,3% sobre o valor negociado (giro)
COVARIANCIA = "ledoit_wolf"  # "ledoit_wolf" (principal) ou "amostral" (só no teste de robustez)
LOTE = 1                    # 1 = fracionário; 100 = lote padrão

# Taxa livre de risco: CDI diário do Banco Central (SGS série 12), ver load_data.cdi_diario().

# Universo: liquidez medida só na janela até a data.
LIQUIDEZ_MIN = 0.90          # fração mínima de pregões com preço novo na janela
PRECO_MIN = 1.0              # exclui ações abaixo de R$ 1 na véspera (penny stocks)

# Usa a série corrigida com o COTAHIST da B3 (gerada por verificar_b3.py)
USAR_DADOS_CORRIGIDOS = True
INCLUIR_RECUPERACAO_JUDICIAL = True
RECUPERACAO_JUDICIAL = {
    "AALR3", "AERI3", "AGXY3", "AMBP3", "BOBR4", "BRKM3", "BRKM5", "HOOT4",
    "JFEN3", "LUPA3", "OIBR3", "OIBR4", "OSXB3", "PMAM3", "RPMG3", "RSID3",
}

# Regras para as IAs (iguais para todos os modelos)
IA_MIN_ACOES = 10            # com teto de 10%, precisa de pelo menos 10 ações
IA_MAX_ACOES = 30
IA_TOL_SOMA = 0.01           # IA livre: soma dos pesos deve estar em 1 ± 1%
IA_REPETICOES = 5            # respostas esperadas por modelo, modo e data (pastas rep01..rep05)

# Modelos usados na coleta automática (ai/coletar.py). Mesmo nível em todos: o modelo principal
# de cada empresa. "modelo": None = ainda não escolhido (rode `python ai/coletar.py --listar`).
# Preços em US$ por milhão de tokens (entrada, saída), só para a estimativa de custo.
#   claude: pela assinatura do usuário via Claude Code ("claude_code"); para usar a API paga,
#           troque o provedor para "anthropic" e o preço para (4.00, 20.00).
#   gemini: API na faixa gratuita (1 chamada por vez para respeitar os limites).
IA_MODELOS = {
    "chatgpt": {"provedor": "openai", "modelo": None, "opcoes": {"temperatura": 0}, "preco": None, "paralelo": 3},
    "gemini": {"provedor": "gemini", "modelo": None, "opcoes": {"temperatura": 0}, "preco": (0.0, 0.0), "paralelo": 1},
    "claude": {"provedor": "claude_code", "modelo": "claude-opus-5-5", "opcoes": {"effort": "medium"},
               "preco": None, "paralelo": 2},
}
IA_PARALELO = 3              # padrão de chamadas simultâneas por IA
# Mesmo prompt de sistema para as três IAs (o Claude Code exige um; os outros recebem o mesmo).
IA_SYSTEM_PROMPT = "Você é um assistente. Responda somente com o JSON pedido, seguindo as regras do usuário."

# Data de corte do conhecimento de cada modelo (H5: datas depois dela não podem estar no treino).
# Conferir na documentação oficial de cada empresa antes de citar no artigo.
IA_CORTE = {"claude": "2026-06-30"}

SEED = 42
