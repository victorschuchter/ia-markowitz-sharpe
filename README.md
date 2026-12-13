# A inteligência artificial monta carteiras de ações melhores?

Carteiras de Markowitz construídas por modelos de linguagem e avaliadas pelo índice de Sharpe no Brasil (2021-2026).
TCC de Ciências Econômicas (UFJF) — Victor Schuchter Almeida; orientador: Prof. Paulo C. Coimbra.

Backtest fora da amostra com R$ 1 milhão aplicado em 04/01/2021, rebalanceamento trimestral, janela de 12 meses,
peso máximo de 10% e custo de 0,3%. Compara quatro carteiras: **IA livre** (a IA escolhe ações e pesos),
**IA + Markowitz** (a IA escolhe as ações, o código calcula os pesos de Sharpe máximo), **Markowitz sem IA** e
**Ibovespa**. As IAs recebem só estatísticas passadas com códigos anônimos; cada pedido é repetido 5 vezes, toda
resposta passa por um validador e os prompts com nomes reais medem o viés de antecipação.

## Estrutura

| Pasta | Conteúdo |
|---|---|
| `backtest/` | Código Python do backtest, verificação dos dados com a B3, coleta das IAs, robustez, placebo e site. Detalhes em [`backtest/LEIA-ME.md`](backtest/LEIA-ME.md) |
| `backtest/ai/prompts/` | Prompts enviados às IAs (anônimos e com nomes reais) |
| `backtest/ai_decisions/` | Respostas das IAs exatamente como vieram, com as respostas brutas e o log da coleta |
| `backtest/output/` | Resultados (`resultados.xlsx`, `robustez.xlsx`, `placebo.xlsx`), figuras e o site (`output/site/index.html`) |
| `artigo/` | Rascunho do artigo (ABNT/IMRaD) e o script que o gera a partir dos resultados |
| `Precos_Yahoo_2021_2026.xlsx` | Preços de fechamento do Yahoo Finance usados como base |

## Como reproduzir

Python 3.12. Dentro de `backtest/`:

```
pip install -r requirements.txt
python b3_cotahist.py        # baixa o COTAHIST da B3 (não versionado: ~475 MB)
python verificar_b3.py       # confere o Yahoo com a B3 e gera a série corrigida
python run.py                # backtest, testes de Ledoit-Wolf, H4, H5 e site
python robustez.py           # robustez, subperíodos e pós-corte
python placebo.py            # 1.000 seleções aleatórias + Markowitz
python ../artigo/gerar_artigo.py
python -m pytest test -o python_files="*_test.py"
```

Os caches em `backtest/data/` (preços corrigidos, 2020 do yfinance, CDI do Banco Central) estão no repositório,
então `run.py` roda sem baixar nada. As respostas das IAs estão gravadas; refazer a coleta (`ai/coletar.py`) é
opcional e exige as chaves de API como variáveis de ambiente.
