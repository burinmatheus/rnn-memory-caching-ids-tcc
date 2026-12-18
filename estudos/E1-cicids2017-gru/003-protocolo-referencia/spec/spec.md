# Feature Specification: Revisão do Protocolo de Referência (split por blocos, controle de contexto, métricas sem limiar, gate v2)

**Feature Branch**: `main` — branch observada na criação; identificação da feature independente da branch.

**Feature Directory**: `specs/003-reference-protocol-revision`

**Created**: 2026-09-13

**Status**: Implementada no código e nos perfis; execuções pendentes (smoke no Colab, probe
graduado, grade de L e treinos de referência). Nenhum Test real foi aberto antes ou durante
esta feature.

**Input**: Revisão da proposta e da solução realizada em 2026-09-13 sobre o estado validado
da feature 001 e da admissão da feature 002. A revisão identificou que o protocolo de
referência, como configurado, não conseguiria responder à pergunta de pesquisa, e propôs
dez ajustes. Esta feature registra e implementa esses ajustes como pré‑registro.

**Authority**: [Constituição v1.0.0](../../.specify/memory/constitution.md). Esta feature
emenda decisões da [feature 001](../001-reproducible-gru-mc-pipeline/spec.md) (R‑02, R‑04,
R‑05, R‑08, R‑09) sem alterar a constituição: nenhum MUST é dispensado.

## Clarifications

### Session 2026-09-13

- Q: A mudança de split viola o princípio I (mudanças após observar o Test)? → A: Não. O
  Test nunca foi aberto. O diagnóstico usou apenas o cronograma público do CICIDS2017 e os
  rótulos de Train e Validation já preparados; a partição Test não foi lida. Isso está
  declarado em [research.md](research.md) R‑01 e aqui, para preservar a alegação de Test
  intocado.
- Q: A revisão substitui o split global ou o mantém? → A: Substitui como protocolo
  primário. O split global permanece disponível como experimento secundário de
  generalização entre dias, se o orçamento permitir, sob a mesma implementação.
- Q: A v2 do gate substitui a v1? → A: A v2 passa a ser a referência; a v1 permanece
  implementada, testada e disponível em `configs/final/reference-gate-v1.json` como ablação.

## User Scenarios & Testing *(mandatory)*

O ator é o pesquisador responsável pelo TCC. P1 corrige o desenho experimental para que a
comparação meça o mecanismo e não a mudança de família de ataque entre partições; P2 dá ao
artigo as medidas e os controles que permitem interpretar o resultado.

### User Story 1 - US-015 — Split por blocos de tempo (Priority: P1)

Como pesquisador, quero que cada família de ataque do CICIDS2017 possa aparecer em Train,
Validation e Test, preservando a causalidade dentro de cada janela, para que a diferença
entre GRU e GRU + Memory Caching seja atribuível ao mecanismo.

**Why this priority**: sob o split global 70/15/15, Test continha apenas PortScan e DDoS,
famílias ausentes do Train, e a Validation tinha meio por cento de positivos, quase todos
Bot. O experimento mediria generalização entre famílias, não o efeito do Memory Caching.

**Independent Test**: preparar uma fonte construída com dois arquivos de minuto e conferir
que cada segmento de `segment_seconds` segue o padrão declarado a partir do primeiro rank
do arquivo, que nenhum grupo de simultaneidade é dividido, que nenhuma janela cruza
partição ou arquivo e que as proporções observadas ficam próximas ao padrão.

**Acceptance Scenarios**:

1. **Given** `split.strategy = blocked_temporal_segments_v1`, `segment_seconds = 300` e
   `pattern = [T,T,T,T,T,V,Te]`, **When** a preparação roda, **Then** cada flow recebe a
   partição do seu segmento e o manifesto registra segmentos por partição e proporções.
2. **Given** dois flows com o mesmo rank, **When** o split é calculado, **Then** ambos
   ficam na mesma partição, porque a partição é função apenas do rank dentro do arquivo.
3. **Given** um padrão sem alguma partição ou um segmento não positivo, **When** a
   configuração é lida, **Then** a preparação é recusada com erro explícito.
4. **Given** o mesmo conjunto de flows em ordem física diferente, **When** o split é
   repetido, **Then** os hashes de partição e do índice são idênticos.

### User Story 2 - US-016 — Controle sem contexto e grade de L (Priority: P1)

Como pesquisador, quero medir se o contexto contribui algo antes de interpretar o efeito
do Memory Caching, usando a mesma arquitetura com L igual a 1, 16 e 256.

