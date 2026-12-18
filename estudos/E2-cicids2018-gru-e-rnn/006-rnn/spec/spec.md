# Feature Specification: RNN simples vs. RNN com Memory Caching no CSE‑CIC‑IDS2018 corrigido

**Feature Branch**: `main`, a branch observada na criação. A identificação da feature não
depende da branch.

**Feature Directory**: `specs/006-rnn-mc-cicids2018`

**Created**: 2026-10-02

**Status**: Rascunho de pré‑registro. Nenhum código, configuração, treino ou avaliação desta
feature existe.

**Restrição do pesquisador (2026‑10‑02)**: tudo o que a 006 produz fica em diretórios e
arquivos novos. Nenhum arquivo existente do repositório é alterado, incluindo código,
configurações, testes, specs anteriores, resultados da 005, notebooks, `CLAUDE.md` e
`.specify/feature.json`. Por isso esta spec foi criada sem o script de criação de feature do
Spec Kit, que sobrescreve `.specify/feature.json`.

**Ajustes do pesquisador (2026‑10‑02)**:
1. O experimento roda sobre o CSE‑CIC‑IDS2018 corrigido, e não sobre um probe sintético.
2. O experimento **não tem GRU**: compara só a RNN simples com a RNN com Memory Caching.
3. A 006 é um **experimento apartado**: um pacote próprio com cópias adaptadas dos módulos
   do pipeline acoplados ao par GRU/GRU+MC (opção B). Ela não depende da orquestração da 005.

**Input**: User description: "Feature 006: RNN simples vs RNN com Memory Caching. Criar tudo
num diretório separado e não alterar nenhum arquivo existente. Rodar os dados do dataset de
2018. O experimento não terá GRU, será apenas RNN vs RNN + MC."

**Contexto**: na 005 (`results/cicids2018-entity/analysis.md`), o MC não melhorou a GRU no
CSE‑CIC‑IDS2018 corrigido. MC_ent − GRU_ent foi −0,00018 ± 0,00010 e MC_glob − GRU_glob foi
−0,00099 ± 0,00020 em PR‑AUC, e tudo ficou no teto: o L = 1 já atinge 0,99966. No probe da 003,
o benefício do MC foi compatível com um caminho de gradiente mais curto. As portas da GRU já
dão esse atalho; a RNN simples não. A 006 pergunta se, sem portas, o cache ajuda.

**Predição registrada antes de qualquer treino**: nula. Na 2018 o sinal está no próprio flow,
que é o último da janela e o mais próximo da saída. A 006 pode não discriminar por causa do
teto, uma limitação herdada da 005.

## Clarifications

### Session 2026-10-05

- Q: A 006 deve ser publicada no MLflow? → A: Sim. O pesquisador decidiu em 2026‑10‑05,
  depois da grade e da análise. A publicação é uma projeção dos registros selados, feita
  depois, pelo caminho que a seção Out of scope admite, sem alterar nenhum arquivo existente.
  São cópias de `tracking_records.py` e `tracking.py` no pacote da 006 e os comandos
  `tracking-status`/`tracking-sync` no CLI da 006. O destino é o MLflow local gerenciado
  (`configs/tracking/local.json`). O treino continua sem tracking, e nenhum número da análise
  depende do MLflow.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - US-031 — RNN simples e RNN+MC sob o contrato do projeto, sem tocar no existente (Priority: P1)

Como pesquisador, quero a RNN simples (tanh, sem portas) e a RNN com o mesmo mecanismo de
Memory Caching usado na GRU+MC. Os dois modelos seguem o mesmo contrato de entrada, saída,
cabeça e inicialização compartilhada do par GRU/GRU+MC, sem que nenhum arquivo existente seja
modificado.

**Why this priority**: sem os modelos não há experimento. A restrição protege os resultados
congelados das features 001–005.

**Independent Test**: os testes novos da 006 passam. A suíte existente continua passando sem
mudança. O histórico do git mostra que os commits da 006 só **adicionam** arquivos.

**Acceptance Scenarios**:

