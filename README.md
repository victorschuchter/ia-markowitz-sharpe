> **Etapa 3 – Resultados, robustez e rascunho do artigo (estrutura IMRaD, normas ABNT).**
> Versão para impressão (A4, Times New Roman 12, espaçamento 1,5, margens 3/2 cm):
> [`artigo/Artigo_Etapa3_IA_Markowitz_Sharpe.docx`](artigo/Artigo_Etapa3_IA_Markowitz_Sharpe.docx).
> Este texto e o .docx são gerados juntos por [`artigo/gerar_artigo.py`](artigo/gerar_artigo.py), com todos os
> números lidos dos arquivos de resultados. Os resultados também estão no notebook
> [`notebook/analise_resultados.ipynb`](notebook/analise_resultados.ipynb). A estrutura do repositório, os dados e como
> reproduzir estão no fim desta página.

<p align="center"><b>A INTELIGÊNCIA ARTIFICIAL MONTA CARTEIRAS DE AÇÕES MELHORES? CARTEIRAS DE MARKOWITZ CONSTRUÍDAS POR MODELOS DE LINGUAGEM E AVALIADAS PELO ÍNDICE DE SHARPE NO BRASIL (2021-2026)</b></p>

<p align="center"><i>Does artificial intelligence build better stock portfolios? Markowitz portfolios built by large language models and evaluated by the Sharpe ratio in Brazil (2021-2026)</i></p>

<p align="right">Victor Schuchter Almeida¹</p>

<p align="right">Orientador: Prof. Paulo C. Coimbra²</p>

## RESUMO

Este artigo avalia se carteiras de ações montadas por modelos de linguagem de grande porte (LLMs) têm índice de Sharpe maior do que a carteira de Markowitz sem inteligência artificial (IA) e do que o Ibovespa no Brasil, de janeiro de 2021 a novembro de 2026, e se um eventual ganho vem da escolha das ações ou da definição dos pesos. Em um backtest fora da amostra com R$ 1 milhão, rebalanceamento trimestral, janela de 12 meses e custo de 0,3%, o modelo Claude recebeu, em cada data, apenas estatísticas passadas de ações com códigos anônimos e montou carteiras de duas formas: escolhendo ações e pesos (IA livre) ou só as ações, com pesos de Sharpe máximo (IA + Markowitz); cada prompt foi repetido cinco vezes. Depois dos custos, o Sharpe anual foi de 0,19 no Markowitz sem IA, 0,24 na IA livre, 0,17 na IA + Markowitz e -0,12 no Ibovespa, mas nenhuma diferença é estatisticamente significativa pelo teste de Ledoit e Wolf (menor p-valor: 0,161). A IA não acrescentou desempenho ao método, não produziu respostas inválidas e variou pouco entre repetições. Com os nomes reais das empresas, a IA + Markowitz melhorou, um indício de viés de antecipação. Os testes de robustez mostram que a vantagem das carteiras otimizadas sobre o Ibovespa depende da janela de 12 meses e se concentra em 2021-2023, enquanto a conclusão de que a IA não melhora a otimização se mantém em todos os cenários.

Palavras-chave: modelos de linguagem; Markowitz; índice de Sharpe; seleção de carteiras; viés de antecipação.

## ABSTRACT

This article evaluates whether stock portfolios built by large language models (LLMs) achieve a higher Sharpe ratio than a Markowitz portfolio without artificial intelligence (AI) and than the Ibovespa in Brazil, from January 2021 to November 2026, and whether any gain comes from stock selection or from weighting. In an out-of-sample backtest with BRL 1 million, quarterly rebalancing, a 12-month window and a 0.3% cost, the Claude model received, at each date, only past statistics of stocks with anonymous codes and built portfolios in two ways: choosing stocks and weights (AI only) or stocks only, with maximum-Sharpe weights (AI + Markowitz); each prompt was repeated five times. After costs, the annual Sharpe ratio was 0.19 for Markowitz without AI, 0.24 for AI only, 0.17 for AI + Markowitz and -0.12 for the Ibovespa, but no difference is statistically significant under the Ledoit-Wolf test. The AI added no performance to the method, produced no invalid answers and varied little across repetitions. With real company names, AI + Markowitz improved, which suggests look-ahead bias. Robustness checks show that the advantage of optimized portfolios over the Ibovespa depends on the 12-month window and is concentrated in 2021-2023, while the finding that the AI does not improve the optimization holds in every scenario.

Keywords: large language models; Markowitz; Sharpe ratio; portfolio selection; look-ahead bias.

## 1 INTRODUÇÃO

Ferramentas de inteligência artificial baseadas em modelos de linguagem, como ChatGPT, Gemini e Claude, já são usadas por muitos investidores para pedir sugestões de carteiras de ações, mas as respostas costumam vir sem medida de risco e sem comparação com o índice da bolsa. Desde Markowitz (1952), sabe-se que montar uma carteira não é só escolher boas empresas, porque o risco depende de como as ações se movem juntas. Se um modelo de linguagem é capaz de montar uma carteira melhor do que um procedimento quantitativo simples, a pergunta deixa de ser curiosidade e passa a ter consequência prática para o investidor comum.

A pergunta de pesquisa é: entre 2021 e 2026, carteiras de ações montadas por modelos de linguagem seguindo Markowitz têm índice de Sharpe maior do que a mesma otimização feita sem IA e do que o Ibovespa, depois dos custos de transação? E, se tiverem, o ganho vem da otimização ou do julgamento da IA? Os estudos que testaram o ChatGPT na escolha de ações e carteiras (PELSTER; VAL, 2024; KO; LEE, 2024; ROMANKO; NARAYAN; KWON, 2023) usam dados dos Estados Unidos e, em geral, não separam esses dois efeitos. Além disso, um modelo de linguagem pode “lembrar” o que aconteceu no mercado, porque esses dados estavam no seu treino (GLASSERMAN; LIN, 2023).

O trabalho contribui em três pontos. Primeiro, leva a comparação para o mercado brasileiro, com dados de preço conferidos com os arquivos oficiais da B3. Segundo, separa o julgamento da IA da otimização ao comparar três carteiras construídas com o mesmo universo, as mesmas restrições e os mesmos custos: a IA livre, que escolhe ações e pesos; a IA + Markowitz, em que a IA escolhe as ações e o código calcula os pesos; e o Markowitz sem IA. Terceiro, trata as limitações conhecidas dos modelos de linguagem como objeto de medida: as alucinações são barradas por um validador e contadas, a variação entre respostas é medida com cinco repetições de cada pedido e o viés de antecipação é testado pela comparação entre prompts com códigos anônimos e com os nomes reais das ações.

Nesta versão, os resultados de IA são os do modelo Claude; a coleta do ChatGPT e do Gemini usa o mesmo procedimento e será incorporada na versão final. Além desta introdução, a seção 2 apresenta o referencial teórico e as hipóteses; a seção 3, os métodos; a seção 4, os resultados, incluindo os testes de robustez e a validação fora da amostra; a seção 5 discute os resultados à luz da literatura; e a seção 6 traz as considerações finais. A declaração de uso de IA generativa vem antes das referências.

## 2 REFERENCIAL TEÓRICO E HIPÓTESES

### 2.1 A TEORIA DE CARTEIRAS DE MARKOWITZ E O ERRO DE ESTIMAÇÃO

Markowitz (1952) mostra que, quando se juntam ativos com correlação menor do que um, o risco da carteira fica menor do que a média ponderada dos riscos individuais. Para cada nível de retorno esperado existe uma combinação de pesos com o menor risco possível, e o conjunto dessas combinações forma a fronteira eficiente. Com um ativo livre de risco, a melhor carteira de ações é a tangente, que maximiza o índice de Sharpe.