**Why this priority**: features por flow do CICIDS2017 são quase separáveis sozinhas; sem
um controle sem contexto não há como saber se há espaço para o mecanismo atuar.

**Independent Test**: os perfis `reference-L1.json`, `reference-L16.json` e
`reference.json` validam com os mesmos controles e diferem apenas em L e no segmento; em L
igual a 1 o MC tem uma memória e reproduz a baseline até tolerância numérica.

**Acceptance Scenarios**:

1. **Given** os três perfis, **When** comparados, **Then** só `sequence.length` e
   `model.segment_size` diferem.
2. **Given** L igual a 1, **When** o MC processa uma janela, **Then** os pesos do gate são
   exatamente 1 e o logit iguala a baseline com o mesmo backbone.

### User Story 3 - US-017 — Probe graduado de cópia atrasada (Priority: P2)

Como pesquisador, quero um probe sintético em que pelo menos um modelo aprenda a tarefa em
L pequeno, e que gradue L até 256, para testar H1 em condições controladas.

**Why this priority**: o probe `delayed_bit_v1` deixou ambos os modelos no acaso e o gate
uniforme por construção; ele não discriminava nada.

**Independent Test**: gerar `delayed_copy_v1` e conferir que o rótulo de cada flow é o bit
D posições antes, com D igual a L menos 1, que todo flow a partir de D é alvo e que a
admissão só aceita o método da própria variante.

**Acceptance Scenarios**:

1. **Given** um bloco de n flows, **When** as janelas são construídas com stride 1,
   **Then** existem n menos L mais 1 janelas, cada uma com rótulo igual ao bit do primeiro
   flow da janela.
2. **Given** a mesma fonte, **When** a evidência declara o método `delayed_bit_v1`,
   **Then** a auditoria recusa a certificação.
3. **Given** um run MC selecionado, **When** inspecionado em Validation, **Then** o
   artefato reporta o peso médio por segmento e o valor uniforme 1 sobre N para comparação.

### User Story 4 - US-018 — Seleção e métricas sem limiar (Priority: P2)

Como pesquisador, quero selecionar por PR‑AUC em Validation, fixar o limiar ótimo de F1 em
Validation antes do freeze e reportar PR‑AUC, ROC‑AUC e as métricas nesse limiar no Test.

**Why this priority**: a seleção por F1 no limiar 0,5 escolheu um preditor degenerado no
probe; um limiar fixo em 0,5 não é um ponto de operação justificado.

**Acceptance Scenarios**:

1. **Given** `training.selection.metric = pr_auc`, **When** uma epoch termina, **Then** a
   seleção usa PR‑AUC de Validation e guarda o limiar que maximiza F1 nessa epoch.
2. **Given** o freeze, **When** o protocolo é escrito, **Then** cada checkpoint carrega
   métrica de seleção, melhor epoch, melhor valor e limiar de Validation.
3. **Given** a avaliação, **When** o limiar do protocolo difere do checkpoint carregado,
   **Then** a avaliação é recusada antes de escrever métricas.
4. **Given** um registro de avaliação, **When** lido, **Then** contém métricas no limiar
   de referência, métricas no limiar de Validation, PR‑AUC e ROC‑AUC do Test, todos com
   null e motivo quando indefinidos.

### User Story 5 - US-019 — Diagnóstico por família e por arquivo (Priority: P2)

Como pesquisador, quero recall por família de ataque e FPR por arquivo de captura no Test,
como diagnóstico posterior à avaliação autorizada, nunca como critério de seleção.

**Acceptance Scenarios**:

1. **Given** a preparação, **When** os rótulos são gravados, **Then** um código de família
   por flow é gravado ao lado, com registro de códigos versionado, e nunca entra nas features.
2. **Given** a avaliação, **When** concluída, **Then** o registro traz recall por família
   e recall e FPR por arquivo, no limiar de referência e no limiar de Validation.
3. **Given** a comparação, **When** agregada, **Then** o recall por família aparece por
   modelo com média e dispersão entre seeds.

### User Story 6 - US-020 — Gate v2 com keys dos estados (Priority: P2)

Como pesquisador, quero uma versão do gate cujas keys venham dos próprios estados cacheados,
mantendo tudo o mais igual, para que a relevância dependa do conteúdo das memórias.

**Acceptance Scenarios**:

