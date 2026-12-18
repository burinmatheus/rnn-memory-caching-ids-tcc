# Feature Specification: Sonda do estado final — o cache substitui a memória do estado?

**Feature Branch**: `main`, a branch observada na criação. A identificação da feature não
depende da branch.

**Feature Directory**: `specs/017-final-state-probe`

**Created**: 2026-10-23

**Status**: Pré‑registro com as decisões do pesquisador de 2026‑10‑23. Nenhum código,
configuração ou número desta feature existe.

**Restrição do pesquisador (mesmo precedente da 006 a 016)**: tudo o que a 017 produz fica em
diretórios e arquivos novos. Nenhum arquivo existente é alterado, inclusive `.specify/feature.json`
e `CLAUDE.md`.

**Input**: User description: "Medir se o estado final da GRU+MC carrega menos o gatilho que o de uma
GRU sem cache, nos checkpoints selados da 013, para saber se o cache substitui a memória do estado
em vez de acrescentar a ela."

**Contexto**:
- **013**: com 60 epochs e 6 seeds, a GRU e a GRU+MC aprendem o probe da 007 até L = 4 096 (H‑O).
  O cache não amplia o alcance.
- **016**: na inferência, a GRU+MC usa os estados antigos do cache. Quando só o cache tem o gatilho,
  ele vence o estado final em 49% a 99% dos pares (ponto 2 aceito). A comparação com a GRU ficou
  como candidata à 017 (ponto 6 aceito).
- **A pergunta**: se o modelo usa o cache e mesmo assim não aprende mais longe que a GRU, uma
  explicação é que o cache **substitui** a memória do estado: o treino com o atalho deixa o estado
  final carregar menos o gatilho. A alternativa é que o cache **acrescenta**: o estado final carrega
  o gatilho tanto quanto o da GRU, e o cache é um segundo caminho.
- **O que o código fixa**: nos dois modelos, a GRU roda numa única passada contínua, e o estado
  final é a saída da última posição. A GRU sem cache classifica a partir dele (`hidden[-1]`); na
  GRU+MC, ele é o último estado do cache.

**Predições registradas antes de qualquer número da 017**:
- Pela 016, a predição fraca é H‑SUB em L = 4 096, onde o cache venceu com mais força.
- Sem predição forte para L = 1 024.

## Clarifications

### Session 2026-10-23

Decisões do pesquisador antes de qualquer código ou número da 017:
- Q: Como medir quanto do gatilho o estado final carrega? → A: **sonda linear**: uma regressão
  logística sobre o estado final, ajustada no Train do probe e medida em PR‑AUC na Validation, para
  a GRU e a GRU+MC.
- Q: Quais checkpoints? → A: **os 24 da 013**: GRU e GRU+MC, L = 1 024 e 4 096, seeds 42–47.
- Q: Qual regra? → A: **pareada por seed, ≥ 4 de 6**: H‑SUB num L quando a PR‑AUC da sonda da
  GRU+MC fica ≥ 0,01 abaixo da GRU da mesma seed, com o IC 95% excluindo zero, em ≥ 4 de 6 seeds.

Consequências fixadas aqui:
- Só Train (para ajustar a sonda) e Validation (para medir). O Test não é lido.
- Cada run entra com o seu checkpoint `best_ref` selado. A GRU seed 42 em L = 4 096, que falhou na
  epoch 58 depois de aprender, entra com o `best_ref` da epoch 50. A GRU seed 45 em L = 4 096, que
  não aprendeu, entra e fica marcada.
- A 017 não treina nenhum modelo; só a sonda é ajustada.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - US-069 — Estados e sonda corretos por construção (Priority: P1)

Como pesquisador, quero extrair o estado final exato de cada modelo e ajustar uma sonda
determinística, para que toda diferença venha do conteúdo dos estados.

**Why this priority**: sem estados e sonda corretos, nenhum Δ é interpretável.