1. **Given** uma janela `[B, L, F]`, **When** a RNN e a RNN+MC fazem o forward, **Then** cada
   uma emite um logit por janela, sem estado guardado entre forwards.
2. **Given** a mesma seed, **When** os dois modelos são construídos, **Then** a recorrência e
   a cabeça começam com pesos idênticos (mesmo hash de backbone), e o gate é inicializado com
   seed própria, sem avançar o gerador aleatório do treino.
3. **Given** uma janela com um único segmento (L = 1), **When** a RNN+MC calcula a saída,
   **Then** ela é a mesma função que a RNN (peso do cache igual a 1).

---

### User Story 2 - US-032 — Pacote apartado com o protocolo da 005 (Priority: P1)

Como pesquisador, quero treinar, congelar, avaliar e comparar os dois modelos novos pelo
mesmo protocolo da 005, num pacote próprio e apartado. O pipeline existente só aceita o par
GRU/GRU+MC e não pode ser alterado. Por isso a 006 copia e adapta os módulos acoplados a esse
par e importa, sem modificação, os módulos que não dependem do modelo.

**Why this priority**: sem isso os modelos não chegam aos dados da 2018 com o protocolo
auditado (seleção, limiar, freeze, Test único, comparação, detecção precoce).

**Independent Test**: na fixture CSE‑CIC‑IDS2018 local, a cadeia completa da 006 (treino,
freeze, avaliação, comparação, detecção precoce) roda com RNN e RNN+MC. Num teste, uma GRU
injetada no pacote da 006 gera histórico idêntico à mesma GRU treinada pelo pipeline
existente, o que prova que as cópias preservaram o protocolo e só mudaram a arquitetura.

**Acceptance Scenarios**:

1. **Given** a fixture e um perfil da 006, **When** a cadeia roda, **Then** cada run registra
   a arquitetura efetiva (RNN ou RNN+MC) sem ambiguidade, e o protocolo congelado a declara.
2. **Given** a mesma seed e o mesmo perfil, **When** uma GRU é treinada pelo pipeline
   existente e, injetada só em teste, pelo pacote da 006, **Then** os históricos por epoch, a
   melhor epoch, o limiar de Validation e os pesos selecionados são idênticos.
3. **Given** cada módulo copiado, **When** comparado com o original, **Then** as diferenças
   se limitam às documentadas: nomes e construção dos modelos, imports do pacote novo e
   registro da arquitetura efetiva.

---

### User Story 3 - US-033 — Grade na L4 sobre a preparação da 2018 (Priority: P1)

Como pesquisador, quero treinar a RNN e a RNN+MC nas três construções da 005 (L = 1, global
L = 256 e por destino L = 256), com as seeds 42–44, usando a preparação e o protocolo da 005.
Cada experimento novo abre o Test uma única vez.

**Why this priority**: é a medição que responde à pergunta nos dados reais.

**Independent Test**: três experimentos novos com protocolo congelado antes do Test e uma
abertura de Test cada, sobre a preparação da 005 verificada pela identidade portátil.

**Acceptance Scenarios**:

1. **Given** um runtime novo, **When** a preparação é restaurada do Drive, **Then** a
   identidade portátil coincide com `9385b74d…` antes de qualquer treino.
2. **Given** qualquer run da 006, **When** sua configuração efetiva é comparada com o perfil
   da 005 da mesma construção, **Then** só diferem a arquitetura e os caminhos de runtime.
3. **Given** um run cuja loss vira NaN ou infinita, **When** isso acontece, **Then** o run
   termina como falha numérica registrada, com motivo e epoch, sem repetição silenciosa.
4. **Given** um experimento com todos os runs selecionados, **When** ele é congelado e
   avaliado, **Then** o Test é aberto uma única vez e a abertura fica registrada.

---

### User Story 4 - US-034 — Análise pré‑registrada com as quatro diferenças da 005, agora com RNN (Priority: P2)

Como pesquisador, quero a análise da 006 com as mesmas seções e diferenças da 005, trocando a
GRU pela RNN, e uma comparação qualitativa com a 005.

**Why this priority**: consolida a evidência e a coloca ao lado da 005. Depende das US‑031 a
US‑033.