A teoria depende, porém, de retornos esperados e covariâncias que não são conhecidos. Michaud (1989) chama a otimização de “maximizadora de erros”, porque ela tende a colocar peso demais nas ações cujo retorno foi superestimado. DeMiguel, Garlappi e Uppal (2009) mostram que, com as janelas usuais, a carteira ingênua de pesos iguais (1/N) raramente perde para as versões otimizadas fora da amostra. Uma resposta ao problema é estimar a matriz de covariâncias com encolhimento: Ledoit e Wolf (2004) combinam a matriz amostral com um alvo estruturado e obtêm uma estimativa bem condicionada mesmo quando o número de ações é próximo do número de observações, como acontece aqui. Navas e Bentes (2021) mostram que o desempenho de carteiras otimizadas muda bastante conforme o modelo e o período.

No Brasil, Zanini e Figueiredo (2005) aplicam Markowitz às ações de 1995 a 2000 e não encontram carteiras que superem o Ibovespa de forma consistente. Rotela Junior, Pamplona e Salomon (2014) aplicam a carteira de Sharpe máximo às ações do Ibovespa, e Hanaoka, Cardoso e Paiva (2016) mostram que custos de transação e limites de cardinalidade alteram a carteira ótima, o que justifica avaliar o desempenho já com custos.

### 2.2 O ÍNDICE DE SHARPE E SUA INFERÊNCIA

Sharpe (1966, 1994) propõe medir o retorno acima da taxa livre de risco por unidade de risco total. O índice é a própria função objetivo da carteira tangente, de modo que a mesma medida serve para montar a carteira e para avaliá-la. Como estimativa, o índice tem erro: Lo (2002) mostra que sua precisão depende do tamanho da amostra e da dependência temporal dos retornos. Para comparar dois índices, Ledoit e Wolf (2008) propõem um teste robusto a caudas pesadas e autocorrelação, baseado num estimador de covariância do tipo de Newey e West (1987). Quando muitas carteiras são comparadas, Bailey e López de Prado (2014) alertam que o maior Sharpe observado tende a ser inflado pela própria seleção.

### 2.3 MODELOS DE LINGUAGEM NA SELEÇÃO DE AÇÕES E CARTEIRAS

Lopez-Lira e Tang (2023) encontram relação entre as avaliações do ChatGPT sobre manchetes e os retornos seguintes das ações. Pelster e Val (2024) avaliam se as recomendações do ChatGPT ajudam a escolher ações, e Ko e Lee (2024) analisam a diversificação das carteiras que ele sugere. O estudo mais próximo é o de Romanko, Narayan e Kwon (2023): o ChatGPT seleciona ações do S&P 500 e modelos de otimização definem os pesos; a seleção da IA funciona melhor quando combinada com a otimização quantitativa. Glasserman e Lin (2023) mostram que parte da capacidade de previsão de modelos como o GPT pode vir da memória do treino e propõem esconder os nomes das empresas para medir esse viés de antecipação. Não foi encontrado, na SciELO, estudo que use modelos de linguagem para montar carteiras no mercado brasileiro.

### 2.4 HIPÓTESES

A partir da literatura, o trabalho testa cinco hipóteses, todas avaliadas com custos de transação:

- H1: a carteira de Markowitz sem IA não supera o Ibovespa em índice de Sharpe (MICHAUD, 1989; ZANINI; FIGUEIREDO, 2005).
- H2: a escolha das ações pela IA não aumenta o Sharpe da otimização de Markowitz (IA + Markowitz igual ao Markowitz sem IA), apesar dos ganhos encontrados por Romanko, Narayan e Kwon (2023) nos Estados Unidos.
- H3: a IA livre tem Sharpe menor do que a IA + Markowitz, porque a definição dos pesos é a parte em que os modelos se saem pior (ROMANKO; NARAYAN; KWON, 2023).
- H4: a IA livre varia mais entre repetições do mesmo pedido do que a IA + Markowitz.
- H5: os resultados da IA pioram quando os nomes das empresas são escondidos e depois da data de corte do treino do modelo, o que indicaria viés de antecipação (GLASSERMAN; LIN, 2023).

## 3 MÉTODOS

A pesquisa é quantitativa e usa um backtest. A variável independente é a forma de montar a carteira, a variável dependente é o índice de Sharpe fora da amostra e as variáveis de controle (universo, período, rebalanceamento, restrições de peso e custos) são as mesmas para todas as carteiras. Os parâmetros principais foram fixados antes de qualquer resultado e registrados no código; os testes de robustez apenas medem a sensibilidade a eles.

### 3.1 DADOS E VERIFICAÇÃO

Os preços diários ajustados por proventos vêm do Yahoo Finance e o histórico de 2020, usado só para estimar a primeira carteira, foi baixado da mesma fonte. Os dados foram conferidos com os arquivos oficiais de cotações históricas da B3 (COTAHIST) de 2020 a 2026 e com os eventos corporativos divulgados pela B3. A comparação foi feita em retornos diários, e não em níveis de preço: para as 256 ações conferidas, a correlação mediana entre os retornos do Yahoo e os da B3 é 0,995. Os 469 dias com diferença relevante foram classificados em quatro classes (Tabela 1). Nos 72 dias em que o erro estava no Yahoo, o retorno foi substituído pelo da B3; os 138 casos ambíguos não foram corrigidos e ficam registrados para decisão manual. A taxa livre de risco é o CDI diário do Banco Central (série 12 do SGS), e o Ibovespa vem do Yahoo Finance.

**Tabela 1 – Verificação dos retornos diários do Yahoo Finance com a B3**

| Classe | Situação | Dias | Tratamento |
|:---|:---|---:|:---|
| A | Confere com a B3 | 259 | mantido |
| B | Salto só no Yahoo | 69 | retorno da B3 |
| C | Evento da B3 não ajustado pelo Yahoo | 3 | retorno da B3 ajustado |
| D | Ambíguo | 138 | não corrigido |

<sub>Fonte: elaborado pelo autor com dados do Yahoo Finance e do COTAHIST (B3), 2020 a 2026.</sub>

### 3.2 UNIVERSO DE AÇÕES

O ponto de partida são as ações à vista da B3 negociadas em pelo menos 90% dos pregões de 2021 a 2026 (Apêndice A). Em cada data de rebalanceamento, o universo investível usa só a janela de 12 meses anterior: a ação precisa ter preço em toda a janela, negócios em pelo menos 90% dos pregões e fechamento nominal de pelo menos R$ 1,00 na véspera. As empresas em recuperação judicial permanecem no universo principal e são excluídas num teste de robustez. O pré-artigo previa limitar o universo às ações do Ibovespa em cada data; como a composição histórica do índice não estava disponível de forma reproduzível, esse filtro não foi aplicado, o que é discutido como limitação na seção 5.

### 3.3 DESENHO DO BACKTEST E VALIDAÇÃO FORA DA AMOSTRA

O capital inicial de R$ 1.000.000 é aplicado em 4 de janeiro de 2021 e as carteiras são rebalanceadas no primeiro pregão de cada trimestre, num total de 24 datas até outubro de 2026, com avaliação até 27/11/2026 (1.471 pregões). Em cada data t, a decisão usa apenas preços até t-1 e é executada no fechamento de t, de modo que todo o desempenho é medido fora da amostra (walk-forward); testes automatizados verificam que nenhuma estratégia recebe preços futuros. A janela de estimação é fixa, com os últimos 12 meses de retornos diários; a primeira carteira usa janeiro a dezembro de 2020. Frações de ações são permitidas e o caixa residual rende o CDI.

Além do caráter walk-forward do backtest inteiro, a validação fora da amostra tem duas partes. A amostra foi dividida em 2021–2023 (desenvolvimento) e 2024–2026 (confirmação), e as métricas e testes foram recalculados em cada trecho. Para o viés de antecipação, as datas foram separadas antes e depois da data de corte do conhecimento do modelo (Claude: 30/06/2026); depois dessa data, o modelo não pode ter visto os preços no treino.

### 3.4 OTIMIZAÇÃO DE MARKOWITZ