**Independent Test**: numa fixture com modelos pequenos:
- o estado final extraído da GRU é o `hidden[-1]` do modelo, e o classificador da GRU aplicado a ele
  reproduz os logits do `forward`;
- o estado final extraído da GRU+MC é o último estado do cache da 016;
- a padronização usa só a média e o desvio do Train;
- a sonda é determinística: duas execuções dão os mesmos coeficientes e escores;
- num conjunto sintético com o rótulo linearmente separável no estado, a sonda chega a PR‑AUC 1;
  com estados sem relação com o rótulo, fica perto de 0,5.

### User Story 2 - US-070 — Sonda nos 24 checkpoints da 013 (Priority: P1)

Como pesquisador, quero ajustar a sonda no Train e medi‑la na Validation para cada checkpoint, com
os mesmos pares em todas as runs.

**Independent Test**: cada registro da 017 aponta para o `run.json` e o sha256 do checkpoint da 013,
para a identidade selada do probe do L, e grava os escores da sonda na Validation em ordem de
janela.

### User Story 3 - US-071 — Resultado e análise pré‑registrados (Priority: P2)

A análise reporta, por L e seed, a PR‑AUC da sonda nos dois modelos, o Δ pareado com o IC, o
resultado pela regra e as medidas secundárias.

### Edge Cases

- **Uma run da 013 não aprendeu** (GRU seed 45 em L = 4 096): entra na regra como as outras e fica
  marcada na análise. A sonda num estado que não carrega o gatilho fica perto de 0,5.
- **Os dois modelos no teto**: se as duas sondas ficam perto de 1, o Δ não passa de 0,01, e o
  resultado é H‑EQ. A análise reporta isso como "o estado final carrega o gatilho nos dois".
- **A sonda não converge**: o número de iterações fica registrado; uma sonda que não converge no
  limite é reportada e entra na regra com o escore que deu.

## Scientific Context & Scope *(mandatory)*

### Research contribution

Fecha a pergunta aberta pela 016: o uso do cache acrescenta capacidade de memória ou só troca o
caminho por onde a evidência passa. Com H‑SUB, a linha explica por que a GRU+MC usa o cache sem
ganhar alcance. Com H‑EQ, o cache é um caminho redundante, e a ausência de ganho de alcance fica sem
essa explicação.

### Experiment classification

- **Experimento final de inferência com sonda**: 24 checkpoints selados; a sonda é ajustada no Train
  e medida na Validation do probe da 007 em L = 1 024 e 4 096. Nenhum modelo é treinado.
- **Exposição**: o Train e a Validation do probe já foram usados pela 013 no treino e na seleção. A
  017 não seleciona nada por eles e não lê o Test.

### In scope

- Extração dos estados, sonda, bootstrap, resumo, análise e gate 5.

### Out of scope

- Treinar qualquer modelo, inclusive uma GRU com supervisão auxiliar.
- Sondas não lineares e outras posições que não as das medidas secundárias.
- Os checkpoints da 007, 010–012, 014 e 015.

### Hypothesis handling

Para cada L e seed, Δ = PR‑AUC(sonda, GRU) − PR‑AUC(sonda, GRU+MC) na Validation, com IC 95% por
bootstrap pareado sobre os pares: 2 000 reamostragens, seed 17017, os mesmos índices para os dois
modelos e para todas as seeds.

**Resultado por L** (um, pela ordem):
- **H‑SUB (o cache substitui)**: Δ ≥ 0,01 e o limite inferior do IC > 0 em ≥ 4 de 6 seeds;
- **H‑INV (o estado da GRU+MC carrega mais)**: Δ ≤ −0,01 e o limite superior do IC < 0 em ≥ 4 de 6
  seeds;
- **H‑EQ (equivalente ou misto)**: qualquer outro caso.

**Leitura**:
- **H‑SUB**: o treino com o cache deixa o estado final carregar menos o gatilho. O cache substitui a
  memória do estado, o que explica o uso do cache (016) sem ganho de alcance (013).
