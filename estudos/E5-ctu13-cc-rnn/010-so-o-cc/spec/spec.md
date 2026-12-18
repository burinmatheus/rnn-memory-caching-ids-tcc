# Feature Specification: Controle de evidência esparsa no CTU‑13 — o C&C como única pista distante

**Feature Branch**: `main`, a branch observada na criação. A identificação da feature não
depende da branch.

**Feature Directory**: `specs/010-ctu13-sparse-evidence`

**Created**: 2026-10-09

**Status**: Pré‑registro com as clarificações resolvidas em 2026‑10‑09; desenho 2 (visão
mascarada) depois da parada do desenho 1 (ver Clarifications). Nenhum código, configuração, treino ou avaliação desta
feature existe. Os dados são os já admitidos na 009 (o Test do CTU‑13 já foi aberto pela etapa 2
da 009, ver Exposição).

**Restrição do pesquisador (mesmo precedente da 006 a 009)**: tudo o que a 010 produz fica em
diretórios e arquivos novos. Nenhum arquivo existente é alterado, inclusive `.specify/feature.json`
e `CLAUDE.md`.

**Input**: User description: "Controle de evidência esparsa no CTU‑13: montar a janela só com
tráfego ambíguo, por exemplo removendo os flows de bot exceto o C&C. A única pista passa a ser o
C&C a d posições. Seria uma feature nova, pré‑registrada, e semi‑real: C&C e tráfego reais, mas a
janela é construída."

**Contexto**:
- **007 (probe plantado)**: com a evidência única e distante, o cache estendeu a distância que a
  GRU aprende (L\* de 256 para 4 096).
- **009 (CTU‑13)**: o gate passou, mas GRU e RNN, com ou sem cache, ficaram perfeitas a partir de
  L = 64. O rótulo é do host e a janela do bot está cheia de flows característicos do próprio
  bot, a poucas posições do alvo. A evidência distante (o C&C) nunca foi necessária.
- **Pergunta da 010**: se a janela do host contiver só tráfego ambíguo e o C&C for a única pista
  que distingue o bot, a GRU aprende essa dependência à distância real em que o C&C aparece? E o
  cache estende essa distância, como no probe?

**Desenho em uma frase**: as sequências da 009, com uma **visão esparsa** do histórico de cada
host, que remove os flows rotulados do próprio host (os do bot sem C&C e os normais) e mantém só
o contexto e o C&C; o alvo entra como último elemento. Uma **ablação** remove também o C&C, para
provar que o contexto sozinho não vaza o rótulo.

**Predições registradas antes de qualquer número da 010**:
- **Ablação**: sem predição forte. O contexto do bot (`To-Botnet`, fundo que conversa com o bot)
  pode ser distinto do de um host normal; se for, a ablação reprova e a feature encerra.
- **Com o C&C**: se a ablação passar, a separação depende do C&C, e L\* deve acompanhar a
  distância esparsa até ele. Se o cache estender L\*, o resultado da 007 se reproduz em tráfego
  real.

## Clarifications

### Session 2026-10-09

Decisões do pesquisador antes de qualquer código ou número da 010:
- Q: Limite de vazamento da ablação? → A: ROC‑AUC de Validation no conjunto do gate ≤ 0,60 em
  pelo menos 2 de 3 seeds, **em cada L da ablação**.
- Q: Qual par na grade? → A: **RNN vs RNN+MC** (`rnn`, `rnn_mc`, `rnn_mc_state_key_gate_v2`,
  segmento 64, gate 64). Por coerência, a ablação e o teto também usam a RNN.
- Q: Reutilizar o Test do CTU‑13 já lido pela 009? → A: Sim, com a exposição declarada
  (limitação 8).

Consequências fixadas aqui:
- **Ablação**: RNN em L ∈ {64, 1 024, 4 096} × seeds 42–44 (9 runs). L = 64 pega vazamento de
  curto alcance; 1 024 e 4 096, de longo.
- **Teto**: RNN em L = 1 × seeds 42–44 (3 runs), na visão esparsa.
- **Grade**: RNN vs RNN+MC em L ∈ {256, 1 024, 4 096} × 3 seeds (18 runs), na visão esparsa.
- **Alvos de treino e de avaliação**: só o conjunto do gate (bot sem C&C contra normal, em DNS,
  HTTP e HTTPS), para que o alvo seja sempre um flow ambíguo.