**Independent Test**: cada número da análise sai de um registro versionado da 006, e as
diferenças D1 a D4 têm cada uma um resultado declarado, inclusive nulo.

**Acceptance Scenarios**:

1. **Given** os registros, **When** a análise é escrita, **Then** ela reporta, por construção,
   modelo e seed, PR‑AUC, ROC‑AUC, Recall, Precision, F1 e FPR no limiar de Validation, a
   matriz de confusão e FP + FN, além das diferenças D1–D4 pareadas por seed.
2. **Given** os runs de RNN+MC nas construções L = 256, **When** o gate é inspecionado em
   Validation, **Then** a análise reporta o peso médio por segmento ao lado do uniforme 1/N.
3. **Given** qualquer resultado, **When** a conclusão é escrita, **Then** ela é compatível com
   o sinal observado, declara a exposição do Test da 2018 e só compara com a GRU da 005 de
   forma qualitativa.

### Edge Cases

- A RNN diverge (NaN) em alguma seed: o run é falha registrada e conta como tal. Não há ajuste
  específico para a RNN depois de ver resultados; o corte de norma de gradiente é o mesmo da
  005.
- Todas as diferenças ficam dentro do ruído no teto: é o resultado nulo previsto, reportado
  como tal.
- A RNN fica muito abaixo do teto da 005: há margem para o cache mostrar efeito, e D1 e D3
  passam a ser informativas.
- O pacote da 006 não reproduz a GRU do pipeline existente na fixture: nenhum run da 006 roda
  na L4 até a causa ser corrigida, só em arquivos novos.
- Uma correção futura num módulo original da 005 não chega à cópia da 006 (e vice‑versa): as
  cópias ficam congeladas no estado do commit de origem, que fica registrado.
- A L4 não está disponível: a grade espera. Ela não roda em outra GPU, porque o custo deixaria
  de ser comparável dentro da grade.

## Scientific Context & Scope *(mandatory)*

### Research contribution

O MC não melhorou a GRU em dois datasets reais (004, 005), e na 003 o benefício sintético era
um atalho de gradiente que as portas da GRU já oferecem. A 006 testa o mecanismo na célula
recorrente sem portas: nos dados reais da 2018, o cache ajuda uma RNN que não tem atalho
próprio? A comparação com a GRU da 005 é qualitativa, porque a 006 não treina a GRU.

### Experiment classification

Experimento final, novo, sobre a preparação final da 005
(`cicids2018-improved-blocked-embargo-v1`), com protocolo congelado e uma abertura de Test por
experimento novo. **Exposição declarada**: o Test da 2018 já foi aberto e analisado na 005, e o
desenho da 006 foi motivado por esses resultados. Nenhuma escolha da 006 usa informação do
Test. Todos os controles são os da 005, fixados antes do Test dela; a única escolha nova, a
célula sem portas, está fixada aqui, antes de qualquer treino.

### In scope

- Dois modelos novos: a RNN simples (tanh, hidden 128) e a RNN+MC (o mesmo mecanismo
  `gru_mc_state_key_gate_v2` aplicado aos estados da RNN, com segmento 64 e gate 64).
- As três construções da 005, com os mesmos perfis: `cicids2018-embargo-L1`,
  `cicids2018-global-embargo-L256` e `cicids2018-entity-L256`. São 2 modelos × 3 seeds × 3
  construções = **18 runs**, mais a comparação entre construções e a detecção precoce.
- Orquestração, configurações, notebook, testes e análise próprios, em diretórios novos.
- Métricas e análise no padrão da 005: PR‑AUC, ROC‑AUC, métricas no limiar de Validation,
  recall por família com e sem `Attempted`, detecção precoce, custo na L4 e inspeção do gate.

### Out of scope

- GRU e GRU+MC (decisão do pesquisador). A 005 é citada só qualitativamente.
- Controle de capacidade (RNN larga). O efeito do número de parâmetros fica declarado como
  limitação.
- Probe sintético, CICIDS2017, nova preparação ou novo split, variantes do mecanismo do artigo
  original, LSTM e busca de hiperparâmetros.
