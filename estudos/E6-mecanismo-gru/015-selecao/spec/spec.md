# Feature Specification: Probe intercalado — memória seletiva da GRU com e sem cache

**Feature Branch**: `main`, a branch observada na criação. A identificação da feature não
depende da branch.

**Feature Directory**: `specs/015-interleaved-probe-selective-memory`

**Created**: 2026-10-19

**Status**: Pré‑registro com as decisões do pesquisador de 2026‑10‑19. Nenhum código,
configuração ou número desta feature existe.

**Restrição do pesquisador (mesmo precedente da 006 a 014)**: tudo o que a 015 produz fica em
diretórios e arquivos novos. Nenhum arquivo existente é alterado, inclusive `.specify/feature.json`
e `CLAUDE.md`.

**Input**: User description: "Probe intercalado: a janela do host‑alvo do probe da 007 intercalada
com K − 1 hosts distratores que também carregam gatilhos, com um marcador do host‑alvo, para
testar se o cache ajuda a GRU a lembrar seletivamente a evidência do alvo no meio de distratores."

**Contexto**:
- **007 e 013 (probe plantado)**: com 60 epochs e 6 seeds, a GRU e a GRU+MC aprendem o probe até
  L = 4 096 (H‑O da 013). O cache só acelera. O probe testa **alcance**: um único gatilho, na
  primeira posição de uma janela homogênea de um host.
- **014**: com a receita da 011, nem a RNN nem a RNN+MC aprendem o probe. Pela decisão
  pré‑registrada, o probe intercalado usa **só GRU e GRU+MC**.
- **O que falta testar**: **seleção**. Com K hosts intercalados, a evidência do alvo fica a cerca de
  K·D posições, no meio de flows de outros hosts que também têm gatilhos. Um estado recorrente único
  precisa guardar só a evidência do alvo e ignorar a dos distratores. O cache guarda o estado no fim
  de cada segmento, e o gate pode escolher o segmento certo. É o primeiro desenho da linha em que o
  mecanismo do cache teria motivo para fazer diferença além de acelerar.
- Em nenhuma feature anterior o gate selecionou o segmento da evidência (007: uniforme; 012: o
  último segmento, por posição).

**Predições registradas antes de qualquer número da 015**:
- Em K = 1, os dois modelos aprendem (é o probe da 007 em L = 256 com um marcador constante).
- Sem predição forte para K = 4 e K = 16, nem para a diferença entre os modelos.
- Sem predição forte para a seletividade do gate.

## Clarifications

### Session 2026-10-19

Decisões do pesquisador antes de qualquer código ou número da 015:
- Q: O que os hosts distratores contêm? → A: **misto, com gatilhos**: as janelas distratoras vêm de
  pares positivos e negativos de outros hosts, então há gatilhos fora do host‑alvo nas duas classes.
- Q: Quais K e qual D? → A: **D = 256 e K ∈ {1, 4, 16}**, com L = K·D ∈ {256, 1 024, 4 096}.
- Q: Como intercalar? → A: **uma permutação aleatória semeada por janela**, que preserva a ordem de
  cada host.

Consequências fixadas aqui, pelos precedentes da 013 e da 014:
- Os modelos são `gru` e `gru_mc`, com a receita da 007 e o orçamento da 013: lr 1e‑3, 60 epochs,
  seeds 42–47.
- "Aprende" é PR‑AUC de Validation > 0,9 em alguma epoch, em **≥ 4 de 6 seeds**.
- A base é o probe exato da 007 em L = 256, gerado pelo commit `85d4300` e instalado pelo
  `install-probe`, como na 013 e na 014.

### Session 2026-10-19 — Orçamento acima do teto

**O que aconteceu** (Colab, commit `4798257`, antes de qualquer run final): o smoke em K = 16
mediu, por run de 60 epochs, 0,84 h para a GRU e 1,04 h para a GRU+MC. O limite superior do
notebook (K = 16 vezes 2) deu 22,6 h, acima do teto de 20 h. A estimativa realista é de cerca de
15 h: K = 16 dá 11,3 h, e L = 1 024 levou 2,3 h na 013.

- Q: Como seguir? → A: **seguir com a grade inteira**, as 36 runs como pré‑registradas, sem mudar
  seeds, epochs ou K. A grade retoma do último checkpoint se o runtime cair.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - US-063 — Probe intercalado correto por construção (Priority: P1)

Como pesquisador, quero conjuntos em que cada janela tem K hosts intercalados: o host‑alvo do par
da 007 e K − 1 distratores com gatilhos nas duas classes. Assim, o único caminho para acertar é
lembrar o gatilho **do host‑alvo**.

**Why this priority**: sem um probe correto por construção, nenhuma diferença é interpretável.