Emenda do pesquisador, 2026‑10‑09, durante a implementação e antes de qualquer número da 010:
- **Problema**: a janela da ablação termina no próprio alvo, e o alvo sozinho já dá ROC‑AUC
  0,70–0,71 em L = 1 (teto da 009, §3 da análise). O limite absoluto ≤ 0,60 reprovaria H‑V por
  construção, mesmo sem vazamento algum pelo contexto.
- **Q**: Como corrigir H‑V? → **A**: relativo ao L = 1. Em cada L da ablação, o ROC‑AUC de
  Validation no conjunto do gate é ≤ ROC‑AUC do `ceiling010-L1` com a mesma seed + 0,05, em pelo
  menos 2 de 3 seeds (seed que falhou não conta). A janela da ablação continua igual à da grade
  menos o C&C; H‑V mede se o contexto sem C&C acrescenta separação além do alvo.
- **Elegibilidade (detalhe de implementação, R‑02)**: contada nas entradas de contexto (classe
  −1) antes do alvo no bloco, a contagem da ablação, que nunca excede a da visão esparsa; assim os
  alvos são os mesmos nas duas visões e em todo L.

### Session 2026-10-09 — Redesenho (desenho 2: visão mascarada)

**O que já se viu antes do redesenho** (só Train e Validation; nenhum modelo treinado, nenhuma
métrica de modelo, nenhum rótulo de Test; registros em `results/ctu010/diagnostics/`, commit
`4872bdc`): a visão esparsa do desenho 1 parou em `INSUFFICIENT_TARGETS` (plano R‑02).
- **Histórico curto**: depois da remoção, os bots têm em mediana 107 (Train) e 37 (Validation)
  entradas de contexto antes do alvo; os normais de Validation, no máximo 61. Nenhum alvo positivo
  com 4 095; nenhum negativo de Validation nem com 63.
- **C&C colado no alvo**: sem filtro de elegibilidade, a distância esparsa até o C&C tem mediana 2
  (Train) e 1 (Validation; máximo 6). A distância de 64 da 009 vinha dos flows do próprio bot.

**Decisão do pesquisador**: redesenhar (em vez de encerrar). O desenho 1 fica registrado como
parada, sem gate.

**Desenho 2 — visão mascarada**:
- A janela é a da 009: as L − 1 entradas anteriores do histórico do host no bloco, nas posições
  reais, seguidas do alvo.
- Os flows rotulados do próprio host (classes 0 e 1) viram um **token neutro** (todas as features
  zeradas e uma feature `placeholder` = 1), com a mesma regra para bots e normais. Contexto (−1) e
  C&C (2) mantêm as features reais; as entradas reais têm `placeholder` = 0.
- **Ablação mascarada**: também o C&C vira token. As duas visões têm os mesmos tokens nas mesmas
  posições e diferem só no conteúdo do C&C, que é exatamente a pista em teste.
- **Alvos**: os da 009 (pelo menos 4 095 entradas anteriores no bloco) no conjunto do gate; a
  mesma cobertura da 009 (Validation: 100 839 positivos e 17 709 negativos).
- **Distância**: a da 009 (posições até o C&C mais recente do host). H‑F e H‑G são, portanto,
  conhecidas antes do gate (mediana 64, alcance 0,984 na 009) e declaradas como tal; o gate novo
  depende de H‑V e H‑E.
- **Gate, modelos, L, seeds e Test**: sem mudança (H‑V relativa a L = 1 com margem 0,05; H‑E;
  ablação RNN em L ∈ {64, 1 024, 4 096}; teto RNN em L = 1; grade RNN vs RNN+MC em
  L ∈ {256, 1 024, 4 096}; Test da 009 reutilizado). Os nomes dos experimentos se mantêm; os
  finais exigem a visão do desenho 2 (`masked_ablation` na ablação; `masked` no teto e na grade).

**Risco declarado**: o padrão dos tokens (densidade e posições dos flows do próprio host) difere
entre bot e normal e pode carregar o rótulo sem o C&C. É isso que a ablação mascarada mede; se
vazar (H‑V falsa), a 010 encerra como "não testável".

