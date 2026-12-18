# Feature Specification: Probe de dependência longa plantada sobre tráfego real do CSE‑CIC‑IDS2018

**Feature Branch**: `main`, a branch observada na criação. A identificação da feature não
depende da branch.

**Feature Directory**: `specs/007-planted-dependency-probe`

**Created**: 2026-10-05

**Status**: Rascunho de pré‑registro. Nenhum código, configuração, dado construído, treino ou
avaliação desta feature existe.

**Restrição do pesquisador (2026‑10‑05, mesmo precedente da 006)**: tudo o que a 007 produz fica
em diretórios e arquivos novos. Nenhum arquivo existente do repositório é alterado: código,
configurações, testes, specs anteriores, resultados de 001–006, notebooks, `CLAUDE.md` e
`.specify/feature.json`. Por isso esta spec foi criada sem gravar `.specify/feature.json` e
sem o hook que reescreve o `CLAUDE.md`.

**Input**: User description: "Feature 007: probe semi-sintético de dependência longa plantada
sobre tráfego real do CSE-CIC-IDS2018 (opção A). Sobre o tráfego benigno real de cada host de
destino, plantar um evento 'gatilho' a uma distância d (em flows da mesma chave) antes de um
flow alvo ambíguo, cujo rótulo depende só da presença do gatilho; variar d ∈ {64, 256, 1024,
4096}. Comparar GRU vs GRU+MC (par principal) e RNN vs RNN+MC (secundário, emenda 1.2.0) para
medir a partir de que distância as células esquecem e se o cache passa a ajudar, e se ele
substitui as portas. Não usar o Test real da 2018; rótulos novos, pré-registrados. Criar em
diretório novo, seguindo o precedente da 006 de não alterar arquivos existentes."

**Contexto**: em dados reais o MC não ajudou nem a GRU (004, 005) nem a RNN simples (006). Na
2018, o flow isolado já basta (L = 1 com PR‑AUC 0,9995), e nada decisivo fica longe do alvo
(`results/rnn006/analysis.md` §11). O único sinal a favor do cache veio do probe sintético da
003 (`results/probe-copy/analysis.md`), e ele tinha três limitações:
- **o MC aprendeu antes da GRU em todo L e foi o único a aprender em L = 256**, mas com uma seed
  só;
- **a falha da GRU estava confundida com a paciência do early stopping**;
- **o gate ficou uniforme**, o que é compatível com um atalho de gradiente, não com recuperação
  seletiva.

Além disso, o probe da 003 usava ruído gaussiano como fundo. A 007 refaz a pergunta com um fundo
de tráfego real e uma dependência construída de distância controlada, com três seeds, orçamento
fixo sem early stopping e as duas células.

**Predição registrada antes de qualquer treino**: em alguma distância, a célula base deixa de
aprender, e a RNN esquece antes da GRU. O cache estende a distância aprendida das duas, pelo
menos sob o orçamento fixo. Não há predição forte para o gate (ver Hypothesis handling).

## Clarifications

### Session 2026-10-06

- Q: O smoke de orçamento (T628) falhou por falta de memória na L4 em L = 4 096: a avaliação
  da GRU com `evaluation.batch_size = 1 024` pede 33,3 GiB, e a L4 tem 22 GiB. Como seguir?
  → A: `evaluation.batch_size = 128` nos quatro perfis finais e no smoke, escolhido pelo
  pesquisador em 2026‑10‑06.
  - **Medição na L4** (pico de memória em L = 4 096, processo isolado): GRU e GRU+MC 7,6 GB
    no treino com batch 128; na avaliação, 33,3 GiB pedidos com 1 024, 9,5 GB com 256 e
    4,8 GB com 128. RNN e RNN+MC: 5,1 GB no treino; 17,8 / 4,5 / 2,3 GB na avaliação. Os
    arrays do probe ocupam mais ~9,6 GB na GPU.
  - **Consequência**: os perfis continuam idênticos exceto `probe.length`. As métricas não
    dependem do tamanho do batch de avaliação; a latência por batch passa a ser medida com
    128 janelas, e o custo só é comparado dentro de cada L. Os smokes de L = 64, 256 e 1 024
    feitos com 1 024 são descartados e refeitos com o perfil novo. Os probes construídos
    continuam válidos, porque a identidade só depende da seção `probe`.
