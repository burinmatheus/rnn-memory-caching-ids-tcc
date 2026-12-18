# Feature Specification: Controle de estabilidade de otimização no CTU‑13 — a RNN sem cache com treino estabilizado

**Feature Branch**: `main`, a branch observada na criação. A identificação da feature não
depende da branch.

**Feature Directory**: `specs/011-ctu13-rnn-stability`

**Created**: 2026-10-15

**Status**: Pré‑registro com as clarificações resolvidas em 2026‑10‑15. Nenhum código, configuração,
treino ou avaliação desta feature existe. Os dados, a visão e os registros da RNN+MC são os da
010 (desenho 3), já selados e importados em `results/ctu010/design3/`.

**Restrição do pesquisador (mesmo precedente da 006 a 010)**: tudo o que a 011 produz fica em
diretórios e arquivos novos. Nenhum arquivo existente é alterado, inclusive `.specify/feature.json`
e `CLAUDE.md`.

**Input**: User description: "Feature 011 — controle de estabilidade de otimização no CTU‑13
(desenho 3 da 010). Pergunta: a vantagem da RNN+MC na 010 vem do alcance da memória ou só de
treino mais estável? Repetir a grade da 010 só para a RNN sem cache, com treino estabilizado, na
mesma admissão, na mesma visão `cc_only`, nos mesmos L e seeds, com o mesmo critério 'aprende', e
comparar com os registros selados da RNN+MC da 010."

**Contexto**:
- **010, desenho 3**: com o C&C real como única pista distante, a RNN+MC aprende (PR‑AUC de
  Validation ≥ 0,99 em ≥ 2 de 3 seeds) em L = 256, 1 024 e 4 096 (L\* = 4 096). A RNN sem cache
  não aprende em nenhum L (L\* nulo). H‑B′ verdadeira, evidência positiva em L = 256 (gate 5
  aceito em 2026‑10‑15).
- **A instabilidade da RNN sem cache**: oscila muito entre epochs (0,9993 → 0,8843 na seed 43
  em L = 1 024). Falhou 2 vezes em 9 com gradiente não finito (`non_finite`), em L = 1 024
  (seed 44, epoch 29, depois de chegar a 0,9906) e em L = 4 096 (seed 42, epoch 27, melhor
  0,9898). A MC, com a mesma receita (AdamW, lr 1e‑3, clip de norma 1, 30 epochs), não falhou.
- **Pergunta da 011**: se a RNN sem cache for treinada de forma estável, ela passa a aprender em
  L longo? Se sim, a vantagem da 010 era estabilidade de otimização. Se não, era alcance da
  memória.

**Desenho em uma frase**: a grade da 010 só com a RNN sem cache, numa ou mais receitas de treino
estabilizado, na mesma visão e nos mesmos alvos, comparada com os registros selados da RNN+MC e
da RNN da 010.

**Predições registradas antes de qualquer número da 011**:
- Uma receita estável deve eliminar as falhas `non_finite` e reduzir as quedas entre epochs.
- Sem predição forte sobre L\*. Os dois casos da 010 que chegaram perto (0,9906 e 0,9898) sugerem
  que a RNN estável pode aprender em L = 1 024. Em L = 4 096 não há indício.

## Clarifications

### Session 2026-10-15

Decisões do pesquisador antes de qualquer código ou número da 011:
- Q: Quais receitas de treino estabilizado? → A: **duas receitas**, `lr3e-4` e `lr1e-4`. As duas
  usam AdamW, 30 epochs e clip de norma 1, e o resto é igual ao da 010.
- Q: Incluir uma receita com mudança de arquitetura (por exemplo, LayerNorm no estado)? → A:
  **Não**, só otimização. A RNN fica idêntica à da 010.
- Q: Treinar também a RNN+MC com a receita estabilizada? → A: **Não**. A comparação é com a
  RNN+MC selada da 010, e a diferença de receita fica como limitação (b).

Consequências fixadas aqui:
- **Grade**: RNN sem cache em 2 receitas × L ∈ {256, 1 024, 4 096} × seeds 42–44, ou seja, 18
  runs em 6 experimentos, com uma avaliação do Test por experimento.
- **L\*_RNNest**: o maior L\* entre as receitas válidas ("de fato estáveis"). A regra vale para
  as duas receitas e não se escolhe uma receita depois dos números.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - US-051 — RNN sem cache com treino estabilizado (Priority: P1)

Como pesquisador, quero treinar a RNN sem cache na visão `cc_only` da 010 com uma receita de
treino estável. Assim, uma falha da RNN em L longo não pode mais ser atribuída à otimização.