**Predição registrada antes de qualquer número do desenho 2**: sem predição forte para a ablação.
O ritmo do próprio host é informativo em tráfego de botnet, e a ablação pode vazar.

### Session 2026-10-09 — Segundo redesenho (desenho 3: só o C&C real)

**O que já se viu** (só Validation; nenhum rótulo de Test; commit `f3690ac`, registros em
`results/ctu010/` no Drive): no desenho 2, o teto em L = 1 deu PR‑AUC 0,940 / 0,937 / 0,936, e a
ablação mascarada (sem C&C) deu 0,930 / 0,918 / 0,926 em L = 64, 0,979 / 0,973 / 0,978 em
L = 1 024 e 0,998 / 0,998 / 0,998 em L = 4 096. O contexto real (inclusive os flows `To-Botnet`)
e o padrão dos tokens identificam o bot sem o C&C: vazamento. A evidência selada do desenho 2 é
gravada na sua própria raiz de resultados, só como registro.

**Decisão do pesquisador**: ajustar para poder testar (desenho 3), em vez de encerrar.

**Desenho 3 — só o C&C real**:
- A janela é a da 009, nas posições reais. Toda entrada vira o token neutro, **inclusive o
  contexto**, exceto os flows de C&C (classe 2), que mantêm as features reais. O alvo entra com
  as features reais.
- **Ablação**: o C&C também vira token; toda entrada antes do alvo é o mesmo token, então a
  ablação só pode ver o alvo (H‑V passa por construção, e é medida mesmo assim).
- Alvos, distâncias (mediana 64; alcance 0,984), gate, modelos, L, seeds e Test: sem mudança.
- Os nomes dos experimentos se mantêm, numa raiz de resultados própria
  (`results/ctu010/design3/`); os finais exigem `cc_only_ablation` (ablação) e `cc_only` (teto e
  grade).

**O que muda na pergunta**: o fundo real some. A 010 passa a medir se a RNN lembra um evento real
e único (o C&C) à distância real em que ele aparece no CTU‑13, e se o cache estende essa
distância. É a pergunta da 007 com evento e distâncias reais, não mais "tráfego ambíguo real em
volta". Limitação (11) declarada.

**Predição registrada antes de qualquer número do desenho 3**: como 82 % dos positivos têm o C&C
a menos de 256 posições, a RNN deve passar de 0,94 já em L = 256; chegar a 0,99 depende dos
positivos com o C&C longe (9 % além de 1 024), e é aí que o cache poderia ajudar.

### Session 2026-10-09 — Evidência do gate (antes de qualquer acesso ao Test)

- **Desenho 2** (`results/ctu010/gate-evidence.json`, evidence `4058f04f…`): `fails` por H‑V
  (vazamento). Registro apenas; nenhuma grade.
- **Desenho 3** (`results/ctu010/design3/gate-evidence.json`, evidence `346b3baa…`): `passes`.
  - **H‑E (teto, L = 1)**: PR‑AUC 0,9397 / 0,9370 / 0,9360 (seeds 42 / 43 / 44), abaixo de 0,99;
    ROC‑AUC 0,7399 / 0,7332 / 0,7303. Em L = 1 a janela é só o alvo, então o teto é idêntico ao
    do desenho 2 (conferido).
  - **H‑V (ablação só com tokens)**: ROC‑AUC 0,6776 / 0,6760 / 0,6753 (L = 64), 0,7366 / 0,7266 /
    0,7259 (L = 1 024), 0,7366 / 0,7268 / 0,7239 (L = 4 096); excesso sobre L = 1 entre −0,062 e
    −0,003, dentro da margem de 0,05 nas 3 seeds em todo L.
  - **H‑F**: mediana da distância até o C&C 64. **H‑G**: alcance em 4 096 de 0,9835.
- **Decisão do pesquisador**: **aprovado** (desenho 3). `gate-decision.json` em
  `results/ctu010/design3/`, decision_sha256 `b5b3852da8545516ab6269f49495a6540771a8d881065288067d7aa0cacd3a4b`
  (evidence `346b3baa…`), fixado nos perfis `grid010-L{256,1024,4096}`. A grade RNN vs RNN+MC roda
  na visão `cc_only`; o Test é lido uma vez por experimento, depois do protocolo congelado.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - US-047 — Visão esparsa sem vazamento (Priority: P1)