- Q: Escopo da grade final depois do smoke de orçamento (T628, commit 85d4300, batch de
  avaliação 128)? → A: Grade completa, escolhida pelo pesquisador em 2026‑10‑06.
  - **Orçamento** (`results/probe007/budget.json`): limite superior de 7,88 h de L4 contra o
    teto de 24 h. Por experimento: L = 64 0,97 h; L = 256 1,06 h; L = 1 024 1,69 h; L = 4 096
    4,16 h.
  - **Consequência**: sem redução. Os quatro experimentos, 48 runs, rodam no commit 85d4300,
    e `scope-decision.json` lista os quatro.
- Q: Depois da grade (T633, 2026‑10‑06), os registros de identidade mostraram que o sorteio de
  família dos gatilhos não foi uniforme, como previa a R‑04. O que fazer com os resultados?
  → A: Manter os 48 runs como os resultados da 007 e declarar o desvio, escolhido pelo
  pesquisador em 2026‑10‑06.
  - **Causa**: um defeito do gerador no commit 85d4300. O pool de gatilhos era ordenado pelo
    código da família no registro da preparação (`brute_force` 1, `bot` 6, `portscan` 7,
    `ddos` 8, `dos_slow` 10, `dos_fast` 11), mas as faixas do sorteio seguiam a ordem
    alfabética das famílias elegíveis. Assim, a família sorteada caía na faixa de outra.
  - **Composição real** (`probe-identity-L<L>.json`, nas 12 combinações de L e partição):
    `dos_fast` 48,6–50,6 %, `bot` 22,1–24,1 %, `ddos` 15,6–17,1 %, `brute_force` 9,6–10,9 %,
    `portscan` 0,7–1,0 % e `dos_slow` 0,05–0,11 %, no lugar de 1/6 cada. A composição é quase
    igual entre partições e entre L.
  - **O que continua valendo**: os invariantes de contracts/probe-data.md (gatilhos reais de
    Train, não `Attempted`, de famílias elegíveis; pools disjuntos; pares iguais exceto a
    posição 0; mesmos pares para os quatro modelos).
  - **Consequência**: a análise declara o desvio (§1 e §9). O gerador foi corrigido depois da
    grade, com um teste de regressão, e o probe destes resultados só se reproduz no commit
    85d4300. A grade não é refeita, porque o Test do probe já foi aberto.

### Session 2026-10-05

- Q: A emenda 1.2.0 cobre o par RNN/RNN+MC numa segunda feature, a 007? (plano, research.md
  R‑16) → A: Sim, pela opção (a), escolhida pelo pesquisador em 2026‑10‑05.
  - **Leitura**: "um experimento secundário mecanístico" no princípio III admite outra instância,
    desde que ela cumpra as condições (a)–(e).
  - **Cumprimento**: a 007 cumpre as cinco: (a) não reabre 001–006; (b) a RNN simples é a única
    arquitetura acrescentada, com a mesma agregação de MC; (c) segue os mesmos controles justos;
    (d) tem spec, plano, perfis, protocolo e resultados próprios, com a exposição declarada;
    (e) só compara qualitativamente com o experimento principal.
  - **Consequência**: nenhuma emenda é necessária, e a constituição não muda.


## User Scenarios & Testing *(mandatory)*

### User Story 1 - US-035 — Probe construído sobre o fundo real, com rótulo só no gatilho (Priority: P1)

Como pesquisador, quero conjuntos de janelas em que o fundo é o histórico benigno real de um
host de destino da 2018 e o rótulo depende só de um gatilho plantado na primeira posição.
Assim, nenhum modelo acerta olhando só o alvo, e o único caminho para acertar é carregar a
informação do gatilho por L − 1 flows.