- Qualquer modificação em código, configurações, testes, notebooks ou resultados existentes,
  inclusive `results/cicids2018-*`.
- Publicação no MLflow, salvo se o plano encontrar um caminho que não altere arquivos
  existentes.

### Hypothesis handling

Resultados negativos, nulos e condicionais são válidos. A métrica primária é o PR‑AUC de Test;
depois vêm Recall e FPR no limiar de Validation; depois recall por família e detecção precoce.
As diferenças são B − A pareadas por seed, com média ± desvio (n = 3) e sem teste de
significância. São as quatro da 005, com a RNN no lugar da GRU:

- **D1 — RNN+MC_ent − RNN_ent** (mecanismo sob estrutura por entidade). Predição: nula.
- **D2 — RNN_ent − RNN_glob** no conjunto comum de alvos (construção). Predição: positiva e
  pequena, como na 005, lida como composição do contexto.
- **D3 — RNN+MC_glob − RNN_glob** (mecanismo sem estrutura por entidade). Predição: nula.
- **D4 — RNN_glob256 − RNN1** (contexto global longo). Predição: dentro do ruído ou negativa,
  como na 005.
- **Referência de ruído**: RNN+MC_1 − RNN_1. Com L = 1, os dois calculam a mesma função
  (US‑031, cenário 3), então essa diferença mede quanto dois modelos equivalentes divergem.
- **Evidência positiva pré‑registrada**: D1 > 0 nas três seeds, com média maior que a maior
  diferença por seed da referência de ruído, sem FPR maior no limiar de Validation, e com o
  gate não uniforme em Validation (algum segmento com peso médio ≥ 0,5, o dobro de 1/N). Seria
  a primeira evidência de que o cache ajuda uma célula sem portas em dados reais. Precisaria
  ser replicada, e o número de parâmetros seria uma explicação alternativa (limitação 3).

Limitações que a análise MUST declarar:

1. A exposição do Test da 2018, já aberto na 005.
2. O teto: o L = 1 já atinge 0,99966, e diferenças pequenas podem não discriminar.
3. A RNN+MC tem ~49 % mais parâmetros que a RNN (40 769 contra 27 393, F = 81), e não há
   controle de capacidade.
4. Sem GRU no mesmo experimento, a pergunta "o cache substitui as portas?" só é respondida
   qualitativamente, contra a 005.
5. As herdadas da 005 que se aplicam: o embargo isola alvos, não contexto; o Train difere
   entre construções; a política de `Attempted`; o denominador da detecção precoce; o custo
   comparável só dentro da grade.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-501**: A 006 MUST NOT modificar, renomear nem apagar nenhum arquivo existente do
  repositório. Tudo o que ela produz (código, configurações, notebook, testes, resultados e
  documentação) MUST viver em arquivos e diretórios novos. **Única exceção**: a emenda
  constitucional 1.2.0 em `.specify/memory/constitution.md`, aprovada pelo pesquisador em
  2026‑10‑02 para autorizar o escopo da 006.
- **FR-502**: A 006 MUST ser um pacote próprio e apartado (opção B). O pipeline existente
  fixa o par GRU/GRU+MC na validação da configuração, no CLI, no treino, na avaliação, no
  benchmark, na inspeção, na comparação, na detecção precoce e no tracking. Os módulos
  acoplados MUST ser copiados para o pacote da 006 e adaptados só no necessário; os módulos
  que não dependem do modelo (dados, janelas, preprocessing, armazém de contexto, métricas,
  ambiente, E/S) MUST ser importados do pacote existente **sem modificação**. Cada cópia MUST
  registrar o arquivo de origem e o commit de onde veio.
- **FR-503**: O caminho próprio MUST registrar a arquitetura efetiva de cada run (célula e
  cache) no run, no protocolo congelado e na comparação, sem depender só dos nomes de modelo
  do pipeline existente. O código novo MUST entrar na identidade de código dos runs.
- **FR-504**: A RNN simples MUST receber `[B, L, F]`, aplicar uma recorrência tanh sem portas
  (hidden 128, uma camada) e emitir um logit por janela, com a mesma cabeça da GRU (LayerNorm,
  dropout 0,1, linear) e estado inicial zero a cada forward.
