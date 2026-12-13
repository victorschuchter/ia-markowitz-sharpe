# Backtest: IA × Markowitz × Ibovespa (R$ 1.000.000, 2021–2026)

Python: `%LOCALAPPDATA%\Programs\Python\Python312\python.exe` (rodar de dentro de `backtest/`).

| Comando | O que faz |
|---|---|
| `python b3_cotahist.py` | Baixa e lê o COTAHIST oficial da B3 (2020–2026) para `data/b3/` |
| `python verificar_b3.py` | Confere os retornos do Yahoo com a B3 e gera a série corrigida + `output/verificacao_b3.xlsx` |
| `python run.py` | Roda todas as carteiras e grava `output/resultados.xlsx`, CSVs e o site `output/site/index.html` |
| `python robustez.py` | Robustez (custos, janela, peso máximo, covariância, sem RJ, 1/N), subperíodos 2021–23 × 2024–26, pós-corte do modelo, descritivas e figuras → `output/robustez.xlsx`, `output/figuras/` |
| `python placebo.py` | 1.000 seleções aleatórias + Markowitz do mesmo tamanho da IA (a escolha da IA é melhor que o acaso?) → `output/placebo.xlsx` |
| `python ../artigo/gerar_artigo.py` | Gera o artigo (ABNT/IMRaD) em `Ias/artigo/` e o mesmo texto no `README.md` do GitHub, lendo todos os números dos resultados (rodar depois dos três acima) |
| `python ai/fixar_mapas.py` | Reconstrói e confere o mapa código anônimo → ticker de cada data a partir dos prompts enviados → `ai/mapas_anonimos.json` (usado pelo backtest e pelo jogo do site) |
| `python ai/make_prompt.py --modo livre\|markowitz [--reveal]` | Gera os prompts de cada data em `ai/prompts/` |
| `python checar_dados.py` | Lista saltos de preço suspeitos em `output/saltos_suspeitos.csv` |
| `python -m pytest test -o python_files="*_test.py"` | Testes (sem visão do futuro, validador, otimizador) |

## Jogo "Você × IA" (site)
O site tem uma seção em que o visitante recebe a tabela anônima de uma data (a mesma do prompt), monta
uma carteira com as regras do validador e compara o trimestre seguinte com o Claude, o Markowitz e o
Ibovespa. Todos compram no fechamento, pagam 0,3% e seguram até o próximo rebalanceamento (conta feita
no navegador, igual para todos). O placar fica só no navegador de cada visitante.

## Regras do backtest (config.py)
- R$ 1.000.000 aplicado em 04/01/2021 (1º pregão de 2021).
- Rebalanceamento no 1º pregão de cada trimestre; decisão com dados até a véspera, execução no fechamento do dia.
- Janela de estimação fixa: **últimos 12 meses** de retornos diários (retorno médio, volatilidade e correlações);
  a 1ª carteira usa jan–dez/2020. Covariância com encolhimento de Ledoit-Wolf; carteira de máximo Sharpe;
  peso máximo 10%; sem venda a descoberto.
- Dados de 2020: Yahoo via yfinance, emendados ao xlsx no pregão de 04/01/2021 (o xlsx não é alterado) e
  conferidos com o COTAHIST 2020. CDI: Banco Central (SGS 12), sem valores de reserva.
- `python fronteira.py` (também chamado pelo `run.py`): gráfico da fronteira eficiente da 1ª carteira.
- Custo de 0,3% sobre o valor negociado; resultados mostrados com e sem custos.
- Universo: ações com preço na janela inteira, negócio em ≥ 90% dos pregões e fechamento nominal (B3) ≥ R$ 1 na véspera
  (sem a composição histórica do Ibovespa).
- Preços: Adj Close do Yahoo, com os dias errados trocados pelo retorno da B3 (`USAR_DADOS_CORRIGIDOS`).