**Why this priority**: sem um probe correto por construção, nenhuma diferença entre modelos é
interpretável. O problema da 2018 era justamente que o flow isolado já resolvia tudo.

**Independent Test**: gerar os conjuntos de cada L numa fixture e verificar:
- os pares diferem só na primeira posição;
- as classes têm o mesmo tamanho;
- os alvos de positivos e negativos vêm do mesmo conjunto de posições;
- a geração é determinística pela seed declarada;
- nenhuma linha vem do Test real.

**Acceptance Scenarios**:

1. **Given** uma janela de fundo de L flows benignos reais do mesmo host de destino, **When** o
   par é construído, **Then** o negativo é a janela original (rótulo 0), e o positivo é a mesma
   janela com a primeira posição trocada por um flow gatilho (rótulo 1).
2. **Given** um conjunto construído, **When** um modelo vê só o alvo (L = 1), **Then** ele fica no
   acaso (PR‑AUC de Validation ≈ 0,5), porque o alvo é idêntico nas duas classes.
3. **Given** a mesma seed de geração e a mesma preparação, **When** o conjunto é gerado de novo,
   **Then** a identidade (hash) do conjunto é a mesma.

---

### User Story 2 - US-036 — Quatro modelos sob controles idênticos (Priority: P1)

Como pesquisador, quero treinar GRU, GRU+MC, RNN e RNN+MC sobre os mesmos pares, seeds, ordem de
batches, orçamento, seleção e avaliação. Os dois pares precisam ser comparáveis entre si: com e
sem portas, com e sem cache.

**Why this priority**: a pergunta "o cache substitui as portas?" exige as quatro células no mesmo
experimento, coisa que a 006 não tinha (limitação 4 de lá).

**Independent Test**:
- numa fixture, os quatro modelos treinam pela orquestração da 007 com os mesmos batches;
- a 007 usa o mesmo passo de treino e as mesmas factories da 005/006: uma epoch do laço da 007 dá
  pesos e métricas idênticos aos de chamar o passo original com o mesmo modelo, os mesmos batches
  e o mesmo otimizador (prova de equivalência, plano R‑14);
- com um único segmento (L = 64, S = 64), cada MC calcula a mesma função da sua base.

**Acceptance Scenarios**:

1. **Given** a mesma seed, **When** os quatro modelos são construídos, **Then** cada par
   (célula, célula+MC) começa com o mesmo backbone, e o gate tem seed própria.
2. **Given** um run em qualquer L, **When** ele treina, **Then** roda o número fixo de epochs, sem
   early stopping, e seleciona a melhor epoch pelo PR‑AUC de Validation.
3. **Given** uma perda ou um gradiente não finito, **When** isso acontece, **Then** o run termina
   como falha numérica registrada, com motivo e epoch.

---

### User Story 3 - US-037 — Grade de distâncias na L4 (Priority: P1)

Como pesquisador, quero a grade completa, L ∈ {64, 256, 1 024, 4 096} × 4 modelos × seeds 42–44,
com orçamento medido antes e Test do probe aberto uma vez por experimento.

**Why this priority**: é a medição que responde à pergunta.

**Independent Test**: quatro experimentos (um por L), cada um com 12 runs selecionados ou com
falha numérica registrada, protocolo congelado antes do Test do probe e uma abertura de Test
registrada.

**Acceptance Scenarios**:

1. **Given** um runtime novo, **When** a preparação da 005 é restaurada, **Then** a identidade
   portátil `9385b74d…` é conferida, e a conferência fica registrada, antes de gerar qualquer
   conjunto.
2. **Given** o smoke de orçamento, **When** o limite superior extrapolado passa do aceitável,
   **Then** o pesquisador decide a redução de escopo e a registra na spec (Clarifications)
   antes de qualquer run final.