Nas carteiras IA + Markowitz e Markowitz sem IA, os pesos maximizam o índice de Sharpe esperado:

<p align="center">max (wᵀμ − r_f) / √(wᵀΣw)   sujeito a   Σᵢ wᵢ = 1  e  0 ≤ wᵢ ≤ w_max &nbsp;&nbsp;&nbsp; (1)</p>

em que w é o vetor de pesos, μ o vetor de retornos médios diários na janela, Σ a matriz de covariâncias, r_f o CDI médio diário na janela e w_max = 10%. A covariância é estimada com o encolhimento de Ledoit e Wolf (2004) em direção à identidade escalada, porque o número de ações do universo é da ordem do número de retornos da janela e a matriz amostral fica mal condicionada; a matriz amostral prevista no pré-artigo é usada num teste de robustez. O problema é resolvido por programação quadrática sequencial (SLSQP) com cinco pontos de partida e semente fixa. A Figura 1 mostra a fronteira eficiente da primeira carteira.

**Figura 1 – Fronteira eficiente e carteira de Sharpe máximo na primeira data (04/01/2021)**

<p align="center"><img src="backtest/output/fronteira_2021-01-04.png" alt="Figura 1: Fronteira eficiente e carteira de Sharpe máximo na primeira data (04/01/2021)" width="750"></p>

<sub>Fonte: elaborado pelo autor com dados do Yahoo Finance, da B3 e do Banco Central (2020).</sub>

### 3.5 CARTEIRAS MONTADAS PELA IA

Em cada data, o modelo recebe uma tabela com as ações do universo identificadas por códigos anônimos (A001, A002, ...) e, para cada uma, retorno anual, volatilidade, índice de Sharpe, queda máxima, retornos de 20 e 60 pregões e beta em relação à média das ações, todos calculados na mesma janela de 12 meses. As datas também são relativas (“dia D”), e o prompt pede que o modelo use apenas os dados fornecidos. Na IA livre, o modelo escolhe de 10 a 30 ações e os pesos, com o mesmo teto de 10%; na IA + Markowitz, escolhe só as ações, e os pesos saem da equação (1). O Apêndice B traz um exemplo.

A coleta foi automática. O modelo claude-opus-5-5 foi chamado pelo Claude Code em modo não interativo, sem ferramentas, sem histórico entre chamadas e numa pasta vazia, com esforço de raciocínio “medium”; o modelo devolvido em todas as respostas foi registrado (claude-opus-5-5). A resposta é exigida num formato JSON estrito. Cada prompt foi enviado 5 vezes em chamadas independentes, em 480 chamadas entre 12/12/2026 e 12/12/2026. Toda resposta passa por um validador que a rejeita, sem corrigi-la, se tiver ativo fora da tabela (alucinação), peso acima do teto, soma diferente de um, duplicatas, número de ações fora dos limites ou texto fora do JSON; nesse caso, a regra fixada antes da coleta é manter a carteira anterior. As respostas brutas, os prompts e o modelo devolvido ficam arquivados.

Para o viés de antecipação, os mesmos prompts foram enviados também com os códigos reais das ações (por exemplo, PETR4), com as mesmas estatísticas. Se o modelo se sai melhor quando conhece os nomes, parte do resultado pode vir da memória do que aconteceu depois de cada data, e não da análise dos dados fornecidos. A carteira anonimizada é o resultado principal; a versão com nomes reais serve só de controle.

### 3.6 ÍNDICE DE SHARPE, CUSTOS E TESTES

O índice de Sharpe de cada carteira usa os retornos diários fora da amostra:

<p align="center">IS = média(R_p − R_f) / desvio-padrão(R_p − R_f) × √252 &nbsp;&nbsp;&nbsp; (2)</p>

em que R_p é o retorno diário da carteira e R_f o CDI do dia; a anualização por √252 supõe retornos independentes (LO, 2002). O CDI entra apenas como taxa livre de risco, e não como alternativa de investimento. O custo de transação é de 0,3% sobre o valor negociado em cada rebalanceamento, incluindo a primeira compra, seguindo a referência de Hanaoka, Cardoso e Paiva (2016); os resultados são mostrados com e sem custos. As diferenças de Sharpe são testadas pelo método de Ledoit e Wolf (2008), com erro-padrão HAC de Newey e West (1987), núcleo de Bartlett e defasagem de ⌊4(T/100)^(2/9)⌋. Para as IAs, cada uma das cinco repetições é uma carteira; as tabelas mostram a repetição mediana pelo Sharpe e a faixa entre a pior e a melhor. A variação entre repetições (H4) é medida pelo desvio-padrão do Sharpe e pelo índice de Jaccard médio entre pares de repetições na mesma data (ações em comum divididas pelas ações escolhidas por pelo menos uma).

### 3.7 TESTES DE ROBUSTEZ

Cada teste de robustez muda um único parâmetro e mantém os demais: custo de transação (0%, 0,3%, 0,5% e 1%); janela de estimação (3, 6 e 12 meses, limitada pelos dados disponíveis desde janeiro de 2020); peso máximo por ação (5%, 10% e 20%); estimador da covariância (Ledoit-Wolf e amostral); e exclusão das empresas em recuperação judicial. Também é incluída a carteira ingênua 1/N, com pesos iguais em todas as ações do universo (DEMIGUEL; GARLAPPI; UPPAL, 2009), que não depende de nenhuma estimativa. Como as respostas das IAs foram dadas para o universo e o teto da especificação principal, as mudanças de janela e de universo não se aplicam a elas, e a IA livre não é refeita com outro teto.

Para saber se a escolha de ações da IA é melhor do que o acaso, foi feito um teste placebo. Em cada data, sorteiam-se do universo tantas ações quantas a IA + Markowitz escolheu naquela data, e os pesos são calculados pelo mesmo otimizador, com o mesmo teto e o mesmo custo. O procedimento é repetido 1.000 vezes com semente fixa, e o p-valor empírico é a fração de sorteios com Sharpe igual ou maior que o da carteira da IA. Como a única diferença entre a IA + Markowitz e os sorteios é a regra de escolha das ações, o teste isola o valor do julgamento do modelo.

### 3.8 REPRODUTIBILIDADE

Todo o trabalho está em código Python (Apêndice C), com semente fixa e testes automatizados da ausência de dados futuros, do validador, do otimizador e da coleta. As respostas das IAs ficam gravadas como vieram, e este documento é gerado a partir dos arquivos de resultados, sem números digitados à mão.

## 4 RESULTADOS

### 4.1 ESTATÍSTICAS DESCRITIVAS

O universo de ações conferido tem, nas 255 ações que entraram em pelo menos uma data, retorno anual mediano de 7,8% e volatilidade mediana de 42,2%, com grande dispersão (5% das ações abaixo de -33,5% ao ano e 5% acima de 31,1%). A curtose em excesso mediana de 7,9 confirma retornos de caudas pesadas, o que justifica o teste de Ledoit e Wolf (2008) em vez de um teste que suponha normalidade. A Tabela 2 resume os retornos diários das carteiras com custos.

**Tabela 2 – Estatísticas descritivas dos retornos diários das carteiras (com custos, 2021-2026)**

| Carteira | Média (%) | Desvio (%) | Assimetria | Curtose | Mín. (%) | Máx. (%) | Acumulado (%) |
|:---|---:|---:|---:|---:|---:|---:|---:|
| Markowitz sem IA | 0,057 | 1,17 | -1,22 | 14,0 | -13,8 | 4,9 | 108,0 |
| 1/N (pesos iguais) | 0,024 | 1,41 | -2,71 | 44,2 | -22,5 | 7,0 | 21,7 |
| Ibovespa | 0,034 | 1,21 | -0,89 | 13,7 | -13,9 | 7,7 | 48,9 |
| Claude – IA livre | 0,060 | 1,08 | -0,86 | 8,0 | -10,9 | 5,4 | 120,2 |
| Claude – IA + Markowitz | 0,055 | 1,13 | -1,06 | 11,1 | -12,6 | 4,8 | 104,4 |

