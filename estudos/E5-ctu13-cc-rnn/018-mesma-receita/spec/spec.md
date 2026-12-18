# Feature Specification: Controle de receita da RNN+MC no CTU‑13 — o cache com a mesma receita da RNN

**Feature Branch**: `main`, a branch observada na criação. A identificação da feature não
depende da branch.

**Feature Directory**: `specs/018-ctu13-mc-recipe-control`

**Created**: 2026-10-26

**Status**: Pré‑registro com as clarificações resolvidas em 2026‑10‑26. Nenhum código, configuração,
treino ou avaliação desta feature existe. Os dados e a visão são os da 010 (desenho 3), e os
registros da RNN estabilizada são os da 011, já selados e importados em `results/ctu010/design3/` e
`results/ctu011/`.

**Restrição do pesquisador (mesmo precedente da 006 a 017)**: tudo o que a 018 produz fica em
diretórios e arquivos novos. Nenhum arquivo existente é alterado, inclusive `.specify/feature.json`
e `CLAUDE.md`.

**Input**: User description: "Feature 018 — controle de receita da RNN+MC no CTU‑13 (desenho 3 da
010). Pergunta: com a mesma receita de treino da RNN, o cache ainda melhora? Treinar a RNN+MC
(`rnn_mc_state_key_gate_v2`, segmento 64, gate 64) com as receitas `lr3e-4` e `lr1e-4` da 011, na
mesma admissão da 009, na mesma visão `cc_only` da 010, em L 256/1024/4096 e seeds 42–44 (18 runs),
com o mesmo critério 'aprende' (PR‑AUC de Validation no conjunto do gate ≥ 0,99 em ≥ 2 de 3 seeds),
e parear por receita, L e seed com as RNNs seladas da 011."

**Contexto**:
- **010, desenho 3** (receita lr 1e‑3): a RNN+MC aprende em L = 256, 1 024 e 4 096 (L\* = 4 096) e
  a RNN sem cache em nenhum L. Em L = 256 houve evidência positiva pela regra da 007: a MC aprende
  em 2 de 3 seeds, a RNN em 0 de 3, e a PR‑AUC de Test da MC é maior nas 3 seeds (+0,400, +0,074,
  +0,224). As duas falhas `non_finite` da RNN foram em L = 1 024 e 4 096; **em L = 256 a RNN não
  divergiu**, então a comparação nesse L já era com a mesma receita e sem falha.
- **011** (H‑S, gate 5 aceito em 2026‑10‑16): com lr 3e‑4 e 1e‑4, a RNN sem cache não falha e chega
  a L\* = 4 096, igual à MC da 010. Em L = 256 ela aprende em 0 de 3 (`lr3e-4`) e 1 de 3 (`lr1e-4`)
  seeds. A comparação da 011 tem receitas diferentes: a MC só foi treinada com 1e‑3 (limitação 3
  da 011).
- **012** (H‑IN, gate 5 aceito): a vantagem residual da MC em L = 256 fica nos alvos com o C&C
  dentro da janela, cerca de 0,01 de PR‑AUC em Validation.
- **Pergunta da 018**: com a mesma receita da RNN estabilizada, a RNN+MC ainda aprende onde a RNN
  não aprende e vence no Test? Ou a vantagem da 010 em L = 256 dependia da receita com lr 1e‑3?

**Desenho em uma frase**: a grade da 011 com a RNN+MC no lugar da RNN, nas mesmas duas receitas,
na mesma visão e nos mesmos alvos, pareada por receita, L e seed com as RNNs seladas da 011.

**Predições registradas antes de qualquer número da 018**:
- Sem predição forte sobre o resultado.
- A favor de "não melhora" ou "misto": a vantagem da MC em Validation em L = 256 é de cerca de 0,01
  e cruza o limiar de 0,99 (012). Na 011, a lr menor fez a RNN aprender mais tarde em L curto, e
  pode fazer o mesmo com a MC.
- A favor de "melhora": em L = 256 a RNN não aprende com nenhuma das três taxas (1e‑3, 3e‑4, 1e‑4),
  e a MC aprendeu com 1e‑3 sem divergência da RNN.