3. **Given** um experimento com todos os runs terminados, **When** ele é congelado e avaliado,
   **Then** o Test do probe é aberto uma única vez, e a abertura fica registrada.

---

### User Story 4 - US-038 — Análise pré‑registrada da distância aprendida (Priority: P2)

Como pesquisador, quero uma análise que dê, para cada modelo, a maior distância aprendida (L\*)
e a epoch em que aprendeu. Ela deve dar também o resultado de cada hipótese, a inspeção do gate,
o custo e as limitações.

**Why this priority**: consolida a evidência mecanística e a coloca ao lado da 003 e da 006.
Depende das US‑035 a US‑037.

**Independent Test**: cada número da análise vem de um registro versionado da 007, e cada
hipótese H‑A a H‑D tem um resultado declarado, inclusive nulo.

**Acceptance Scenarios**:

1. **Given** os registros, **When** a análise é escrita, **Then** ela reporta, por L, modelo e
   seed:
   - a epoch em que aprendeu e a melhor epoch;
   - PR‑AUC e ROC‑AUC do Test do probe;
   - Precision, Recall, F1, FPR e a matriz de confusão no limiar de Validation.
2. **Given** os runs com MC, **When** o gate é inspecionado em Validation, **Then** a análise
   reporta o peso médio do segmento do gatilho, nas janelas positivas e nas negativas, ao lado
   do uniforme 1/N.
3. **Given** qualquer resultado, **When** a conclusão é escrita, **Then** ela é compatível com o
   sinal observado e declara que a tarefa é construída: nada se transfere diretamente para
   detecção em tráfego real.

### Edge Cases

- **Poucos hosts para o L maior.** Pode não haver hosts com histórico benigno suficiente para
  L = 4 096 numa partição. Nesse caso, o número de janelas por epoch, igual entre os L, é fixado
  pelo L mais restritivo. Se isso inviabilizar a grade, a redução (por exemplo, tirar L = 4 096)
  é decidida e registrada antes de qualquer run final.
- **Base que aprende em todo L.** Se a célula base aprende em todo L, não há esquecimento a
  compensar. É um resultado válido: o cache não tem o que mostrar nesta faixa de distâncias.
- **Ninguém aprende nem em L = 64.** O pipeline é suspeito. A grade para até a causa ser
  encontrada em desenvolvimento, nunca com ajuste depois do Test.
- **A RNN diverge.** A explosão de gradiente vista na 006 entra como falha numérica registrada.
  O corte de norma é o da 005/006, sem ajuste específico depois de ver resultados.
- **O gatilho também aparece no fundo.** Um flow de ataque no fundo viraria um gatilho espúrio,
  por isso os fundos só têm flows benignos (FR‑603).
- **A L4 não está disponível.** A grade espera, porque o custo só é comparável dentro da mesma
  GPU.

## Scientific Context & Scope *(mandatory)*

### Research contribution

O par principal GRU vs GRU+MC deu resultado nulo em dois datasets reais, sem dependência longa.
A 006 mostrou que, sem portas, o cache também não ajuda quando o flow basta. A 007 responde à
pergunta que sobrou: quando existe uma dependência longa, real em distância e em textura de
fundo, o cache ajuda e a partir de que distância? E com a RNN, ele substitui as portas? Isso
delimita onde o mecanismo funciona e explica, por contraste, o nulo dos dados reais. A
constituição prevê esse passo ("teste sintético de dependência temporal", princípio XV).

### Experiment classification

Experimento final sobre **dados construídos** (semi‑sintéticos), com protocolo congelado, Test
próprio do probe aberto uma vez por experimento e metadados completos. Os resultados só podem ser
citados como evidência mecanística sobre uma tarefa construída, nunca como desempenho de detecção
em tráfego real. O smoke de orçamento é de desenvolvimento e nunca vira resultado. **Exposição**:
o Test real da 2018 não é lido. As linhas de Train e Validation reais já foram usadas na 005 e
na 006, mas sob outra tarefa, com outros rótulos.