<sub>Nota: curtose em excesso (normal = 0). Para as IAs, repetição mediana pelo Sharpe.</sub>

<sub>Fonte: elaborado pelo autor.</sub>

### 4.2 DESEMPENHO DAS CARTEIRAS

**Tabela 3 – Desempenho das carteiras com custos de transação (04/01/2021 a 27/11/2026)**

| Carteira | Final (R$ mi) | Retorno a.a. (%) | Vol. a.a. (%) | Sharpe | Faixa das repetições | Queda máx. (%) | Giro médio |
|:---|---:|---:|---:|---:|---:|---:|---:|
| Markowitz sem IA | R$ 2,08 | 13,4 | 18,5 | 0,19 | – | -28,2 | 96% |
| 1/N (pesos iguais) | R$ 1,22 | 3,4 | 22,4 | -0,22 | – | -37,8 | – |
| Claude – IA livre | R$ 2,20 | 14,5 | 17,2 | 0,24 | 0,19 a 0,26 | -19,2 | 108% |
| Claude – IA + Markowitz | R$ 2,04 | 13,0 | 18,0 | 0,17 | 0,16 a 0,22 | -25,8 | 105% |
| Ibovespa | R$ 1,49 | 7,1 | 19,2 | -0,12 | – | -26,5 | – |

<sub>Nota: IAs: mediana das cinco repetições; faixa = pior e melhor repetição. Giro = valor negociado sobre o patrimônio em cada rebalanceamento, sem a compra inicial.</sub>

<sub>Fonte: elaborado pelo autor.</sub>

Depois dos custos, R$ 1 milhão aplicado em janeiro de 2021 chegou a R$ 2,08 milhões no Markowitz sem IA, a R$ 2,20 milhões na IA livre (mediana das repetições), a R$ 2,04 milhões na IA + Markowitz e a R$ 1,49 milhões no Ibovespa (Tabela 3). As carteiras otimizadas e as de IA ficaram à frente do índice, com Sharpe entre 0,17 e 0,24, contra -0,12 do Ibovespa, cujo retorno ficou abaixo do CDI. A IA livre teve o maior Sharpe mediano, com volatilidade (17,2%) e queda máxima (-19,2%) menores que as do Markowitz sem IA (18,5% e -28,2%). A carteira 1/N, que não usa nenhuma estimativa, teve Sharpe de -0,22. A Figura 2 mostra a evolução do patrimônio e das quedas.

**Figura 2 – Patrimônio e queda desde o pico das carteiras (com custos)**

<p align="center"><img src="backtest/output/figuras/patrimonio_drawdown.png" alt="Figura 2: Patrimônio e queda desde o pico das carteiras (com custos)" width="800"></p>

<sub>Fonte: elaborado pelo autor.</sub>

### 4.3 TESTES DAS HIPÓTESES H1 A H3

**Tabela 4 – Testes de Ledoit e Wolf (2008) para a diferença de Sharpe anual (com custos)**

| Hipótese | Comparação | Diferença de Sharpe | p-valor | Repetições com p < 0,05 |
|:---|:---|---:|---:|:---|
| H1 | Markowitz sem IA × Ibovespa | +0,30 | 0,306 | – |
| – | Claude – IA livre × Ibovespa | +0,36 | 0,161 | 0 de 5 |
| H2 | Claude – IA + Markowitz × Markowitz sem IA | -0,02 | 0,897 | 0 de 5 |
| – | Claude – IA livre × Markowitz sem IA | +0,06 | 0,777 | 0 de 5 |
| H3 | Claude – IA livre × Claude – IA + Markowitz | +0,07 | 0,656 | 0 de 25 pares |

<sub>Nota: IAs: repetição mediana; a última coluna aplica o teste a cada repetição (H3: a cada par).</sub>

<sub>Fonte: elaborado pelo autor.</sub>

A diferença de Sharpe entre o Markowitz sem IA e o Ibovespa é de +0,30 ao ano, com p-valor de 0,306 (Tabela 4). A diferença não é significativa, de modo que H1 não é rejeitada: apesar da vantagem numérica, não há evidência estatística de que a otimização supere o índice. Para H2, a IA + Markowitz tem Sharpe -0,02 em relação ao Markowitz sem IA (p = 0,897), e 0 das 5 repetições são significativas; H2 não é rejeitada: a escolha das ações pelo modelo não acrescentou Sharpe à otimização. Para H3, a diferença entre a IA livre e a IA + Markowitz é de +0,07 (p = 0,656): o sinal é o oposto do esperado, com a IA livre à frente, mas a diferença não é significativa, e H3 não encontra apoio.

Um limite comum a esses testes é o poder estatístico. Com 1.471 pregões, cerca de 5,8 anos, o erro-padrão aproximado de um Sharpe anual perto de 0,19 é de 0,42 (LO, 2002); diferenças da ordem de 0,1 a 0,3 entre carteiras de ações muito correlacionadas dificilmente seriam detectadas em tão pouco tempo. A ausência de significância deve ser lida como falta de evidência de diferença, e não como prova de igualdade.

**Tabela 5 – Posição das carteiras na distribuição de 1.000 seleções aleatórias + Markowitz**

| Carteira | Sharpe | Percentil nos sorteios | p-valor empírico |
|:---|---:|---:|---:|
| Markowitz sem IA | 0,19 | 84% | 0,162 |
| Claude – IA + Markowitz | 0,17 | 81% | 0,187 |
| Claude – IA + Markowitz (nomes reais) | 0,26 | 93% | 0,074 |

<sub>Nota: sorteios: média -0,01, mediana 0,00, de -0,31 (p5) a 0,31 (p95). IAs: mediana das cinco repetições.</sub>

<sub>Fonte: elaborado pelo autor.</sub>

O teste placebo reforça a leitura de H2 (Tabela 5 e Figura 3). O Sharpe de 1.000 carteiras com ações sorteadas e pesos de Markowitz teve mediana de 0,00, com 90% dos casos entre -0,31 e 0,31. A IA + Markowitz com códigos anônimos ficou no percentil 81 dessa distribuição, com p empírico de 0,187 (repetições entre os percentis 80 e 88): a escolha do modelo superou a maioria das seleções ao acaso, mas não a ponto de ser estatisticamente distinta delas ao nível de 5%. O Markowitz sem IA, que otimiza sobre todo o universo, ficou numa posição parecida (percentil 84), o que sugere que a IA reproduz, com 20 a 28 ações, o que o otimizador já obtém sozinho. Com os nomes reais, a mesma carteira sobe para o percentil 93, o que reforça a interpretação de viés de antecipação discutida em H5.

**Figura 3 – Distribuição do Sharpe de seleções aleatórias com pesos de Markowitz (com custos)**

<p align="center"><img src="backtest/output/figuras/placebo.png" alt="Figura 3: Distribuição do Sharpe de seleções aleatórias com pesos de Markowitz (com custos)" width="750"></p>

<sub>Fonte: elaborado pelo autor.</sub>

### 4.4 VARIAÇÃO ENTRE REPETIÇÕES (H4)

**Tabela 6 – Variação entre as cinco repetições de cada carteira de IA (com custos)**

| Carteira | Rep. | Sharpe mediano | Faixa | Desvio do Sharpe | Jaccard médio | Sobreposição de pesos | Rejeições |
|:---|---:|---:|---:|---:|---:|---:|---:|
| Claude – IA livre | 5 | 0,24 | 0,19 a 0,26 | 0,030 | 90% | 94% | 0 |
| Claude – IA livre (nomes reais) | 5 | 0,25 | 0,23 a 0,27 | 0,018 | 85% | 91% | 0 |
| Claude – IA + Markowitz | 5 | 0,17 | 0,16 a 0,22 | 0,023 | 88% | 94% | 0 |
| Claude – IA + Markowitz (nomes reais) | 5 | 0,26 | 0,19 a 0,30 | 0,039 | 87% | 93% | 0 |