Como pesquisador, quero janelas por host em que a única diferença sistemática entre bot e normal
seja o C&C. Assim, qualquer separação acima do acaso vem da memória do C&C.

**Why this priority**: sem isso o teste repete a 009.

**Independent Test**: numa fixture, verificar que a visão esparsa remove os flows rotulados do
próprio host (classes 0 e 1, exceto o alvo), mantém contexto e C&C, e que a variante de ablação
remove também o C&C; e que nenhum rótulo de Test é lido antes da avaliação final.

**Acceptance Scenarios**:

1. **Given** o histórico de um host, **When** a visão esparsa é montada, **Then** só restam
   flows de contexto (classe −1) e de C&C (classe 2) antes do alvo, na ordem causal original.
2. **Given** a variante de ablação, **When** é montada, **Then** só restam flows de contexto
   antes do alvo.
3. **Given** um host bot e um host normal, **When** as janelas são montadas, **Then** a regra de
   remoção é a mesma para os dois (simetria).

### User Story 2 - US-048 — Gate: ablação, teto e distâncias esparsas (Priority: P1)

Como pesquisador, quero saber antes da comparação com cache se (i) o contexto sozinho não
separa, (ii) o flow isolado não basta e (iii) o C&C está a uma distância relevante e alcançável
na visão esparsa.

**Independent Test**: com os cenários de desenvolvimento, medir as distâncias esparsas, treinar a
GRU na ablação e na visão esparsa em L = 1 e nos L longos, e registrar a decisão do gate antes de
qualquer avaliação no Test.

**Acceptance Scenarios**:

1. **Given** a visão de ablação, **When** a GRU é treinada no maior L, **Then** a métrica de
   Validation no conjunto do gate fica registrada por seed (condição de vazamento).
2. **Given** a visão esparsa, **When** as distâncias são medidas, **Then** a análise reporta a
   distribuição das posições até o C&C mais recente e o alcance.
3. **Given** as condições, **When** os números estão disponíveis, **Then** a decisão é registrada
   na spec antes de qualquer avaliação no Test.

### User Story 3 - US-049 — Par com e sem cache na visão esparsa (Priority: P2)

Como pesquisador, quero a grade com e sem cache, com os controles da 007, na visão esparsa.

**Independent Test**: os runs terminam, o protocolo é congelado e o Test é avaliado uma vez por
experimento.

### User Story 4 - US-050 — Análise pré‑registrada (Priority: P2)

A análise reporta a ablação, as distâncias esparsas, o teto, L\* por modelo, H‑B′, as limitações
e a comparação com a 007 e a 009, inclusive se o resultado for nulo.

### Edge Cases

- **Vazamento pelo contexto**: a ablação separa → a feature encerra como "não testável".
- **C&C raro**: alvos sem C&C anterior na visão esparsa ficam sem evidência e contam como fora do
  alcance, como na 008 e na 009.
- **Histórico esparso curto**: a remoção encurta os históricos; a elegibilidade (≥ L − 1
  anteriores) é medida na visão esparsa e registrada.
- **Alvo com sinal próprio**: o flow alvo do bot ainda tem sinal intrínseco (ROC‑AUC 0,70 em L = 1
  na 009); isso entra no teto, não é removido.

## Scientific Context & Scope *(mandatory)*

### Research contribution

É o elo entre o probe plantado (007) e os dados reais (009): a dependência continua real (o C&C
e o contexto vêm do tráfego capturado), mas a janela é construída para que a evidência distante
seja a única pista. Se o cache estender L\* aqui, o efeito da 007 se mantém em tráfego real com
evidência esparsa; se não, o efeito fica restrito ao probe.

### Experiment classification

- **Visão esparsa e ablação (US‑047)**: transformação pré‑registrada das sequências da 009, sem
  nova admissão.
- **Gate (US‑048)**: experimento final de viabilidade, só em desenvolvimento.
- **Grade (US‑049)**: experimento final do par com e sem cache, condicionado ao gate.
- **Exposição declarada**: o Test do CTU‑13 (cenários 2, 4, 7, 13) já foi lido uma vez em cada
  experimento da etapa 2 da 009, com outra tarefa (janela completa). A 010 lê de novo os rótulos de
  Test, com a visão esparsa, e declara essa reutilização.