### In scope

- Um gerador determinístico e versionado de pares sobre a preparação da 005, só com linhas de
  Train e Validation reais, para L ∈ {64, 256, 1 024, 4 096}.
- Quatro modelos:
  - GRU e GRU+MC, o par principal;
  - RNN e RNN+MC, o secundário (princípio III, emenda 1.2.0, condições (a)–(e)).

  Todos com os hiperparâmetros da 005/006 e o mecanismo `state_key_gate_v2`, segmento 64 e gate
  64.
- 4 L × 4 modelos × 3 seeds = **48 runs**, mais a inspeção do gate, o custo e a análise.
- Pacote, configurações, notebook, testes, resultados e análise próprios, em diretórios novos.
- Publicação dos registros no MLflow local depois da análise, pelo mecanismo da 005/006.

### Out of scope

- O Test real da 2018 e qualquer leitura de rótulo, alvo ou estatística dele.
- Distância variável dentro da janela, gatilhos múltiplos, iscas (gatilhos fora da regra) e
  tarefas de contagem ou de ordem.
- Outros datasets, nova preparação, novo split real e novas features.
- Variantes do mecanismo de MC (XIV), LSTM, Transformer, controle de capacidade (modelos largos)
  e busca de hiperparâmetros.
- Qualquer modificação em arquivo existente, inclusive `results/` de 001–006.

### Hypothesis handling

Resultados negativos, nulos e condicionais são válidos. A medida primária é a **distância
aprendida**:
- um run *aprende* num L se o PR‑AUC de Validation passa de 0,9 em alguma epoch;
- L\* de um modelo é o maior L em que ele aprende em pelo menos 2 das 3 seeds.

As medidas secundárias são a epoch em que aprende, o PR‑AUC do Test do probe, Recall e FPR no
limiar de Validation, o gate e o custo. As comparações são pareadas por seed, sem teste de
significância.

- **H‑A — esquecimento sem portas**: L\*_RNN < L\*_GRU. Predição: verdadeira.
- **H‑B — o cache estende a GRU**: L\*_GRU+MC > L\*_GRU. Ou, se os dois tiverem o mesmo L\*, a
  GRU+MC aprende em menos epochs nas três seeds no maior L comum. Predição: verdadeira (003).
- **H‑C — o cache estende a RNN**: L\*_RNN+MC > L\*_RNN. A leitura "o cache substitui as portas"
  só vale se, além disso, L\*_RNN+MC ≥ L\*_GRU. Predição: estende, sem previsão sobre a
  substituição.
- **H‑D — mecanismo**: nos runs com MC que aprendem, o peso médio do segmento do gatilho nas
  janelas positivas de Validation fica ≥ 0,5 (recuperação seletiva), ou fica perto de 1/N
  (atalho de gradiente, como na 003). Sem predição forte. Em L = 4 096, N = 64, e o uniforme dá
  1/64 ao gatilho.
- **Referência de equivalência**: em L = 64 há um único segmento, e cada MC calcula a mesma
  função da sua base. As diferenças ali medem quanto modelos equivalentes divergem no treino.
- **Evidência positiva pré‑registrada de que o cache ajuda uma célula**: num mesmo L, três
  condições valem juntas:
  - o MC aprende em pelo menos 2 das 3 seeds;
  - a base não aprende em pelo menos 2 das 3 seeds;
  - o PR‑AUC do Test do probe do MC é maior que o da base nas três seeds.

Limitações que a análise MUST declarar:

1. A tarefa é construída. Uma dependência plantada mostra o que o mecanismo consegue reter, não
   que ataques reais tenham essa estrutura.
2. L\* depende do orçamento fixo de epochs: é "aprendeu sob este orçamento", não "nunca
   aprende".
3. O MC tem mais parâmetros que a sua base, e não há controle de capacidade.
4. O fundo só tem flows benignos de Train/Validation reais, então o histórico do host não é o
   fluxo real contínuo (o Test, os `gap` e os ataques foram removidos).