<sub>Fonte: elaborado pelo autor.</sub>

Nas carteiras com códigos anônimos, o desvio-padrão do Sharpe entre repetições foi de 0,030 na IA livre e 0,023 na IA + Markowitz, e o Jaccard médio foi de 90% e 88% (Tabela 6). A IA livre não variou mais do que a IA + Markowitz nos dois critérios ao mesmo tempo, e H4 não é sustentada. Em termos absolutos, a variação é pequena: em média, cerca de 89% das ações escolhidas se repetem entre duas chamadas independentes com o mesmo prompt. Das 480 respostas, 0 foram rejeitadas pelo validador; nenhuma trouxe ativo inexistente na tabela, o que indica que, com saída estruturada e uma lista fechada de códigos, a alucinação de ativos não ocorreu.

### 4.5 VIÉS DE ANTECIPAÇÃO (H5)

**Tabela 7 – Sharpe com códigos anônimos e com nomes reais das ações (com custos)**

| Modo | Anônimos | Nomes reais | Diferença | Real acima de todas as anônimas |
|:---|---:|---:|---:|:---|
| IA livre | 0,24 (0,19 a 0,26) | 0,25 (0,23 a 0,27) | +0,00 | não |
| IA + Markowitz | 0,17 (0,16 a 0,22) | 0,26 (0,19 a 0,30) | +0,09 | sim |

<sub>Nota: mediana das cinco repetições e, entre parênteses, a pior e a melhor.</sub>

<sub>Fonte: elaborado pelo autor.</sub>

Com os nomes reais, o Sharpe mediano da IA livre mudou +0,00 e o da IA + Markowitz, +0,09 (Tabela 7). Na IA + Markowitz, a mediana com nomes reais ficou acima da melhor das cinco repetições anônimas. Como os pesos são calculados pelo mesmo otimizador, a diferença vem só da escolha das ações: conhecendo as empresas, o modelo escolheu ações que se saíram melhor depois, o que é compatível com o uso de memória do período e sustenta, em parte, H5. Na IA livre, a diferença ficou dentro da variação entre repetições, sem indício de viés. A comparação é descritiva, porque com cinco repetições não há teste formal entre os grupos.

Depois da data de corte do modelo (30/06/2026), restam só 104 pregões, o que permite apenas uma leitura descritiva. Nesse trecho, o retorno foi de -3,8% na IA + Markowitz com códigos anônimos e -2,9% com nomes reais; na IA livre, -3,1% e 1,5%; no Markowitz sem IA, -3,5%; e no Ibovespa, 2,6%. A vantagem dos nomes reais na IA + Markowitz continuou depois do corte, o que enfraquece a interpretação de memória: parte da diferença pode vir de informação legítima contida nos nomes, como setor e tamanho da empresa. Com tão poucos dias, nenhuma das duas leituras é conclusiva.

### 4.6 ROBUSTEZ E VALIDAÇÃO FORA DA AMOSTRA

**Tabela 8 – Sharpe anual (mediana das repetições) em cada teste de robustez**

| Cenário | Markowitz sem IA | 1/N | Claude – IA livre | Claude – IA + Markowitz | Ibovespa |
|:---|---:|---:|---:|---:|---:|
| Custo: 0,0% | 0,25 | -0,21 | 0,32 | 0,24 | -0,12 |
| Custo: 0,3% | 0,19 | -0,22 | 0,24 | 0,17 | -0,12 |
| Custo: 0,5% | 0,15 | -0,22 | 0,19 | 0,12 | -0,12 |
| Custo: 1,0% | 0,05 | -0,24 | 0,07 | 0,01 | -0,12 |
| Janela: 3 meses | -0,33 | -0,27 | – | – | -0,12 |
| Janela: 6 meses | -0,15 | -0,24 | – | – | -0,12 |
| Janela: 12 meses | 0,19 | -0,22 | – | – | -0,12 |
| Peso máximo: 5% | 0,03 | -0,22 | – | 0,11 | -0,12 |
| Peso máximo: 10% | 0,19 | -0,22 | – | 0,17 | -0,12 |
| Peso máximo: 20% | 0,28 | -0,22 | – | 0,27 | -0,12 |
| Covariância: Ledoit-Wolf | 0,19 | – | – | 0,17 | -0,12 |
| Covariância: Amostral | 0,24 | – | – | 0,19 | -0,12 |
| Recuperação judicial: Com RJ | 0,19 | -0,22 | – | – | -0,12 |
| Recuperação judicial: Sem RJ | 0,27 | -0,18 | – | – | -0,12 |

<sub>Nota: custo de 0,3% nos cenários que não variam o custo; “–” = teste não aplicável à carteira (ver seção 3.7).</sub>

<sub>Fonte: elaborado pelo autor.</sub>

A robustez é parcial (Tabela 8). O Sharpe do Markowitz sem IA cai de 0,25 sem custos para 0,05 com custo de 1% e fica acima do Ibovespa (-0,12) em 12 dos 14 cenários. A exceção mais importante é a janela de estimação: com 3 meses e 6 meses, o Sharpe cai para -0,33 e -0,15, abaixo do índice, o que mostra que a vantagem depende da janela de 12 meses fixada antes dos testes e é coerente com o erro de estimação de Michaud (1989): janelas curtas produzem médias mais ruidosas. O teto por ação também pesa: o Sharpe vai de 0,03 com 5% a 0,28 com 20%, e a covariância amostral dá 0,24, contra 0,19 com Ledoit-Wolf. Em todos os cenários aplicáveis, a diferença entre as carteiras de IA e o Markowitz sem IA continua não significativa (menor p-valor: 0,640), de modo que a conclusão sobre H2 não depende das escolhas de especificação. A Figura 4 mostra a sensibilidade ao custo: a carteira que mais perde Sharpe entre 0% e 1% é “Claude – IA livre” (0,25), contra 0,20 do Markowitz sem IA. A carteira 1/N teve Sharpe entre -0,27 e -0,18, abaixo do Ibovespa em todos os cenários, ao contrário do que encontram DeMiguel, Garlappi e Uppal (2009) nos Estados Unidos.

**Figura 4 – Sharpe anual em função do custo de transação**

<p align="center"><img src="backtest/output/figuras/sharpe_custos.png" alt="Figura 4: Sharpe anual em função do custo de transação" width="750"></p>

<sub>Fonte: elaborado pelo autor.</sub>

**Tabela 9 – Sharpe anual por subperíodo: 2021–2023 (desenvolvimento) e 2024–2026 (confirmação), com custos**

| Carteira | Sharpe 2021–2023 | p × Ibovespa | Sharpe 2024–2026 | p × Ibovespa | p × Markowitz sem IA (2024–2026) |
|:---|---:|---:|---:|---:|---:|
| Markowitz sem IA | 0,36 | 0,211 | -0,02 | 0,936 | – |
| 1/N (pesos iguais) | -0,09 | 0,788 | -0,34 | 0,204 | 0,395 |
| Claude – IA livre | 0,60 | 0,058 | -0,18 | 0,658 | 0,613 |
| Claude – IA + Markowitz | 0,36 | 0,224 | -0,05 | 0,983 | 0,895 |
| Ibovespa | -0,17 | – | -0,06 | – | – |

<sub>Fonte: elaborado pelo autor.</sub>

Na divisão da amostra (Tabela 9), a melhor carteira em 2021–2023 foi “Claude – IA livre” e em 2024–2026, “Markowitz sem IA”. A ordem entre as carteiras mudou de um trecho para o outro, o que mostra que a vantagem de uma sobre as outras não é estável e reforça a leitura de que as diferenças observadas na amostra inteira podem ser ruído. O Ibovespa teve Sharpe de -0,17 no primeiro trecho e -0,06 no segundo, e a vantagem das carteiras construídas sobre o índice não aparece em todos os trechos.