**Independent Test**: gerar os conjuntos numa fixture e verificar:
- o fluxo do host‑alvo, extraído pelo marcador, é exatamente a janela do par da 007, na ordem;
- o último flow da janela é sempre o alvo do par;
- cada fluxo distrator, extraído na ordem, é exatamente uma janela de outro par da mesma partição;
- a fração de distratores positivos é a mesma nas duas classes (dentro da tolerância da amostra);
- positivos e negativos de um mesmo par usam os mesmos distratores e a mesma permutação, e diferem
  só no primeiro flow do host‑alvo;
- a geração é determinística pela seed declarada.

**Acceptance Scenarios**:

1. **Given** um par da 007 e K = 4, **When** a janela intercalada é construída, **Then** ela tem
   1 024 flows: 256 do alvo e 768 de três distratores, cada host na sua ordem original.
2. **Given** um modelo que ignora o marcador, **When** ele conta gatilhos na janela, **Then** a
   contagem não separa as classes por mais do que o gatilho do alvo. Os distratores dão o mesmo
   número esperado de gatilhos nas duas classes.
3. **Given** K = 1, **When** a janela é construída, **Then** ela é a janela da 007 com o marcador
   igual a 1 em todos os flows.

### User Story 2 - US-064 — GRU e GRU+MC sob controles idênticos (Priority: P1)

Como pesquisador, quero treinar a GRU e a GRU+MC nos mesmos conjuntos, com as mesmas seeds,
orçamento e receita, em K = 1, 4 e 16.

**Independent Test**: os perfis diferem do `probe007-L256` só nos campos de orçamento da 013
(`models`, `training.max_epochs`, `reproducibility.seeds`, `learning_criterion.seeds_required`),
no bloco do intercalado e nos caminhos de runtime, e os conjuntos têm as identidades seladas.

### User Story 3 - US-065 — Resultado, gate e análise pré‑registrados (Priority: P2)

A análise reporta:
- o K\* de cada modelo, o resultado pela regra e a epoch de aprendizado por seed;
- a seletividade do gate da GRU+MC: o peso no segmento com o gatilho do alvo contra os segmentos
  com gatilhos dos distratores e o uniforme;
- o Test do probe e as limitações, inclusive se o resultado for nulo.

### Edge Cases

- **Nenhum modelo aprende em K = 1**: o resultado é inconclusivo. A base não reproduz o probe da
  007.
- **O gatilho do alvo e o de um distrator caem no mesmo segmento**: a medida do gate separa esses
  segmentos e os reporta à parte.
- **Faltam pares distratores de outros hosts numa partição**: um distrator pode vir de outro par do
  mesmo host, nunca do próprio par. A análise reporta a fração.
- **Falha numérica**: conta como "não aprende", como na 007, 013 e 014.

## Scientific Context & Scope *(mandatory)*

### Research contribution

Primeiro teste de **memória seletiva** da linha. Se a GRU+MC sustenta o aprendizado com mais
distratores que a GRU, é o primeiro resultado em que o cache faz algo além de acelerar, e o gate
dirá se é por recuperar o segmento certo. Se empatam ou a GRU+MC é pior, a linha fecha com o cache
sem efeito sobre o alcance nem sobre a seleção nesses dados.

### Experiment classification

- **Smoke de orçamento**: desenvolvimento, nunca resultado.
- **Grade (US‑064)**: experimento final com `gru` e `gru_mc` em K ∈ {1, 4, 16}, seeds 42–47 e 60
  epochs. São 36 runs, com uma avaliação do Test do probe intercalado por experimento.
- **Exposição**: os conjuntos intercalados são novos. O Test é construído só com pares do Test do
  probe da 007, que já foi lido pela 007, 013 e 014. A 015 o lê uma vez por experimento, depois do
  protocolo congelado, e declara a reutilização dos pares.

### In scope

- Construção do probe intercalado, smoke, grade, `freeze`, avaliação, inspeção do gate, resumo,
  análise e gate 5.

### Out of scope

- RNN e RNN+MC (decisão da 014).
- Distratores só benignos, ou outros D e K.
- Mudar a arquitetura, a receita ou o orçamento, além da feature do marcador.

### Hypothesis handling

"Aprende" é PR‑AUC de Validation > 0,9 em alguma epoch das 60. Um modelo aprende num K quando
≥ 4 de 6 seeds aprendem. K\* é o maior K ∈ {1, 4, 16} em que o modelo aprende, ou "nenhum".

**Resultado** (um, pela ordem):
- **Inconclusivo**: nenhum dos dois modelos aprende em K = 1.
- **H‑S (o cache ajuda a selecionar)**: K\*_GRU+MC > K\*_GRU, com "nenhum" abaixo de 1.
- **H‑T (empate)**: K\*_GRU+MC = K\*_GRU.
- **H‑N (o cache atrapalha)**: K\*_GRU+MC < K\*_GRU.