5. Há um só tipo de dependência (gatilho na primeira posição, distância fixa, sem iscas), e a
   distância e o comprimento da janela crescem juntos (L = d).
6. As linhas reais já foram vistas pela 005/006, mas sob outra tarefa. O Test real não é usado.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-601**: A 007 MUST NOT modificar, renomear nem apagar nenhum arquivo existente do
  repositório. Tudo o que ela produz MUST viver em arquivos e diretórios novos. A única exceção
  admissível é uma emenda constitucional aprovada pelo pesquisador, se o gate de escopo do
  plano a exigir.
- **FR-602**: O probe MUST ser construído só a partir de linhas das partições de Train e
  Validation reais da preparação da 005 (`cicids2018-improved-blocked-embargo-v1`, identidade
  portátil `9385b74d…`). Nenhuma linha, rótulo, alvo ou estatística do Test real MUST ser lida,
  e um teste automatizado MUST provar isso.
- **FR-603**: O fundo de cada janela MUST ser formado por flows **benignos** reais do mesmo host
  de destino, no mesmo arquivo de captura, em ordem de rank UTC em microssegundos. Os flows de
  ataque reais MUST ser excluídos do fundo.
- **FR-604**: Para cada L, cada janela de fundo MUST gerar um **par casado**:
  - o negativo (rótulo 0) é a janela original;
  - o positivo (rótulo 1) é a mesma janela com a primeira posição trocada por um flow gatilho.

  O alvo é o último flow nas duas, então as classes têm o mesmo tamanho e o mesmo conjunto de
  alvos por construção.
- **FR-605**: Os gatilhos MUST ser flows de ataque reais da mesma partição real que deu origem à
  partição do probe. Os conjuntos de gatilhos MUST ser disjuntos entre as partições do probe, e
  a composição por família MUST ser registrada.
- **FR-606**: As partições do probe (Train, Validation, Test) MUST ser disjuntas em flows e MUST
  vir de uma regra determinística declarada no plano, aplicada só a Train e Validation reais. O
  número de pares de treino por epoch MUST ser o mesmo em todos os L.
- **FR-607**: A geração MUST ser determinística por uma seed declarada e MUST produzir uma
  identidade versionada (hashes dos pares, dos gatilhos e da regra) para cada L. Ela MUST ser
  reconstruível a partir da preparação da 005.
- **FR-608**: Os quatro modelos MUST seguir o contrato do projeto:
  - entrada `[B, L, F]` e um logit por janela;
  - estado inicial zero a cada forward;
  - a mesma cabeça e os hiperparâmetros da 005/006 (hidden 128, uma camada, dropout 0,1);
  - nos MC, segmento 64, gate 64 e o mecanismo `state_key_gate_v2`;
  - backbone compartilhado em cada par, na mesma seed.
- **FR-609**: Todo run MUST treinar um número fixo de epochs, declarado no plano e igual para
  todos, **sem early stopping**, e MUST selecionar a melhor epoch pelo PR‑AUC de Validation.
  Otimizador, loss, batch, ordem dos batches, corte de norma e política de limiar MUST ser os
  mesmos nos quatro modelos.
- **FR-610**: Cada L MUST ser um experimento próprio, com os quatro modelos × 3 seeds, protocolo
  congelado antes do Test do probe e uma única abertura de Test registrada.
- **FR-611**: Cada run MUST registrar o que a 006 registra, mais a epoch em que aprendeu:
  - o histórico por epoch, com a norma do gradiente antes do corte;
  - a melhor epoch e o limiar de Validation;
  - as métricas do Test do probe;
  - o número de parâmetros e as falhas numéricas;
  - o ambiente, os hashes e as predições.
- **FR-612**: Para cada run com MC, a inspeção do gate em Validation MUST reportar o peso médio
  por segmento, separado em janelas positivas e negativas. Ela MUST destacar o segmento do
  gatilho, ao lado do uniforme 1/N.