## 5 DISCUSSÃO

O resultado mais claro é negativo para a IA: a escolha das ações pelo modelo não melhorou a otimização de Markowitz. Esse achado contrasta com Romanko, Narayan e Kwon (2023), que encontram ganhos quando a seleção do ChatGPT é combinada com a otimização no S&P 500. Três diferenças de desenho ajudam a explicar o contraste. Primeiro, aqui o modelo só vê estatísticas de retorno e risco com códigos anônimos, sem nomes, setores ou notícias; o que ele pode fazer com esses dados é, em essência, o que o próprio otimizador já faz. As justificativas das respostas confirmam isso: o modelo diz escolher ações de Sharpe alto e momento positivo e acrescentar papéis de beta baixo para diversificar (Apêndice B). Segundo, o período e o mercado são outros. Terceiro, o estudo norte-americano não esconde os nomes das empresas, e o próprio resultado de H5 sugere que conhecer os nomes muda as escolhas. O teste placebo aponta na mesma direção: a seleção do modelo ficou acima da maioria das seleções aleatórias, mas numa posição parecida com a do próprio Markowitz sem IA, sem distinção estatística do acaso.

Em H3, o sinal na amostra inteira foi o oposto do esperado: a IA livre teve Sharpe numericamente maior do que a IA + Markowitz, com menor volatilidade e queda máxima. Uma interpretação é que o modelo, ao definir pesos, aplica regras simples de diversificação (no exemplo do Apêndice B, pesos de 1% a 8%, maiores para ações de menor volatilidade), que funcionam como uma regularização, enquanto o otimizador concentra peso no teto das ações com maior Sharpe passado, o que Michaud (1989) aponta como fonte de erro. Essa vantagem, porém, não é estável: a IA livre teve Sharpe de 0,60 em 2021–2023 e de -0,18 em 2024–2026, a pior entre as carteiras construídas no segundo trecho. A regra simples também não equivale a dividir igualmente: a carteira 1/N, com todas as ações do universo, ficou abaixo do Ibovespa, provavelmente porque dá o mesmo peso a centenas de ações pequenas e menos líquidas, ao contrário do resultado de DeMiguel, Garlappi e Uppal (2009), obtido com carteiras de índices e setores. Por fim, a IA livre gira mais a carteira e fica mais exposta aos custos.

O desempenho das carteiras de ações frente ao Ibovespa também precisa ser lido com cuidado. A vantagem numérica é grande, mas não é significativa, em linha com Zanini e Figueiredo (2005) no Brasil, e os testes de robustez mostram que ela depende da janela de 12 meses e se concentra em 2021–2023: em 2024–2026, as carteiras construídas ficaram próximas do índice ou abaixo dele. Além disso, parte dela pode vir do próprio universo: a lista de candidatas foi formada por ações negociadas em pelo menos 90% dos pregões do período inteiro, o que exclui empresas que deixaram a bolsa ou perderam liquidez e introduz viés de sobrevivência a favor de todas as carteiras construídas (inclusive a 1/N), mas não do índice. Esse viés afeta igualmente as comparações entre as carteiras construídas, que são o foco das hipóteses H2 a H5, mas pesa contra a interpretação de H1. A ausência da composição histórica do Ibovespa, prevista no pré-artigo, vai na mesma direção: o universo usado inclui ações menores e menos negociadas do que as do índice.

Em relação às limitações próprias do uso de IA, o desenho funcionou como esperado. O validador, a lista fechada de códigos e a saída em JSON estrito eliminaram as alucinações de ativos. A variação entre respostas existe, mas é pequena, e mostrar a faixa entre a pior e a melhor repetição evita escolher, depois do fato, a resposta mais favorável. O viés de antecipação apareceu justamente no modo em que a IA só escolhe ações: com os nomes reais, o Sharpe da IA + Markowitz passou de 0,17 para 0,26, acima do Markowitz sem IA (0,19). Isso é compatível com a preocupação de Glasserman e Lin (2023) e sugere que estudos que pedem carteiras a modelos de linguagem com nomes reais, em períodos cobertos pelo treino, podem superestimar a capacidade dos modelos. A evidência ainda é frágil: a diferença não tem teste formal, e o trecho posterior à data de corte é curto demais para separar memória de informação legítima contida nos nomes.

Por fim, há riscos de inferência. Foram feitas muitas comparações (carteiras, repetições, cenários de robustez e subperíodos), e Bailey e López de Prado (2014) mostram que o maior Sharpe observado nessas condições é inflado pela seleção; por isso, o trabalho fixou a especificação principal antes dos resultados e reporta todas as variantes. O período de 5,8 anos limita o poder dos testes, e o uso de um único modelo de linguagem nesta versão impede generalizar para outros modelos. Há ainda um conflito que precisa ser declarado: o modelo Claude é ao mesmo tempo objeto de estudo e ferramenta de apoio na construção do código e do texto (ver Declaração de uso de IA generativa). As respostas analisadas foram geradas em chamadas isoladas, sem acesso ao código ou ao texto do trabalho, o que limita, mas não elimina, esse risco.

## 6 CONSIDERAÇÕES FINAIS

Este artigo comparou, no Brasil entre 2021 e 2026, carteiras de ações montadas por um modelo de linguagem com a otimização de Markowitz sem IA e com o Ibovespa, separando a escolha das ações da definição dos pesos. Depois dos custos, as carteiras otimizadas e as de IA ficaram numericamente à frente do Ibovespa, mas nenhuma diferença foi estatisticamente significativa. A escolha das ações pelo modelo, com dados anônimos, não acrescentou desempenho à otimização (H2); a IA livre não ficou atrás da IA + Markowitz, contrariando H3; a variação entre repetições foi pequena e não maior na IA livre (H4); e o uso dos nomes reais melhorou a IA + Markowitz, um indício de viés de antecipação (H5). Nos testes de robustez, a conclusão sobre a IA se manteve, mas a vantagem das carteiras otimizadas sobre o índice dependeu da janela de estimação e se concentrou em 2021–2023.

Para o investidor comum, a mensagem é que pedir uma carteira a uma ferramenta de IA não substitui a análise de risco: com as mesmas informações, o modelo não fez melhor do que uma otimização simples, e sua escolha de ações não se distinguiu estatisticamente de uma escolha ao acaso. Para a pesquisa, o trabalho mostra que esconder os nomes das empresas, repetir os pedidos e validar as respostas sem corrigi-las são cuidados necessários. Os próximos passos são incluir ChatGPT e Gemini com o mesmo procedimento, montar o universo com a composição histórica do Ibovespa, estender o período depois das datas de corte dos modelos e decidir, com o orientador, os casos de dados ambíguos ainda pendentes.

## DECLARAÇÃO DE USO DE FERRAMENTAS DE IA GENERATIVA

Em atenção às orientações da disciplina, declara-se o uso das ferramentas de IA generativa abaixo. Nenhuma delas é autora do trabalho. O autor revisou todo o conteúdo gerado com apoio dessas ferramentas, conferiu as referências nas fontes originais e assume a responsabilidade integral pelo texto, pelo código e pelos resultados. Os prompts e as respostas usados na coleta das carteiras estão arquivados com o código.

**Tabela 10 – Uso de ferramentas de IA generativa no trabalho**