**Mecanismo (H‑G, reportado e lido junto com H‑S)**: nas runs da GRU+MC que aprendem, nas janelas
positivas de Validation:
- **seletivo**: o peso médio do segmento com o gatilho do alvo é ≥ 0,5 e maior que o peso médio dos
  segmentos com gatilhos de distratores;
- **posicional ou uniforme**: qualquer outro caso, reportado com o uniforme 1/N e o peso do último
  segmento.

Uma H‑S com o gate seletivo é a leitura "o cache recupera a evidência certa". Uma H‑S sem o gate
seletivo é "o cache ajuda por outro caminho", como a 012.

**Medidas secundárias** (reportadas, sem decidir):
- a fração de seeds que aprendem até a epoch 30 e até a 60, e a epoch mediana;
- a estabilidade (a última PR‑AUC de Validation ainda > 0,9);
- a evidência positiva pela regra da 007 (Test da GRU+MC maior em todas as seeds pareadas, com a
  GRU falhando).

Limitações: as da 007. Mais:
- (a) o desenho foi escolhido depois da 013 e da 014;
- (b) a intercalação é artificial e não reproduz a ordem real entre hosts;
- (c) o marcador do alvo é uma feature construída, que um detector real tiraria da chave do fluxo;
- (d) uma única receita, 6 seeds e 60 epochs.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-1501**: A 015 MUST NOT modificar arquivos existentes; tudo em arquivos novos.
- **FR-1502**: Os conjuntos intercalados MUST ser construídos só a partir do probe exato da 007 em
  L = 256, conferido pelo `probe-identity-L256.json` selado, e de cada partição só para ela mesma
  (Train com Train, Validation com Validation, Test com Test).
- **FR-1503**: Cada janela MUST ter o host‑alvo do par e K − 1 janelas distratoras de outros pares
  da mesma partição, cada uma positiva ou negativa com probabilidade 1/2, independente do rótulo
  do par. Positivo e negativo de um par MUST usar os mesmos distratores e a mesma permutação.
- **FR-1504**: A ordem MUST vir de uma permutação semeada por par que preserva a ordem de cada host
  e põe o alvo do par na última posição.
- **FR-1505**: Cada flow MUST receber uma feature binária "é do host‑alvo". Nenhuma outra feature
  muda.
- **FR-1506**: A construção MUST gravar uma identidade selada por K, com os hashes dos arrays, a
  seed, a fração de distratores positivos por classe e partição, e a fração de distratores do mesmo
  host.
- **FR-1507**: Os perfis MUST diferir do `probe007-L256` só nos campos de orçamento da 013
  (`models` = `gru`, `gru_mc`; 60 epochs; seeds 42–47; 4 seeds exigidas), no bloco do intercalado
  (K, D, seed da intercalação) e nos caminhos de runtime.
- **FR-1508**: O Test MUST ser lido só depois do protocolo congelado, uma vez por experimento, com as
  métricas da 007.
- **FR-1509**: Para cada run da GRU+MC, a inspeção do gate MUST reportar, em Validation, o peso médio
  do segmento com o gatilho do alvo, dos segmentos com gatilhos de distratores, do último segmento
  e o uniforme 1/N, separados em janelas positivas e negativas.
- **FR-1510**: O resumo MUST registrar o resultado, o K\* de cada modelo, a epoch de aprendizado por
  run e a leitura do gate (H‑G).
- **FR-1511**: A grade roda na L4 do Colab pelo notebook da feature, retomável depois de uma queda.

### Scientific and Methodological Requirements

- **MR-1501 — Correção por construção**: o alvo é idêntico nas duas classes, os distratores têm a
  mesma distribuição nas duas classes, e só o primeiro flow do host‑alvo difere.
- **MR-1502 — Comparação justa**: GRU e GRU+MC com a mesma receita, orçamento, seeds e conjuntos.
- **MR-1503 — Pré‑registro**: regra, limites, seeds e construção fixados antes de qualquer número.

## Success Criteria *(mandatory)*

- **SC-1501**: Os testes de construção comprovam os seis invariantes de US‑063 numa fixture.
- **SC-1502**: A análise reporta o K\* de cada modelo, o resultado e a leitura do gate pela regra
  pré‑registrada.
- **SC-1503**: A análise reporta, para as 36 runs, a epoch de aprendizado e a estabilidade.
- **SC-1504**: Nenhum arquivo existente aparece modificado nos commits da 015.

## Assumptions

- O probe da 007 em L = 256 é reconstruído no Colab pelo commit `85d4300` e instalado como na 014.
  Os conjuntos intercalados são construídos a partir dele no próprio runtime.
- O custo é parecido com o da 013 (11 h para L = 1 024 e 4 096), mais as runs de K = 1: cerca de
  10 a 12 h de L4. O smoke confirma antes da grade.
- A feature do marcador entra no modelo como mais uma coluna de entrada. A arquitetura, o cache e o
  gate da 007 não mudam.
- Os checkpoints ficam no Drive, sob `checkpoints/probe015/`.