- **FR-613**: A grade MUST rodar numa L4 por um notebook novo, com smoke de orçamento antes de
  qualquer run final. Uma redução de escopo, se houver, MUST ser registrada na spec antes da
  grade.
- **FR-614**: Depois da análise, os registros MUST poder ser publicados no MLflow local pelo
  mecanismo da 005/006, sem alterar arquivos existentes.

### Scientific and Methodological Requirements

- **MR-601 — Temporal causality**:
  - a janela tem os L − 1 flows benignos anteriores do mesmo host no mesmo arquivo, com o alvo no
    fim;
  - o gatilho fica estritamente antes do alvo, na primeira posição;
  - nenhuma janela cruza arquivos de captura;
  - o rótulo depende só do passado da janela.
- **MR-602 — Leakage prevention**:
  - o preprocessing é o da 005 (ajustado só no Train real), sem mudança;
  - o rótulo do probe é definido por construção, e o par casado garante que o alvo não carrega
    informação de rótulo;
  - nenhuma linha do Test real entra, e a regra das partições do probe é fixada antes de
    qualquer treino;
  - a sanidade "só o alvo fica no acaso" (L = 1) é verificada em desenvolvimento.
- **MR-603 — Fair comparison**: os quatro modelos compartilham pares, partições, seeds, ordem dos
  batches, otimizador, loss, orçamento, seleção, limiar e avaliação. As diferenças (portas,
  cache) e as contagens de parâmetros ficam declaradas.
- **MR-604 — Data provenance**:
  - a base é o CSE‑CIC‑IDS2018 corrigido do DistriNet, com o inventário, a preparação e a
    identidade portátil da 005;
  - a transformação nova é só a construção dos pares, feita por gerador versionado e com seed;
  - os dados construídos MUST ser identificados como tais em todo registro e na análise.
- **MR-605 — Reproducibility**: configurações versionadas no diretório da 007, seeds de geração e
  de treino, ambiente (L4, versões, commit, `lock_hash`, identidade de código), determinismo
  estrito no treino, checkpoints por sha256 e predições do Test do probe persistidas.
- **MR-606 — Tensor contracts**:
  - entrada `[B, L, F]`, com F = 81;
  - estados `[B, L, H]`;
  - cache `[B, N, H]`, com N = L/64 ∈ {1, 4, 16, 64};
  - pesos do gate `[B, N]`, somando 1;
  - saída `[B]`.
- **MR-607 — Defensive and ethical use**: as mesmas condições da 005 (chaves em hash salgado,
  nenhum IP em claro gravado). Nenhum tráfego é gerado nem injetado em rede: os pares existem só
  como arrays derivados.
- **MR-608 — Atribuição**: os modelos com MC são adaptações deste projeto, não o mecanismo do
  artigo de referência, e a documentação descreve as diferenças.

### Key Entities *(include if feature involves data)*

- **Janela de fundo**: host de destino (hash), arquivo de captura, partição real de origem, L
  flows benignos em ordem de rank e o alvo (último flow).
- **Gatilho**: flow de ataque real, com família e partição real de origem.
- **Par casado**: janela de fundo, gatilho, rótulo e identidade.
- **Conjunto do probe (por L)**: partições, número de pares, composição dos gatilhos por
  família, seed de geração e identidade.
- **Run da 007**: modelo, L, seed, configuração efetiva, epoch em que aprendeu, melhor epoch,
  limiar, métricas, predições, hashes e falha numérica.
- **Experimento da 007 (por L)**: os 12 runs, o protocolo congelado, a abertura do Test do probe
  e a comparação.
- **Análise da 007**: L\* por modelo, hipóteses H‑A a H‑D, referência de equivalência, gate,
  custo, limitações e conclusão.

### Required Verification