| Ferramenta | Etapa | Uso | Verificação humana |
|:---|:---|:---|:---|
| Gemini (Google) | Revisão de literatura | Busca e resumo de artigos para o referencial teórico | Leitura dos textos originais e conferência das referências |
| NotebookLM (Google) | Leitura dos artigos | Fichamento e consulta aos PDFs das referências | Conferência das passagens usadas com os PDFs |
| Claude (Anthropic) | Pré-artigo | Apoio à redação e revisão do texto do pré-artigo | Revisão e reescrita pelo autor |
| Claude Code (Claude Opus 5.5) | Métodos e resultados | Escrita do código Python (verificação dos dados com a B3, backtest, coleta das carteiras, testes de robustez, testes automatizados e site) | Revisão do código, testes automatizados e conferência dos dados com a B3 |
| Claude Code (Claude Opus 5.5) | Redação desta versão | Geração do rascunho deste artigo (texto, tabelas e figuras) a partir dos arquivos de resultados | Revisão crítica, reescrita e aprovação pelo autor e pelo orientador |
| claude-opus-5-5 | Objeto de estudo | Montagem das carteiras de IA analisadas (não é uso de apoio) | Validador automático e arquivamento das respostas |

<sub>Fonte: elaborado pelo autor.</sub>

ChatGPT (OpenAI) e Gemini (Google) também serão objetos de estudo na versão final, com a mesma coleta automática. [Autor: conferir e completar esta declaração, incluindo versões e datas de uso de cada ferramenta.]

## REFERÊNCIAS

ANTHROPIC. *Claude Code*: ferramenta de programação com o modelo Claude. Versão 2.1. [S. l.]: Anthropic, 2026. Programa de computador. [conferir versão e endereço]

B3 – BRASIL, BOLSA, BALCÃO. *Séries históricas de cotações (COTAHIST)*: arquivos anuais 2020 a 2026. São Paulo: B3, 2026. Disponível em: https://www.b3.com.br. Acesso em: 12 dez. 2026.

BAILEY, D. H.; LÓPEZ DE PRADO, M. The deflated Sharpe ratio: correcting for selection bias, backtest overfitting, and non-normality. *The Journal of Portfolio Management*, v. 40, n. 5, p. 94-107, 2014. [referência nova: conferir]

BANCO CENTRAL DO BRASIL. *Sistema Gerenciador de Séries Temporais (SGS)*: série 12 – taxa de juros CDI diária. Brasília, DF: BCB, 2026. Disponível em: https://www3.bcb.gov.br/sgspub. Acesso em: 12 dez. 2026.

DEMIGUEL, V.; GARLAPPI, L.; UPPAL, R. Optimal versus naive diversification: how inefficient is the 1/N portfolio strategy? *The Review of Financial Studies*, v. 22, n. 5, p. 1915-1953, 2009. [referência nova: conferir]

GLASSERMAN, P.; LIN, C. Assessing look-ahead bias in stock return predictions generated by GPT sentiment analysis. *arXiv*, 2023. Preprint arXiv:2309.17322. Disponível em: https://arxiv.org/abs/2309.17322. Acesso em: 29 nov. 2026.

HANAOKA, G. P.; CARDOSO, R. T. N.; PAIVA, F. D. Modelo multiobjetivo para seleção de portfólios com restrição de cardinalidade, custo de transação e valor em risco condicional. *Tendências em Matemática Aplicada e Computacional*, v. 17, n. 3, p. 353-365, 2016. DOI: https://doi.org/10.5540/tema.2016.017.03.0353.

KO, H.; LEE, J. Can ChatGPT improve investment decisions? From a portfolio management perspective. *Finance Research Letters*, v. 64, art. 105433, 2024. DOI: https://doi.org/10.1016/j.frl.2024.105433.

LEDOIT, O.; WOLF, M. A well-conditioned estimator for large-dimensional covariance matrices. *Journal of Multivariate Analysis*, v. 88, n. 2, p. 365-411, 2004. [referência nova: conferir]

LEDOIT, O.; WOLF, M. Robust performance hypothesis testing with the Sharpe ratio. *Journal of Empirical Finance*, v. 15, n. 5, p. 850-859, 2008.

LO, A. W. The statistics of Sharpe ratios. *Financial Analysts Journal*, v. 58, n. 4, p. 36-52, 2002.

LOPEZ-LIRA, A.; TANG, Y. Can ChatGPT forecast stock price movements? Return predictability and large language models. *arXiv*, 2023. Preprint, versão 6, revisada em 28 out. 2025. Disponível em: https://arxiv.org/abs/2304.07619. Acesso em: 14 nov. 2026.

MARKOWITZ, H. Portfolio selection. *The Journal of Finance*, v. 7, n. 1, p. 77-91, 1952.

MICHAUD, R. O. The Markowitz optimization enigma: is “optimized” optimal? *Financial Analysts Journal*, v. 45, n. 1, p. 31-42, 1989.

NAVAS, R. D.; BENTES, S. R. Revisão de carteiras otimizadas: estratégia para qualquer contexto. *Revista Brasileira de Gestão de Negócios*, São Paulo, v. 23, n. 4, p. 696-713, out./dez. 2021. DOI: https://doi.org/10.7819/rbgn.v23i4.4134.

NEWEY, W. K.; WEST, K. D. A simple, positive semi-definite, heteroskedasticity and autocorrelation consistent covariance matrix. *Econometrica*, v. 55, n. 3, p. 703-708, 1987. [referência nova: conferir]

PELSTER, M.; VAL, J. Can ChatGPT assist in picking stocks? *Finance Research Letters*, v. 59, art. 104786, 2024. DOI: https://doi.org/10.1016/j.frl.2023.104786.

ROMANKO, O.; NARAYAN, A.; KWON, R. H. ChatGPT-based investment portfolio selection. *arXiv*, 2023. Preprint arXiv:2308.06260. Disponível em: https://arxiv.org/abs/2308.06260. Acesso em: 14 nov. 2026.

ROTELA JUNIOR, P.; PAMPLONA, E. O.; SALOMON, F. L. R. Otimização de portfólios: análise de eficiência. *Revista de Administração de Empresas*, São Paulo, v. 54, n. 4, p. 405-413, jul./ago. 2014. DOI: https://doi.org/10.1590/S0034-759020140406.

SHARPE, W. F. Mutual fund performance. *The Journal of Business*, v. 39, n. 1, p. 119-138, 1966.

SHARPE, W. F. The Sharpe ratio. *The Journal of Portfolio Management*, v. 21, n. 1, p. 49-58, 1994.

ZANINI, F. A. M.; FIGUEIREDO, A. C. As teorias de carteira de Markowitz e de Sharpe: uma aplicação no mercado brasileiro de ações entre julho/95 e junho/2000. *Revista de Administração Mackenzie*, São Paulo, v. 6, n. 2, p. 38-64, 2005. DOI: https://doi.org/10.1590/1678-69712005/administracao.v6n2p38-64.

¹ Graduando em Ciências Econômicas, Faculdade de Economia, Universidade Federal de Juiz de Fora (UFJF).

² Professor da disciplina Introdução à Modelagem Econômica e Ciência de Dados, UFJF.

---

## APÊNDICE A – AÇÕES CANDIDATAS AO UNIVERSO DE ANÁLISE (2021 A 2026)