## Clarifications

### Session 2026-10-26

Decisões do pesquisador antes de qualquer código ou número da 018:
- Q: Qual grade? → A: **3 seeds (42–44) e 3 L (256, 1 024, 4 096)**: a RNN+MC nas receitas
  `lr3e-4` e `lr1e-4`, 18 runs em 6 experimentos. O par são as RNNs seladas da 011, sem retreino.
- Q: Incluir uma ablação que separe a memória do atalho de gradiente (por exemplo, cortar o
  gradiente nos estados antigos do cache)? → A: **Não**. Seria outra variante de Memory Caching
  (princípio XIV). A origem do efeito fica como limitação. Registro: a ablação "RNN com a cabeça
  do MC e um único segmento", citada na síntese 007–012, não existe, porque com um segmento o peso
  do cache é 1 e a RNN+MC calcula a mesma função da RNN.
- Q: Qual regra decide? → A: **as duas receitas, em L = 256 e no L\***, com a regra de evidência
  positiva da 007 (ver Hypothesis handling).

Consequências fixadas aqui:
- **Grade**: RNN+MC em 2 receitas × L ∈ {256, 1 024, 4 096} × seeds 42–44, ou seja, 18 runs em 6
  experimentos, com uma avaliação do Test por experimento.
- **Par**: para cada receita r, a RNN+MC(r) é comparada só com a RNN(r) selada da 011, na mesma
  seed e no mesmo L. A RNN+MC da 010 (lr 1e‑3) entra só na leitura descritiva.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - US-072 — RNN+MC com as receitas da 011 (Priority: P1)

Como pesquisador, quero treinar a RNN+MC na visão `cc_only` da 010 com as mesmas duas receitas da
RNN estabilizada da 011. Assim, uma diferença entre as duas não pode mais ser atribuída à receita.

**Why this priority**: é a pergunta da feature; sem isso a limitação 3 da 011 continua aberta e a
vantagem da 010 em L = 256 continua sem atribuição.

**Independent Test**: numa fixture, verificar que a configuração de cada receita da 018 difere da
RNN+MC da 010 só na taxa de aprendizado, e da RNN da 011 da mesma receita só nos campos do modelo
(o modelo e os campos do cache). A visão, os alvos, as seeds, o orçamento de batches e a seleção
devem ser os mesmos. Verificar também que nenhum rótulo de Test é lido antes do protocolo
congelado.

**Acceptance Scenarios**:

1. **Given** a admissão da 009 e a visão `cc_only` da 010, **When** a visão é reconstruída,
   **Then** os hashes de visão e de alvos são os da 010 (`024b6b88…`).
2. **Given** uma receita da 018, **When** a configuração é comparada com a RNN+MC da 010, **Then**
   a única diferença é a taxa de aprendizado.
3. **Given** uma receita da 018, **When** a configuração é comparada com a RNN da 011 da mesma
   receita, **Then** as únicas diferenças são o modelo (`rnn_mc` no lugar de `rnn`) e os campos do
   cache (segmento 64, gate 64, `rnn_mc_state_key_gate_v2`), os mesmos da 010.
4. **Given** os runs terminados, **Then** cada run registra o estado (`selected`, `completed` ou
   `failed`), o motivo de falha e a PR‑AUC de Validation por epoch.

### User Story 2 - US-073 — Resultado pré‑registrado contra a RNN selada da 011 (Priority: P1)

Como pesquisador, quero comparar a RNN+MC de cada receita com a RNN selada da 011 da mesma
receita, por L e por seed, sem retreinar a 011, e decidir pela regra pré‑registrada se o cache
melhora, não melhora ou piora.

**Why this priority**: é a resposta da feature.

**Independent Test**: a comparação lê os registros da 011 e da 010 só pelos selos, recusa qualquer
registro com selo inválido, não reabre o Test da 011 nem o da 010, e aplica a regra a um conjunto
sintético de registros com resultado conhecido para cada um dos quatro desfechos.

**Acceptance Scenarios**:

1. **Given** os registros da 011 e da 010 importados, **When** a comparação roda, **Then** confere
   os selos e a identidade de admissão e de visão antes de ler qualquer número.