- **FR-505**: A RNN+MC MUST aplicar aos estados da RNN o mecanismo `gru_mc_state_key_gate_v2`:
  N = ⌈L/S⌉ endpoints, keys projetadas dos estados cacheados, query do último flow e softmax,
  com S = 64 e gate 64. A recorrência e a cabeça MUST começar com os mesmos pesos da RNN de
  mesma seed, e o gate MUST ter seed própria.
- **FR-506**: Todo run MUST usar o perfil da 005 da mesma construção, mudando só a
  arquitetura: `train_stride` 32, batch 128, AdamW (lr 1e‑3, weight decay 0,01), corte de norma
  1, class weight do Train, no máximo 20 epochs, early stopping com paciência 5 sobre o PR‑AUC
  de Validation, batch de avaliação 1 024, seeds 42–44 e `context_placement` `auto`.
- **FR-507**: A preparação MUST ser a da 005, restaurada do Drive e verificada pela identidade
  portátil antes de qualquer treino; nenhuma nova preparação.
- **FR-508**: Cada construção MUST ser um experimento novo da 006, com protocolo congelado antes
  do Test e uma única abertura de Test registrada. Os experimentos da 005 MUST NOT ser
  reabertos, recongelados nem reavaliados.
- **FR-509**: Cada run MUST registrar o que a 005 registra (histórico por epoch, melhor epoch,
  limiar de Validation, métricas de Test, ambiente, hashes, predições), mais o número de
  parâmetros e qualquer falha numérica com motivo e epoch.
- **FR-510**: A análise MUST reportar as métricas da 005, D1–D4 e a referência de ruído
  pareadas por seed, o recall por família com e sem `Attempted`, a detecção precoce (mesma
  definição da 005), o custo na L4 dentro de cada experimento e os pesos do gate da RNN+MC em
  Validation.
- **FR-511**: A grade MUST rodar numa L4 por um notebook novo da 006. O notebook da 005 não é
  alterado.

### Scientific and Methodological Requirements

- **MR-501 — Temporal causality**: as janelas são as da 005: L flows anteriores da mesma chave
  no mesmo arquivo, em ordem de rank UTC em microssegundos, com o alvo no fim.
- **MR-502 — Leakage prevention**: preprocessing ajustado só no Train (o da 005, inalterado),
  armazém de contexto só transformado com rótulo −1 no Test, e todas as escolhas da 006
  fixadas antes de qualquer treino. A exposição do Test da 2018 é declarada.
- **MR-503 — Fair comparison**: RNN e RNN+MC compartilham preparação, índice, seeds, ordem dos
  batches, otimizador, loss, class weight, seleção, limiar e avaliação. A única diferença é o
  cache. Os números de parâmetros são declarados.
- **MR-504 — Data provenance**: o CSE‑CIC‑IDS2018 corrigido do DistriNet, com o inventário, a
  preparação e a identidade portátil da 005, sem nenhuma transformação nova.
- **MR-505 — Reproducibility**: configurações versionadas no diretório da 006, seeds, ambiente
  (L4, versões, commit, `lock_hash`, identidade de código incluindo o código novo),
  determinismo estrito no treino, checkpoints identificados por sha256 e predições de Test
  persistidas.
- **MR-506 — Tensor contracts**: entrada `[B, L, F]` com F = 81; estados `[B, L, H]`; cache
  `[B, N, H]` com N = ⌈L/64⌉; pesos do gate `[B, N]`, somando 1; saída `[B]`.
- **MR-507 — Defensive and ethical use**: as mesmas condições da 005 (chaves em hash salgado,
  nenhum IP em claro gravado).
- **MR-508 — Atribuição**: a RNN+MC é uma adaptação da adaptação deste projeto, e não o
  mecanismo do artigo de referência. A documentação da 006 MUST descrever as diferenças, sem
  alegação de reprodução ou prioridade.

### Key Entities *(include if feature involves data)*

- **Preparação (da 005)**: `cicids2018-improved-blocked-embargo-v1`, `preparation_hash
  71c99adf…`, identidade portátil `9385b74d…`; só leitura.