### In scope

- A visão esparsa e a ablação sobre a admissão, a partição e os rótulos da 009.
- Distâncias esparsas, ablação, teto e gate; a grade com e sem cache; a análise e o gate 5.

### Out of scope

- Nova aquisição ou admissão do CTU‑13.
- Mudar o conjunto do gate, a partição ou o mapa de rótulos da 009.

### Hypothesis handling

- **H‑V (sem vazamento)**: na ablação, o ROC‑AUC de Validation no conjunto do gate é ≤ o ROC‑AUC
  de L = 1 na visão esparsa (mesma seed) + 0,05, em pelo menos 2 de 3 seeds, em cada L da
  ablação (emenda de 2026‑10‑09; o registro original era ≤ 0,60).
- **H‑E (espaço para memória)**: na visão esparsa, L = 1 tem PR‑AUC < 0,99 em pelo menos 2 de 3
  seeds.
- **H‑F (distância)**: mediana da distância esparsa até o C&C ≥ 64.
- **H‑G (alcance)**: pelo menos metade dos alvos positivos do gate com o C&C a até 4 096.
- **H‑B′**: L\*_cache > L\*_base, ou o mesmo L\* com menos epochs nas três seeds; "aprende" =
  PR‑AUC ≥ 0,99 em ≥ 2 de 3 seeds (como na 009).
- **Evidência positiva**: a regra da 007.

Limitações: as da 009, mais (7) a janela é construída e não é a que um detector veria em produção;
(8) a reutilização do Test da 009.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-1001**: A 010 MUST NOT modificar arquivos existentes; tudo em arquivos novos.
- **FR-1002**: A 010 MUST reutilizar o diretório admitido da 009 com a identidade conferida
  (admission `ac911aa2…`, partition `6a320205…`, labels `58ed095d…`).
- **FR-1003**: A visão esparsa MUST remover, do histórico de todo host, os flows de classe 0 e 1
  (exceto o próprio alvo), mantendo os de classe −1 e 2 na ordem causal. A ablação MUST remover
  também os de classe 2. A regra MUST ser a mesma para bots e normais.
- **FR-1004**: Os rótulos dos cenários de Test MUST continuar indisponíveis até o protocolo
  congelado de cada experimento da grade; a visão esparsa dos cenários de Test é montada só na
  avaliação.
- **FR-1005**: Os alvos são os do conjunto do gate da 009 (DNS, HTTP, HTTPS; bot sem C&C contra
  normal), com elegibilidade medida na visão esparsa.
- **FR-1006**: O gate MUST reprovar se ocorrer qualquer uma: H‑V falsa; H‑E falsa; H‑F falsa;
  H‑G falsa. A decisão é registrada na spec antes do Test.
- **FR-1007**: A grade MUST seguir os controles da 007 (três seeds, orçamento fixo, seleção na
  Validation, protocolo congelado, uma avaliação do Test por experimento).
- **FR-1008**: As métricas MUST incluir Precision, Recall, F1, FPR, matriz, PR‑AUC e ROC‑AUC, por
  cenário e no agregado.

### Scientific and Methodological Requirements

- **MR-1001 — Causalidade**: a janela contém só flows anteriores ao alvo do mesmo host no mesmo
  cenário, na ordem original; a remoção não reordena.
- **MR-1002 — Vazamento**: a remoção usa rótulos dos flows do histórico; em Train e Validation
  isso já é permitido pela 009; no Test, só depois do protocolo congelado.
- **MR-1003 — Comparação justa**: os modelos de um par diferem só no cache.

## Success Criteria *(mandatory)*

- **SC-1001**: A ablação, o teto e as distâncias esparsas são registrados antes de qualquer Test.
- **SC-1002**: A decisão do gate fica na spec com os números.
- **SC-1003**: Se o gate passar, a grade reporta L\*, H‑B′ e a evidência positiva, inclusive nulos.
- **SC-1004**: Nenhum arquivo existente aparece modificado nos commits da 010.

## Assumptions

- A admissão da 009 está no Drive (`prepared/ctu009-admitted.tar`) e é restaurável.
- Arquitetura, segmento do cache (64), orçamento (30 epochs) e seeds são os da 007/009.
- O par da grade é RNN vs RNN+MC (Clarifications 2026‑10‑09).