2. **Given** os 18 runs da 018 e os 18 da 011, **When** o resumo roda, **Then** reporta por
   receita e L quantas seeds aprendem em cada modelo, o L\* de cada modelo por receita, a evidência
   positiva por receita e L, e o desfecho (melhora, não melhora, piora ou misto).
3. **Given** uma seed que falhou em qualquer um dos lados, **Then** ela não aprende e fica sem
   diferença de Test, como na 010 e na 011.

### User Story 3 - US-074 — Análise pré‑registrada (Priority: P2)

A análise reporta o resultado pela regra, a tabela por receita, L e seed (Validation e Test), as
falhas e a estabilidade entre epochs, a leitura descritiva contra a RNN+MC da 010, o custo e as
limitações, inclusive se o resultado for nulo ou negativo.

### Edge Cases

- **A RNN+MC não aprende em nenhum L com uma receita**: é um resultado, não um erro. Pela regra,
  conta para "piora" nessa receita (L\* nulo < 4 096).
- **Falhas `non_finite` da RNN+MC**: contam como "não aprende", como na 010 e na 011; a análise
  reporta o número e a melhor PR‑AUC antes da falha.
- **Seed sem par no Test**: uma seed que falhou na RNN+MC não tem PR‑AUC de Test, e a condição
  "maior nas 3 seeds" não se cumpre para aquele L e receita.
- **Empate exato de PR‑AUC de Test numa seed**: não é "maior"; a condição não se cumpre.
- **Registro da 011 ou da 010 ausente ou com selo inválido**: a comparação para; nada é
  recalculado.

## Scientific Context & Scope *(mandatory)*

### Research contribution

Fecha a limitação 3 da 011 e a pergunta deixada pela correção da síntese: a vantagem da RNN+MC
em L = 256 vem do cache ou da receita? Com o par na mesma receita, o efeito do cache sobre a RNN
fica isolado da taxa de aprendizado. O resultado entra no TCC como a resposta à pergunta "o cache
melhora a RNN quando a comparação é justa na receita?".

### Experiment classification

- **Smoke de orçamento**: desenvolvimento, nunca resultado.
- **Grade (US‑072)**: experimento final, RNN+MC em L ∈ {256, 1 024, 4 096} × seeds 42–44 em cada
  uma das duas receitas (18 runs). Experimento secundário mecanístico do princípio III, condições
  (a)–(e).
- **Comparação e resumo (US‑073)**: leitura dos registros selados da 011 e da 010, sem novo treino
  delas.
- **Exposição declarada**: o Test do CTU‑13 já foi lido pela 009 (outra tarefa), pela 010 e pela
  011 (a mesma visão e a mesma tarefa). A 018 lê o Test de novo, uma vez por experimento, só depois
  do protocolo congelado.

### In scope

- A RNN+MC da 010, sem nenhuma mudança de arquitetura, nas receitas `lr3e-4` e `lr1e-4`, nos
  mesmos L e seeds.
- Smoke de orçamento, grade, `freeze`, avaliação no Test, comparação com a 011, resumo, análise e
  gate 5.

### Out of scope

- Nova admissão, nova visão, novo conjunto de alvos ou outro dataset.
- Mudar a arquitetura da RNN+MC, inclusive a ablação de gradiente (Clarifications 2026‑10‑26).
- Retreinar a RNN da 011 ou a RNN+MC da 010.
- Outras taxas de aprendizado, mais seeds ou outro orçamento de epochs.

### Hypothesis handling

Para cada receita r ∈ {`lr3e-4`, `lr1e-4`} e L ∈ {256, 1 024, 4 096}:
- **Aprende**: PR‑AUC de Validation no conjunto do gate ≥ 0,99 em ≥ 2 de 3 seeds; uma seed que
  falhou não aprende (como na 010 e na 011).
- **L\*_MC(r)** e **L\*_RNN(r)**: o maior L em que o modelo aprende, ou nulo. Pela 011,
  L\*_RNN(`lr3e-4`) = L\*_RNN(`lr1e-4`) = 4 096.