AALR3\* ABCB4 ABEV3 AERI3\* AGRO3 AGXY3\* ALLD3 ALPA3 ALPA4 ALPK3 ALUP11 ALUP3 ALUP4 AMAR3 AMBP3\* AMER3 ANIM3 ARML3 ASAI3 AZEV3 AZEV4 B3SA3 BAZA3 BBAS3 BBDC3 BBDC4 BBSE3 BEEF3 BEES3 BEES4 BIOM3 BLAU3 BMEB4 BMGB4 BMKS3 BMOB3 BOBR4\* BPAC11 BPAC3 BPAC5 BRAP3 BRAP4 BRBI11 BRKM3\* BRKM5\* BRSR3 BRSR6 CAMB3 CAML3 CASH3 CBAV3 CEAB3 CEBR3 CEBR5 CEBR6 CGAS5 CGRA3 CGRA4 CLSC4 CMIG3 CMIG4 CMIN3 COCE5 COGN3 CPFE3 CPLE3 CRPG5 CSAN3 CSED3 CSMG3 CSNA3 CURY3 CVCB3 CXSE3 CYRE3 DASA3 DESK3 DEXP3 DIRR3 DMVF3 DOTZ3 EALT4 ECOR3 EGIE3 EMAE4 ENEV3 ENGI11 ENGI3 ENGI4 ENJU3 EQPA3 EQTL3 ESPA3 ETER3 EUCA4 EVEN3 EZTC3 FESA4 FHER3 FIQE3 FLRY3 FRAS3 GFSA3 GGBR3 GGBR4 GGPS3 GMAT3 GOAU3 GOAU4 GRND3 HAGA3 HAGA4 HAPV3 HBOR3 HBRE3 HBSA3 HOOT4\* HYPE3 IFCM3 INEP3 INEP4 INTB3 IRBR3 ITSA3 ITSA4 ITUB3 ITUB4 JALL3 JFEN3\* JHSF3 JSLG3 KEPL3 KLBN11 KLBN3 KLBN4 LAND3 LAVV3 LEVE3 LIGT3 LJQQ3 LOGG3 LOGN3 LPSB3 LREN3 LUPA3\* LWSA3 MATD3 MDIA3 MDNE3 MEAL3 MELK3 MGLU3 MILS3 MLAS3 MNPR3 MOVI3 MRVE3 MTRE3 MTSA4 MULT3 MYPK3 NEOE3 NGRD3 ODPV3 OFSA3 OIBR3\* OIBR4\* OPCT3 ORVR3 OSXB3\* PCAR3 PDGR3 PDTC3 PETR3 PETR4 PFRM3 PGMN3 PINE4 PLPL3 PMAM3\* PNVL3 POMO3 POMO4 POSI3 PRIO3 PRNR3 PSSA3 PTBL3 PTNT4 QUAL3 RADL3 RAIL3 RANI3 RAPT3 RAPT4 RCSL3 RCSL4 RDOR3 RECV3 REDE3 RENT3 RNEW3 RNEW4 ROMI3 RPMG3\* RSID3\* RSUL4 SANB11 SANB3 SANB4 SAPR11 SAPR3 SAPR4 SBFG3 SBSP3 SCAR3 SEER3 SEQL3 SHOW3 SHUL4 SIMH3 SLCE3 SMFT3 SMTO3 SOJA3 SUZB3 TAEE11 TAEE3 TAEE4 TASA3 TASA4 TCSA3 TECN3 TELB4 TEND3 TFCO4 TGMA3 TIMS3 TOTS3 TPIS3 TRIS3 TTEN3 TUPY3 UCAS3 UGPA3 UNIP3 UNIP6 USIM3 USIM5 VALE3 VAMO3 VIVA3 VIVR3 VIVT3 VLID3 VULC3 WEGE3 WEST3 WHRL3 WHRL4 WLMM4 YDUQ3

Fonte: elaborado pelo autor com dados do COTAHIST 2021 a 2026 (B3). \* Empresa em recuperação judicial ou extrajudicial no período.

## APÊNDICE B – EXEMPLO DE PROMPT E DE RESPOSTA (IA + MARKOWITZ, 04/01/2021)

```text
Você é um gestor de carteiras de ações. Use APENAS os dados abaixo; não use conhecimento externo sobre empresas, notícias ou preços.
Rodada 1. Hoje é o dia D. Estatísticas dos retornos diários ajustados dos últimos 245 pregões (D-245 a D-1). 'mercado' = média igual-ponderada das ações da tabela. Sharpe anualizado já descontada a taxa livre de risco.

ativo,ret_anual_%,vol_anual_%,sharpe,max_drawdown_%,ret_ult_20d_%,ret_ult_60d_%,beta_mercado
A001,41.73,59.91,0.65,-49.71,7.75,6.36,1.0
A002,65.42,75.14,0.83,-57.91,2.71,21.83,1.35
(... uma linha por ação do universo ...)

Escolha APENAS as ações; os pesos serão calculados depois por otimização de Markowitz (máximo índice de Sharpe, teto de 10% por ação).
Regras: entre 10 e 30 ações, só códigos da tabela.
Responda SOMENTE com JSON: {"selecao": ["A001", ...], "justificativa": "<até 3 frases>"}
```

**Resposta do modelo (repetição 1):**

```text
{"selecao":["A014","A049","A053","A123","A110","A159","A176","A086","A133","A122","A102","A037","A103","A090","A162","A030","A005","A138","A153","A011","A163","A098","A019","A179","A021"],"justificativa":"Priorizei ações com Sharpe elevado no período e momentum de 60 dias majoritariamente positivo. Complementei com nomes de baixa volatilidade e beta reduzido (como A005, A138, A153, A011 e A163) para diversificar e reduzir o risco na otimização. Evitei concentrar a seleção em ativos de volatilidade extrema ou beta muito alto, embora os retornos passados não garantam resultados futuros."}
```

## APÊNDICE C – ESTRUTURA DO CÓDIGO E REPRODUÇÃO

```text
python b3_cotahist.py — baixa e lê o COTAHIST da B3 (2020-2026)
python verificar_b3.py — confere o Yahoo com a B3 e gera a série corrigida
python ai/make_prompt.py --modo livre|markowitz [--reveal] — gera os prompts anônimos ou com nomes reais
python ai/coletar.py --executar — coleta as carteiras das IAs (retoma de onde parou)
python run.py — backtest, testes de Ledoit-Wolf, H4, H5, planilha de resultados e site
python robustez.py — testes de robustez, subperíodos, pós-corte e figuras
python artigo/gerar_artigo.py — gera este documento (.docx e README do GitHub) a partir dos resultados
python -m pytest test — testes automatizados (sem dados futuros, validador, otimizador, coleta)
```

---

## SOBRE ESTE REPOSITÓRIO

| Pasta | Conteúdo |
|---|---|
| `backtest/` | Código Python do backtest, verificação dos dados com a B3, coleta das IAs, robustez, placebo e site. Detalhes em [`backtest/LEIA-ME.md`](backtest/LEIA-ME.md) |
| `backtest/ai/prompts/` | Prompts enviados às IAs (anônimos e com nomes reais) |
| `backtest/ai_decisions/` | Respostas das IAs exatamente como vieram, com as respostas brutas e o log da coleta |
| `backtest/output/` | Resultados (`resultados.xlsx`, `robustez.xlsx`, `placebo.xlsx`), figuras e o site (`output/site/index.html`) |
| `notebook/analise_resultados.ipynb` | Notebook executado com os principais resultados: verificação dos dados, desempenho, testes de Ledoit-Wolf, placebo, H4, H5, robustez e uma resposta da IA ([abrir](notebook/analise_resultados.ipynb)) |
| `artigo/` | O artigo em .docx (ABNT) e o script que gera o .docx e este README |
| `apresentacao/` | Slides da apresentação em vídeo e as imagens usadas |
| `Precos_Yahoo_2021_2026.xlsx` | Preços de fechamento do Yahoo Finance usados como base |

### COMO REPRODUZIR

Python 3.12. Dentro de `backtest/`:

```
pip install -r requirements.txt
python b3_cotahist.py        # baixa o COTAHIST da B3 (não versionado: ~475 MB)
python verificar_b3.py       # confere o Yahoo com a B3 e gera a série corrigida
python run.py                # backtest, testes de Ledoit-Wolf, H4, H5 e site
python robustez.py           # robustez, subperíodos e pós-corte
python placebo.py            # 1.000 seleções aleatórias + Markowitz
python ../artigo/gerar_artigo.py   # gera o .docx e este README
python -m pytest test -o python_files="*_test.py"
cd .. && python notebook/criar_notebook.py   # atualiza e executa o notebook
```

Os caches em `backtest/data/` (preços corrigidos, 2020 do yfinance, CDI do Banco Central) estão no repositório,
então `run.py` roda sem baixar nada. As respostas das IAs estão gravadas; refazer a coleta (`ai/coletar.py`) é
opcional e exige as chaves de API como variáveis de ambiente.