- **Testes unitários do gerador**:
  - pares diferem só na primeira posição, e o alvo é igual nas duas classes;
  - as classes têm o mesmo tamanho;
  - os fundos são só benignos;
  - nenhuma janela cruza arquivos;
  - nenhuma linha vem do Test real;
  - os gatilhos são disjuntos entre partições;
  - a geração é determinística pela seed.
- **Testes dos modelos e da orquestração**:
  - contratos dos quatro modelos;
  - MC com N = 1 igual à sua base;
  - backbone compartilhado por par;
  - falha numérica registrada;
  - uma epoch do laço da 007 é idêntica ao passo de treino original com o mesmo modelo, os mesmos
    batches e o mesmo otimizador (plano R‑14).
- **Verificação da restrição**: a suíte existente passa sem mudança, os commits da 007 só
  adicionam arquivos, e os resultados de 001–006 mantêm os mesmos hashes.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-601**: Em 100 % dos pares de todos os conjuntos, as duas janelas diferem só na primeira
  posição. As classes têm o mesmo tamanho, e nenhuma linha vem do Test real, tudo verificado
  automaticamente.
- **SC-602**: Os 48 runs (4 L × 4 modelos × 3 seeds) terminam selecionados ou como falha numérica
  registrada. Cada um dos 4 experimentos tem o protocolo congelado antes do Test do probe e
  exatamente uma abertura de Test.
- **SC-603**: Para cada modelo, a análise reporta L\* e a epoch em que aprendeu, por seed, e
  declara um resultado para cada hipótese H‑A a H‑D, inclusive nulo. A superioridade de qualquer
  modelo não é critério de conclusão.
- **SC-604**: Cada run selecionado reporta, no Test do probe:
  - Precision, Recall, F1 e FPR;
  - a matriz de confusão no limiar de Validation;
  - PR‑AUC e ROC‑AUC.
- **SC-605**: O custo é medido na mesma L4 para os quatro modelos em cada L: throughput, latência
  p50/p95/p99 e memória.
- **SC-606**: Nenhum arquivo que existia antes da 007 aparece modificado ou apagado nos commits
  da 007, e os resultados de 001–006 continuam byte a byte iguais.

## Assumptions

- **Onde roda.** Numa L4 do Colab, como a 005 e a 006, com a preparação da 005 restaurada do tar
  no Drive. A geração dos pares roda no runtime, depois da conferência da identidade.
- **Hosts suficientes.** Existem hosts de destino com histórico benigno longo o bastante para
  L = 4 096 nas partições de Train e Validation reais. O plano verifica isso só com registros de
  Train/Validation, nunca contando rótulos sobre os CSVs de origem, que contêm o Test.
- **Orçamento.** O número de pares por epoch é fixo e igual entre os L, então L só muda o custo
  pelo comprimento da janela. Pelas taxas da 006, o custo por batch cresce aproximadamente com L.
  O smoke decide se L = 4 096 cabe; se não couber, a redução é registrada antes da grade.
- **Hiperparâmetros.** São os da 005/006, sem ajuste:
  - segmento 64, então L = 64 vira a referência de equivalência;
  - AdamW 1e‑3, weight decay 0,01, corte de norma 1, batch 128;
  - seeds 42–44, prevalência de 50 % por construção.

  O número fixo de epochs (30 no desenho de partida, sem early stopping) é fixado no plano antes
  de qualquer run.
- **Escopo constitucional.** O par RNN/RNN+MC entra como outro experimento secundário
  mecanístico sob o princípio III (emenda 1.2.0, condições (a)–(e)). O gate de escopo do plano
  confirma se a emenda cobre a 007. Se não cobrir, uma emenda é a única exceção admissível à
  FR‑601, e cabe ao pesquisador.
- **Código.** O pacote da 007 é novo e importa sem modificação os modelos e os módulos
  independentes de modelo da 005 (`ids_experiment`) e da 006 (`ids_rnn_experiment`). A lista
  exata é decisão do plano.
- **Spec Kit.** Os passos seguintes (plano, tarefas) também não gravam em arquivos existentes, e
  o diretório da feature é informado explicitamente.