- **Evidência positiva E(r, L)** (regra da 007): a RNN+MC(r) aprende em L, a RNN(r) não aprende em
  L, e a PR‑AUC de Test da RNN+MC(r) é estritamente maior que a da RNN(r) nas 3 seeds, pareadas por
  seed. Uma seed sem par não cumpre a condição.

Desfechos:
- **Melhora**: E(r, 256) nas duas receitas.
- **Piora**: L\*_MC(r) < L\*_RNN(r) nas duas receitas (L\* nulo conta como menor).
- **Não melhora**: nenhuma E(r, L) em nenhuma receita e em nenhum L, e L\*_MC(r) = L\*_RNN(r) nas
  duas receitas.
- **Misto**: qualquer outro caso, inclusive quando as condições de melhora e de piora valem ao
  mesmo tempo (a MC aprende em L = 256 onde a RNN não aprende, mas não chega ao L\* da RNN). A
  análise diz qual condição separou o caso dos três desfechos acima.

"Não melhora" exclui os outros dois por construção; só "melhora" e "piora" podem coincidir, e aí o
desfecho é misto.

O que cada desfecho implica (texto pré‑registrado):
- **Melhora**: com a mesma receita, o cache faz a RNN aprender em L = 256 onde ela não aprende e
  melhora o Test. A vantagem da 010 em L = 256 é do cache, não da receita. A síntese passa a ter um
  resultado positivo do cache sob comparação justa, ainda numa janela construída e sem separar
  memória de atalho de gradiente.
- **Não melhora**: com a mesma receita, o cache não muda o que a RNN aprende. A vantagem da 010 em
  L = 256 dependia da receita com lr 1e‑3.
- **Piora**: com as receitas estáveis da RNN, o cache atrapalha a otimização da RNN.
- **Misto**: o efeito depende da receita ou do L; nenhuma conclusão geral sobre o cache.

O Test entra na regra só pela condição E(r, L). As demais diferenças de Test são reportadas por
seed e não decidem.

Limitações herdadas: as da 010 e da 011 (janela construída, com só o C&C e o alvo reais; 4 hosts
normais em Validation; Test já lido pela 009, 010 e 011; desenhos 2 e 3 da 010 e as receitas da 011
escolhidos depois de ver Validation; só duas taxas testadas). Acrescenta: (a) o desenho da 018 foi
motivado pelos resultados da 011 e da 012; (b) com 3 seeds, o critério "≥ 2 de 3" e a condição
"nas 3 seeds" mudam com uma seed; (c) a 018 não separa memória de atalho de gradiente no treino.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-1801**: A 018 MUST NOT modificar arquivos existentes; tudo em arquivos novos.
- **FR-1802**: A 018 MUST reutilizar a admissão da 009 (admission `ac911aa2…`, partition
  `6a320205…`, labels `58ed095d…`, preprocessor `908350c7…`) e a visão `cc_only` da 010 (targets
  `024b6b88…`), conferindo a identidade antes de treinar.
- **FR-1803**: Cada receita MUST diferir da RNN+MC da 010 (`grid010-L<L>`, modelo `rnn_mc`) só na
  taxa de aprendizado: 3e‑4 em `lr3e-4` e 1e‑4 em `lr1e-4`. O resto é o da 010: arquitetura
  (hidden 128, 1 camada, dropout 0,1, segmento 64, gate 64, `rnn_mc_state_key_gate_v2`), AdamW,
  betas, eps, weight decay, clip de norma 1, 30 epochs, 256 batches por epoch, batch 128,
  amostragem e seleção.
- **FR-1804**: O treino MUST conferir, antes de começar, os selos dos registros da 011 (o resumo
  `29bf3323…`) e da 010 (a decisão do gate, a visão e o resumo `61f6df15…`).
- **FR-1805**: Os rótulos dos cenários de Test MUST continuar indisponíveis até o protocolo
  congelado de cada experimento; o Test é avaliado uma vez por experimento.
- **FR-1806**: A comparação MUST ler os registros da 011 e da 010 só depois de conferir os selos, e
  MUST NOT reabrir o Test da 011 nem o da 010.