1. **Given** `mc_architecture_version = gru_mc_state_key_gate_v2`, **When** o modelo é
   construído, **Then** a projeção de keys tem entrada H e a query continua vinda do
   último flow; backbone comum idêntico ao da baseline e à v1.
2. **Given** memórias distinguíveis, **When** o gate v2 é treinado para atender à primeira,
   **Then** os pesos se afastam do uniforme; **Given** médias de ruído, **When** o gate v1
   as recebe, **Then** os pesos ficam uniformes.

### Edge Cases

- Segmento maior que o intervalo de um arquivo ⇒ o arquivo inteiro cai na primeira posição
  do padrão; uma partição vazia é erro explícito.
- Arquivos do mesmo dia com sobreposição de um minuto ⇒ os blocos continuam por arquivo;
  o segmento é calculado a partir do primeiro rank de cada arquivo.
- Validation sem uma das classes ⇒ PR‑AUC indefinida ⇒ a seleção falha explicitamente,
  como já falhava com F1.
- Preparação antiga sem `families.npy` ⇒ diagnóstico indisponível com motivo, avaliação
  segue válida.
- `train_stride` maior que o comprimento de um bloco de treino ⇒ zero janelas nesse
  bloco, registrado como fragmento; a partição precisa de ao menos uma janela.

## Scientific Context & Scope *(mandatory)*

### Research contribution

Corrigir o desenho experimental para que a evidência final responda à pergunta central:
a introdução de Memory Caching em uma GRU altera a qualidade de detecção e o custo
computacional em janelas causais de flows? A pergunta passa a ser explicitamente sobre
contexto de curto prazo na ordem global de flows, porque a resolução de minuto do dataset
limita o que uma janela de 256 flows representa.

### Experiment classification

Infraestrutura, configuração e pré‑registro. Execuções desta feature sobre fontes
construídas são desenvolvimento. Os perfis `configs/final/*` só produzem resultados finais
após freeze e avaliação com Test intocado até então.

### In scope

- Estratégia `blocked_temporal_segments_v1` e manifesto correspondente.
- `sequence.train_stride`, com Validation e Test em stride 1.
- Perfis `reference-L1.json`, `reference-L16.json` e `reference-gate-v1.json`.
- `delayed_copy_v1` e os perfis `probe-copy-L{32,64,128,256}.json`.
- PR‑AUC e ROC‑AUC em Validation e Test; seleção por `pr_auc`; limiar de Validation
  congelado no protocolo; métricas no limiar de referência e no de Validation.
- Códigos de família por flow; diagnóstico por família e por arquivo na avaliação e na
  comparação.
- `gru_mc_state_key_gate_v2`.
- Estatística do intervalo de disponibilidade coberto pelas janelas.
- Remoção dos aliases `src/models` e do `main.py`; README, metodologia, ADR‑006 e ADR‑007.

### Out of scope

- Benchmark em streaming com estado carregado entre janelas.
- Sequências por host ou por conexão.
- Faixa de guarda entre segmentos de partições diferentes.
- Qualquer alteração em seeds, otimizador, loss ou orçamento de epochs.
- Novas funcionalidades de tracking.

### Hypothesis handling

Inalterado quanto à aceitação de resultados negativos. Duas diferenças de interesse são
pré‑registradas: GRU em L igual a 256 menos GRU em L igual a 1 mede a contribuição do
contexto; MC menos GRU em L igual a 256 mede o mecanismo. A métrica primária no Test é
PR‑AUC, seguida de Recall e FPR no limiar de Validation; as métricas no limiar 0,5
continuam reportadas para continuidade.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-201**: `split.strategy` MUST aceitar `blocked_temporal_segments_v1` com
  `segment_seconds` inteiro positivo e `pattern` contendo as três partições; a partição de
  um flow MUST ser função apenas do seu rank e do primeiro rank do seu arquivo e dia.
- **FR-202**: O manifesto de split MUST registrar estratégia, segmento, padrão, segmentos
  por partição e proporções observadas; `nominal_cuts`, `effective_cuts` e
  `groups_at_cuts` MUST ser null nessa estratégia.
- **FR-203**: `sequence.train_stride` MUST ser inteiro positivo e aplicar‑se somente ao
  Train; Validation e Test MUST usar `sequence.stride`.
- **FR-204**: Os índices de sequência MUST reportar, sem entrar no hash, o intervalo de
  rank coberto pelas janelas: p50, p95, máximo e fração dentro de um único grupo.