**Why this priority**: é a pergunta da feature; sem isso a ressalva 8 da 010 continua aberta.

**Independent Test**: numa fixture, verificar que a configuração da receita estabilizada difere
da 010 só nos parâmetros de treino declarados. A arquitetura, a visão, os alvos, as seeds, o
orçamento de batches e a seleção devem ser os mesmos. Verificar também que nenhum rótulo de Test
é lido antes do protocolo congelado.

**Acceptance Scenarios**:

1. **Given** a admissão da 009 e as visões da 010, **When** a visão é reconstruída, **Then** os
   hashes de visão e de alvos são os da 010 (`024b6b88…`).
2. **Given** a receita estabilizada, **When** os runs terminam, **Then** cada run registra o
   estado (`selected`, `completed` ou `failed`), o motivo de falha e a PR‑AUC de Validation por
   epoch.
3. **Given** a RNN e a RNN+MC da 010, **When** a configuração da 011 é comparada com a delas,
   **Then** a única diferença com a RNN da 010 está nos parâmetros de treino declarados.

### User Story 2 - US-052 — Comparação com os registros selados da 010 (Priority: P1)

Como pesquisador, quero comparar o L\* da RNN estabilizada com o da RNN+MC e o da RNN da 010,
sem retreinar a 010, para decidir entre estabilidade e alcance.

**Independent Test**: a comparação lê os registros da 010 só pelos selos, recusa qualquer
registro com selo inválido e não reabre o Test da 010.

**Acceptance Scenarios**:

1. **Given** os registros da 010 importados, **When** a comparação roda, **Then** confere os
   selos e a identidade de admissão e de visão antes de ler qualquer número.
2. **Given** os L\* das três famílias, **When** as hipóteses são avaliadas, **Then** o resultado
   (estabilidade, alcance ou intermediário) segue a regra pré‑registrada.

### User Story 3 - US-053 — Análise pré‑registrada (Priority: P2)

A análise reporta o L\* por receita, as falhas, a estabilidade entre epochs, a comparação com a
010 e o Test, e as limitações, inclusive se o resultado for nulo.

### Edge Cases

- **A receita estável não aprende nem em L = 256**: a RNN fica pior que na 010 (por exemplo, por
  aprender devagar demais). Isso é "subajuste", não "alcance"; a análise reporta e o resultado é
  inconclusivo para a pergunta.
- **Falhas `non_finite` persistem**: contam como "não aprende", como na 010; a análise reporta o
  número e a melhor PR‑AUC antes da falha.
- **Empate parcial**: a RNN estável aprende em L = 1 024, mas não em L = 4 096. É o resultado
  intermediário (ver Hypothesis handling).
- **Registro da 010 ausente ou com selo inválido**: a comparação para; nada é recalculado.

## Scientific Context & Scope *(mandatory)*

### Research contribution

Fecha a ressalva 8 da 010. Se a RNN estabilizada não aprender em L longo, a vantagem da RNN+MC na
010 não se explica por estabilidade: é alcance da memória, com evento real. Se aprender, o efeito
da 010 vira um efeito de otimização, e o cache não estende a distância aprendida neste desenho.

### Experiment classification

- **Smoke de orçamento**: desenvolvimento, nunca resultado.
- **Grade estabilizada (US‑051)**: experimento final, RNN sem cache em L ∈ {256, 1 024, 4 096} ×
  seeds 42–44 em cada uma das duas receitas (18 runs).
- **Comparação (US‑052)**: leitura dos registros selados da 010, sem novo treino da 010.
- **Exposição declarada**: o Test do CTU‑13 já foi lido pela 009 (outra tarefa) e pela 010 (a
  mesma visão e a mesma tarefa). A 011 lê o Test de novo, uma vez por experimento, só depois do
  protocolo congelado.

### In scope

- Duas receitas de treino estabilizado para a RNN sem cache (`lr3e-4` e `lr1e-4`), nos mesmos L
  e seeds.
- Smoke de orçamento, grade, `freeze`, avaliação no Test, comparação com a 010, análise e gate 5.

### Out of scope

- Nova admissão, nova visão, novo conjunto de alvos ou outro dataset.
- Mudar a arquitetura da RNN (por exemplo, LayerNorm no estado ou outro tipo de célula)
  (Clarifications 2026‑10‑15).
- Retreinar a RNN+MC (Clarifications 2026‑10‑15).

### Hypothesis handling

Sejam L\*_MC = 4 096 (010), L\*_RNN010 = nulo (010) e L\*_RNNest o maior L\* entre as receitas
válidas. "Aprende" é PR‑AUC de Validation no conjunto do gate
≥ 0,99 em ≥ 2 de 3 seeds, e uma seed que falhou não aprende (como na 010).