- **H‑EQ**: o estado final carrega o gatilho como o da GRU; o cache é um segundo caminho redundante.
- **H‑INV**: o estado final da GRU+MC carrega mais o gatilho; o cache não substitui e talvez ajude
  o estado.

**Medidas secundárias** (reportadas, sem decidir):
- a mesma sonda sobre o estado no fim do segmento 0 (posição 63), nos dois modelos;
- a PR‑AUC de Validation do próprio modelo e se a run aprendeu na 013;
- as iterações e a convergência de cada sonda.

Limitações: as da 007, 013 e 016. Mais:
- (a) uma sonda linear mede informação linearmente acessível, não toda a informação do estado;
- (b) o Train e a Validation são os mesmos do treino e da seleção da 013;
- (c) o desenho foi escolhido depois da 016.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-1701**: A 017 MUST NOT modificar arquivos existentes; tudo em arquivos novos.
- **FR-1702**: A 017 MUST NOT treinar nenhum modelo. Ela só carrega os checkpoints `best_ref` das
  24 runs `gru` e `gru_mc` da 013, conferidos pelo sha256 selado.
- **FR-1703**: O probe MUST ser o exato da 007 em L = 1 024 e 4 096, conferido pelas identidades
  instaladas em `results/probe013/`.
- **FR-1704**: O estado final MUST ser a saída da GRU na última posição da janela, e o estado do
  segmento 0 a saída na posição 63, extraídos com os pesos fixos.
- **FR-1705**: A sonda MUST ser uma regressão logística com o regularizador e o solver fixados no
  plano, sobre os estados padronizados pela média e pelo desvio do Train, ajustada em todas as
  janelas do Train e medida em todas as da Validation.
- **FR-1706**: O bootstrap MUST reamostrar pares da Validation, com os mesmos índices para os dois
  modelos de uma seed e para todas as seeds.
- **FR-1707**: Cada run MUST gerar um registro selado com o checkpoint, a identidade do probe, a
  sonda (coeficientes, iterações, convergência), as métricas e os escores da Validation.
- **FR-1708**: O resumo MUST registrar o Δ por seed, o IC, o resultado por L e as medidas
  secundárias.
- **FR-1709**: A extração e o ajuste da sonda rodam na L4 do Colab pelo notebook da feature. Os
  estados ficam só no scratch; os registros guardam os coeficientes e os escores da Validation, e o
  resumo roda em CPU, em qualquer máquina.

### Scientific and Methodological Requirements

- **MR-1701 — Mesma medida nos dois modelos**: o mesmo estado, a mesma sonda e os mesmos pares.
- **MR-1702 — Pré‑registro**: regra, limiar, bootstrap e sonda fixados antes de qualquer número.
- **MR-1703 — Sem Test**: a 017 não lê o Test do probe.

## Success Criteria *(mandatory)*

- **SC-1701**: Os testes de construção comprovam os invariantes de US‑069 numa fixture.
- **SC-1702**: A análise reporta, para as 24 runs, a PR‑AUC da sonda, os Δ pareados, os IC e o
  resultado por L pela regra pré‑registrada.
- **SC-1703**: Nenhum arquivo existente aparece modificado nos commits da 017.

## Assumptions

- Os checkpoints da 013 estão no Drive, em `checkpoints/probe013/`.
- O probe é reconstruído no Colab pelo commit `85d4300`, como na 016.
- A extração é só forward sobre o Train (16 384 pares) e a Validation (4 096 pares) dos dois L, com
  24 checkpoints. Ela leva cerca de 1 a 2 h de L4. A sonda leva segundos por run.
- Os estados do Train somam cerca de 33 MB por run, e por isso não são exportados. A sonda é
  ajustada no Colab, e o registro selado de cada run guarda o necessário para o resumo: os
  coeficientes, a padronização e os escores da Validation.