- **FR-1807**: Cada run MUST registrar estado, motivo de falha e a PR‑AUC de Validation por epoch.
- **FR-1808**: As métricas de Test MUST incluir Precision, Recall, F1, FPR, matriz, PR‑AUC e
  ROC‑AUC, por cenário e no agregado, como na 011.
- **FR-1809**: O resumo MUST aplicar a regra de Hypothesis handling sem parâmetro livre e gravar,
  por receita e L, as seeds que aprendem em cada modelo, os L\*, cada E(r, L) com as diferenças de
  Test por seed, e o desfecho.
- **FR-1810**: A grade roda na L4 do Colab pelo notebook da feature, como na 010 e na 011.

### Scientific and Methodological Requirements

- **MR-1801 — Comparação justa**: a RNN+MC(r) e a RNN(r) da 011 compartilham visão, alvos, seeds,
  receita, orçamento de batches de Train por epoch, tamanho de batch, seleção (melhor PR‑AUC de
  Validation, empate na epoch mais cedo) e avaliação. A única diferença é o cache, com os campos
  da 010. A inicialização compartilha o backbone por seed, como na 006 e na 010.
- **MR-1802 — Causalidade**: a mesma visão causal da 010, sem mudança.
- **MR-1803 — Pré‑registro**: as receitas, as hipóteses e a regra de decisão ficam fixadas na spec
  antes de qualquer número da 018.
- **MR-1804 — Test**: o Test de cada experimento só é lido depois do `freeze`, uma vez, com o acesso
  registrado antes da leitura.
- **MR-1805 — Reprodutibilidade**: configuração externa, seeds, versões, device, checkpoints e
  registros selados como na 011; o resumo é reproduzível localmente a partir dos registros
  importados.

### Key Entities

- **Experimento da 018**: `(receita, L)`, com 3 runs da RNN+MC, protocolo congelado, uma avaliação
  do Test e a comparação com a RNN(r) da 011 no mesmo L.
- **Resumo da 018**: por receita e L, as seeds que aprendem (RNN+MC e RNN da 011), os L\*, a
  evidência positiva, as diferenças de Test por seed e o desfecho.
- **Referências seladas**: o resumo e os registros da 011 por receita e L; a decisão do gate, a
  visão e o resumo da 010.

### Required Verification

- Teste de que cada perfil final difere de `grid010-L<L>` só na taxa de aprendizado e nos campos
  operacionais, e de `stab011-<r>-L<L>` só nos campos do modelo e do cache.
- Teste da regra com registros sintéticos para os quatro desfechos e para os casos de borda
  (seed falha, empate de Test, L\* nulo).
- Teste de que a comparação recusa um registro da 011 ou da 010 com selo inválido.
- Teste de que nenhum rótulo de Test é lido antes do protocolo congelado (o mesmo da 011).
- Smoke de desenvolvimento na fixture, ponta a ponta, sem resultado.

## Success Criteria *(mandatory)*

- **SC-1801**: As receitas, as hipóteses e a regra ficam registradas na spec antes de qualquer
  treino.
- **SC-1802**: Os 18 runs terminam com estado registrado, e o resumo reporta por receita e L as
  seeds que aprendem nos dois modelos, inclusive resultados nulos ou negativos.
- **SC-1803**: A análise decide entre melhora, não melhora, piora e misto pela regra
  pré‑registrada, sem regra nova depois dos números.
- **SC-1804**: O resumo é reproduzido localmente, byte a byte no hash, a partir dos registros
  importados.
- **SC-1805**: Nenhum arquivo existente aparece modificado nos commits da 018.

## Assumptions

- A admissão da 009 está no Drive (`prepared/ctu009-admitted.tar`) e é restaurável; os registros
  da 010 estão em `results/ctu010/design3/` e os da 011 em `results/ctu011/`.
- O pacote da 011 serve de base, com o modelo trocado para `rnn_mc` e os campos do cache da 010.
- Custo: 9 runs por receita, 18 no total. Pela 011 e pelo custo relativo do cache (cerca de 2,5% de
  throughput em L = 4 096 na RNN), são cerca de 1,7 h por receita e cerca de 3,5 h de L4 no total.
- O Test é reutilizado, com a exposição declarada.