- **H‑S (estabilidade explica)**: L\*_RNNest = L\*_MC = 4 096. A vantagem da 010 era
  estabilidade.
- **H‑R (alcance explica)**: L\*_RNNest < L\*_MC e a receita estabilizada é de fato estável. A
  vantagem da 010 era alcance da memória.
- **Receita válida ("de fato estável")**: nenhuma falha `non_finite` nas 9 runs da receita, e a
  RNN aprende em pelo menos um L. Se nenhuma das duas receitas for válida, o resultado é
  inconclusivo.
- **Intermediário**: a RNN estável aprende em L = 1 024, mas não em L = 4 096. A análise reporta
  que a estabilidade explica parte do efeito e o alcance explica o restante.
- **Test**: reportado por seed, com as diferenças pareadas contra a RNN+MC da 010. Não decide
  hipótese.

Limitações herdadas: as da 010 (janela construída; 4 hosts normais em Validation; Test já lido
pela 009 e pela 010; os desenhos 2 e 3 da 010 escolhidos após Validation). Acrescenta: (a) a
receita estabilizada é escolhida depois de ver a instabilidade da 010; (b) se a RNN+MC não for
retreinada, o par fica com receitas diferentes.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-1101**: A 011 MUST NOT modificar arquivos existentes; tudo em arquivos novos.
- **FR-1102**: A 011 MUST reutilizar a admissão da 009 (admission `ac911aa2…`, partition
  `6a320205…`, labels `58ed095d…`) e a visão `cc_only` da 010 (targets `024b6b88…`), conferindo a
  identidade antes de treinar.
- **FR-1103**: As duas receitas MUST diferir da RNN da 010 só na taxa de aprendizado: 3e‑4 em
  `lr3e-4` e 1e‑4 em `lr1e-4`. O resto da configuração de treino e de modelo é o da 010: AdamW,
  betas, eps, weight decay, clip de norma 1, 30 epochs, 256 batches por epoch, batch 128,
  amostragem e seleção.
- **FR-1104**: Os rótulos dos cenários de Test MUST continuar indisponíveis até o protocolo
  congelado de cada experimento; o Test é avaliado uma vez por experimento.
- **FR-1105**: A comparação MUST ler os registros da 010 só depois de conferir os selos, e MUST
  NOT reabrir o Test da 010.
- **FR-1106**: Cada run MUST registrar estado, motivo de falha e a PR‑AUC de Validation por
  epoch, para medir a estabilidade.
- **FR-1107**: As métricas MUST incluir Precision, Recall, F1, FPR, matriz, PR‑AUC e ROC‑AUC, por
  cenário e no agregado.
- **FR-1108**: A grade roda na L4 do Colab pelo notebook da feature, como na 010.

### Scientific and Methodological Requirements

- **MR-1101 — Comparação justa**: o orçamento de batches de Train por epoch, o tamanho de batch,
  a seleção (melhor PR‑AUC de Validation, empate na epoch mais cedo) e as seeds são os da 010.
  As duas receitas usam os mesmos 30 epochs.
- **MR-1102 — Causalidade**: a mesma visão causal da 010, sem mudança.
- **MR-1103 — Pré‑registro**: as receitas, as hipóteses e a regra de decisão ficam fixadas na
  spec antes de qualquer número da 011.

## Success Criteria *(mandatory)*

- **SC-1101**: As receitas e as hipóteses ficam registradas na spec antes de qualquer treino.
- **SC-1102**: A grade reporta, por receita, L\*, o número de falhas e a estabilidade entre
  epochs (a maior queda de PR‑AUC de Validation por run), inclusive resultados nulos.
- **SC-1103**: A análise decide entre H‑S, H‑R, intermediário e inconclusivo pela regra
  pré‑registrada, sem regra nova depois dos números.
- **SC-1104**: Nenhum arquivo existente aparece modificado nos commits da 011.

## Assumptions

- A admissão da 009 está no Drive (`prepared/ctu009-admitted.tar`) e é restaurável, e os
  registros da 010 estão em `results/ctu010/design3/`.
- A arquitetura da RNN (hidden 128, 1 camada, dropout 0,1), a visão, os alvos, as seeds e a
  seleção são os da 010.
- Custo: 9 runs por receita, 18 no total. Pelas taxas do smoke da 010 numa L4, são cerca de
  1,6 h por receita e cerca de 3 h no total.
- O Test é reutilizado, com a exposição declarada.