## Verificação Yahoo × B3 (output/verificacao_b3.xlsx)
Compara **retornos diários** (não níveis de preço) do Close do Yahoo com o preço bruto do COTAHIST,
ajustado pelos eventos oficiais da B3 (API de empresas listadas). Classes:
A = confere (mantém); B = salto só no Yahoo (usa B3); C = evento B3 que o Yahoo não ajustou (usa B3 ajustado);
D = ambíguo (não corrige; aba `Pendentes_manual`). Toda correção aplicada está na aba `Correcoes_aplicadas`.

## Coleta automática (ChatGPT, Gemini e Claude)
- **Claude:** usa a sua assinatura pelo Claude Code (sem chave de API e sem custo extra). Cada chamada roda
  numa pasta temporária vazia, sem ferramentas, sem salvar sessão e com o mesmo prompt de sistema das outras
  IAs. O script acha sozinho o Claude Code mais novo (o da extensão do VS Code); para usar outro, defina
  `CLAUDE_CODE_EXE`. Se a cota da assinatura acabar, a coleta para e continua de onde parou ao rodar de novo.
- **Gemini:** chave da API na faixa gratuita (1 chamada por vez; se a cota do dia acabar, retome no dia seguinte).
- **ChatGPT:** chave da API da OpenAI (paga).

1. Crie as chaves em aistudio.google.com (Gemini) e platform.openai.com (ChatGPT) e grave cada uma
   **no Windows**, nunca em arquivo do projeto nem em conversa:
   `setx GEMINI_API_KEY "..."`, `setx OPENAI_API_KEY "..."` (feche e abra o terminal depois).
2. `python ai/coletar.py --listar`: mostra os modelos que cada chave pode usar. Defina o modelo principal
   de ChatGPT e Gemini em `config.IA_MODELOS` (o Claude já vem com `claude-opus-5-5`) e os preços, se quiser
   a estimativa em dólares.
3. `python ai/coletar.py --estimar`: 1 chamada real por IA e modo; mostra tokens, se veio JSON e o custo
   projetado da coleta inteira. Nada é gravado em `ai_decisions/`.
4. `python ai/coletar.py --executar`: coleta tudo (24 datas × 5 repetições × 2 modos por IA), sempre em
   chamadas novas e sem histórico. Pode ser interrompido e retomado. Use `--variantes anon,real` para
   incluir os prompts com nomes reais (H5), o que dobra o custo.
5. `python run.py`: simula as carteiras e atualiza o site.

Cada resposta é gravada exatamente como veio; a resposta bruta (modelo devolvido, horário, tokens,
motivo de parada) fica em `repNN/brutas/`, o histórico em `log_coleta.csv` e o resumo em `info.json`.
Recusas e respostas truncadas não são reenviadas a outro modelo: viram rejeição no backtest.

## Como incluir uma IA manualmente
1. Envie cada prompt de `ai/prompts/<modo>_anon/` ao modelo (temperatura 0), **5 vezes cada**,
   em conversas novas: a mesma IA não dá sempre a mesma resposta, e essa variação é medida (H4).
2. Salve cada resposta JSON como `ai_decisions/<modelo>/<modo>_anon/repNN/AAAA-MM-DD.json`
   (a data está no nome do prompt). Ex.: `ai_decisions/claude/markowitz_anon/rep03/2021-01-04.json`.
   Arquivos soltos direto na pasta do modo contam como uma única repetição (`rep01`).
3. Registre a versão em `ai_decisions/<modelo>/info.json`, por exemplo
   `{"versao": "<id exato do modelo>", "temperatura": 0, "coleta": "dd/mm/aaaa a dd/mm/aaaa"}`.
4. Rode `python run.py`: cada repetição é simulada; o site mostra a repetição mediana com a faixa
   da pior à melhor, e as abas `Variacao_IA`, `Concordancia_IA` e `H4` medem a variação.

Respostas com ativo fora da tabela, peso acima de 10%, soma ≠ 1, duplicatas ou texto fora do JSON são **rejeitadas**
(nunca corrigidas): a carteira anterior é mantida e a rejeição vai para a aba `Rejeicoes_IA`.
A pasta `<modo>_real` (prompts com `--reveal`, tickers reais) serve para medir o viés de antecipação (H5).