- **FR-205**: `training.selection.metric` MUST aceitar `f1` e `pr_auc`; toda passagem de
  Validation MUST calcular PR‑AUC, ROC‑AUC e o limiar que maximiza F1, com null e motivo
  quando indefinidos.
- **FR-206**: O run selecionado MUST registrar `selection_summary` com métrica, melhor
  epoch, melhor valor e limiar de Validation; o freeze MUST copiá‑lo para cada checkpoint
  do protocolo e a avaliação MUST recusar divergência entre protocolo e checkpoint.
- **FR-207**: A avaliação MUST persistir `metrics` no limiar de referência,
  `metrics_at_validation_threshold`, `ranking` e `diagnostics`; o tracking MUST projetar as
  seções `test`, `test_validation_threshold` e `test_ranking`.
- **FR-208**: A comparação MUST agregar PR‑AUC, ROC‑AUC e as métricas no limiar de
  Validation por modelo e nas diferenças pareadas, e MUST publicar as colunas adicionais
  no CSV allowlisted pelo tracking.
- **FR-209**: A preparação MUST gravar `families.npy` e `families.json` por partição; os
  códigos MUST derivar do registro de rótulos e MUST NOT entrar nas features nem no split.
- **FR-210**: `model.mc_architecture_version` MUST aceitar `gru_mc_state_key_gate_v2`;
  nessa versão as keys MUST vir dos estados cacheados por projeção H para G sem bias.
- **FR-211**: `source.variant` MUST aceitar `delayed_copy_v1` com `block_length` maior
  que L; o rótulo de cada flow t maior ou igual a D MUST ser o bit em x0 do flow t menos D,
  com D igual a L menos 1; a admissão MUST usar `synthetic_delayed_copy_v1`.
- **FR-212**: A inspeção MUST reportar o peso médio por segmento e o valor uniforme.

### Scientific and Methodological Requirements

- **MR-201 — Causalidade**: dentro de cada janela, a ordem e as fronteiras de arquivo e dia
  permanecem as da feature 002; a limitação intra‑minuto MUST ser declarada como possível
  inclusão de flows iniciados até 59 s após o alvo.
- **MR-202 — Split**: a atribuição por segmento é cega a rótulos e determinística; a
  adjacência entre segmentos de partições diferentes é limitação declarada, não corrigida.
- **MR-203 — Seleção**: métrica, limiar e critério de desempate são fixados antes do
  treino; o limiar de Validation é congelado antes de qualquer acesso ao Test.
- **MR-204 — Diagnósticos**: recall por família e FPR por arquivo são descritivos; nenhuma
  decisão de seleção, limiar ou comparação depende deles.
- **MR-205 — Custo**: o custo reportado é o custo relativo de inferência por janela, sem
  streaming; nenhuma alegação de processamento online decorre dele.

### Required Verification

- Testes unitários: estratégia por blocos, `train_stride`, PR‑AUC/ROC‑AUC/limiar,
  seleção generalizada, famílias, gate v2, `delayed_copy_v1`, perfis da grade.
- Integração: cadeia completa sobre fonte construída com split por blocos, stride de treino,
  gate v2 e seleção por PR‑AUC; avaliação com limiar congelado, ranking e diagnósticos;
  recusa de limiar adulterado.
- Execuções pendentes: smoke no Colab, probe graduado, grade de L e treinos de referência.

## Success Criteria *(mandatory)*

- **SC-201**: Sobre a fonte real, a preparação por blocos coloca cada família com rajada
  acima de 35 minutos nas três partições; o manifesto registra segmentos e proporções.
- **SC-202**: Os índices de treino em stride 8 reduzem as janelas de treino na proporção
  esperada sem alterar Validation nem Test.
- **SC-203**: O probe graduado tem ao menos um modelo acima do acaso em L igual a 32; caso
  contrário o pipeline é declarado suspeito antes de qualquer treino real.
- **SC-204**: O protocolo congelado carrega limiar de Validation por run; o Test é aberto
  uma única vez por avaliação e nunca antes do freeze.
- **SC-205**: A comparação final expõe PR‑AUC, ROC‑AUC, métricas no limiar de Validation
  e recall por família, com média e dispersão para três seeds.

## Assumptions

- A regra de 12 h, o fuso e a semântica de início da feature 002 permanecem válidos.
- Segmentos de 5 minutos e período 7 são uma escolha de engenharia declarada antes de
  qualquer treino; alterá‑los exige nova preparação e novo pré‑registro.
- A amplitude 2 do bit em `delayed_copy_v1` é parte da variante, não um hiperparâmetro.