- **Variante de modelo**: RNN ou RNN+MC, com célula, hidden, cache, segmento, gate e número de
  parâmetros.
- **Run da 006**: modelo, construção, seed, configuração efetiva, arquitetura efetiva,
  ambiente, histórico, melhor epoch, limiar, métricas de Test, predições, hashes e falha
  numérica.
- **Experimento da 006 (por construção)**: os 6 runs, o protocolo congelado, o registro da
  abertura do Test e a comparação.
- **Análise da 006**: tabelas, D1–D4, referência de ruído, limitações e conclusão.

### Required Verification

- Testes unitários novos: contrato da RNN e da RNN+MC; ausência de estado entre forwards;
  RNN+MC com um segmento igual à RNN; backbone compartilhado e gate com seed independente;
  contagens de parâmetros; falha numérica registrada; arquitetura efetiva registrada.
- Testes de integração novos na fixture CSE‑CIC‑IDS2018: a cadeia completa da 006 com RNN e
  RNN+MC, e a GRU pelo caminho da 006 idêntica à GRU pelo pipeline existente.
- Verificação da restrição: a suíte existente passa sem mudança; os commits da 006 só adicionam
  arquivos; os arquivos de `results/cicids2018-*` da 005 têm os mesmos hashes antes e depois
  da 006.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-501**: Os 18 runs (RNN e RNN+MC × 3 seeds × 3 construções) terminam selecionados ou como
  falha numérica registrada. Cada um dos 3 experimentos tem o protocolo congelado antes do Test
  e exatamente uma abertura de Test.
- **SC-502**: Cada run selecionado reporta Precision, Recall, F1, FPR, a matriz de confusão no
  limiar de Validation, PR‑AUC e ROC‑AUC de Test.
- **SC-503**: O custo é medido na mesma L4 para os dois modelos: throughput, latência
  p50/p95/p99 e memória.
- **SC-504**: A análise declara D1–D4, a referência de ruído, a condição de evidência positiva,
  as limitações e uma conclusão compatível com o observado, inclusive nula. A superioridade de
  qualquer modelo não é critério de conclusão.
- **SC-505**: Nenhum arquivo que existia antes da 006 aparece modificado ou apagado nos commits
  da 006, exceto `.specify/memory/constitution.md` (emenda 1.2.0), e os resultados da 005
  continuam byte a byte iguais.

## Assumptions

- **Onde roda**: numa L4 do Colab, como a 005, com o contexto colocado na GPU (~19 GiB) e a
  preparação restaurada do tar no Drive (~1 h por runtime novo). Pelas taxas medidas na 005
  (treino de 16 ms por batch na GRU e 25 ms na GRU+MC, Validation de ~26 ms por batch de 1 024
  nas construções L = 256), o limite superior por run L = 256 é de ~1,7 h para a RNN e ~2 h para
  a RNN+MC (20 epochs mais preparação do run). Com a parada antecipada típica da 005, são ~1 h.
  Os runs L = 1 custam poucos minutos por epoch. O plano MUST medir com smokes na L4 antes da
  grade final. Se o custo passar do aceitável, a redução de escopo (por exemplo, só a
  construção por destino) é decidida e registrada antes de qualquer treino final, como na 005.
- **Hiperparâmetros**: os da 005 (FR‑506), sem ajuste para a RNN.
- **Pacote apartado (opção B, decisão do pesquisador)**: o código novo fica num pacote novo
  em `src/`, que é importável pela instalação editável existente e entra na identidade de
  código dos runs, sem alterar `pyproject.toml` nem nenhum outro arquivo. A lista exata de
  módulos copiados e importados é decisão do plano.
- **Spec Kit**: os passos seguintes (plano, tarefas) também não podem gravar em arquivos
  existentes. O hook opcional que atualiza o `CLAUDE.md` não é executado, e o diretório da
  feature é informado explicitamente.
- **Bundle do Colab**: `scripts/sync_colab_bundle.py` empacota o commit atual sem mudança; os
  arquivos da 006 entram no bundle porque estão commitados.
