# Feature Specification: Sequências por entidade com embargo entre partições

**Feature Branch**: `main` — branch observada na criação; identificação da feature independente da branch.

**Feature Directory**: `specs/004-entity-sequences`

**Created**: 2026-09-15

**Status**: Rascunho de pré‑registro. Nenhuma preparação, treino ou avaliação desta feature
foi executada. O Test da feature 003 (`cicids-reference-L{1,16,256}`) já foi aberto; esta
feature é um experimento novo, com preparação, identificadores e pré‑registro próprios.

**Input**: User description: "Sequências por entidade (host de destino) para o protocolo de
referência CICIDS2017 — feature 004. Hoje as janelas de L flows seguem a ordem global de
disponibilidade (início do flow) misturando todos os hosts; os 256 flows anteriores a um flow
de brute force são em maioria tráfego de outras máquinas, e o Memory Caching não encontra
pista distante relevante (resultado da grade 003: MC256 − GRU256 dentro da dispersão; gate
concentra 61% no segmento recente). A feature 004 constrói as sequências por entidade: para
cada flow alvo, a janela é formada pelos L flows anteriores com o mesmo host de destino (chave
de agrupamento = IP de destino, nunca usada como feature; fallback a par origem‑destino
avaliado como ablação), respeitando a ordem causal admitida, os limites de arquivo/captura e
a partição por blocos temporais de 300 s com embargo (segmento de descarte entre partições,
padrão [train ×5, gap, validation, gap, test]) e segmentos de 60 s avaliados para PortScan
aparecer no Test. Objetivo científico pré‑registrado: medir se memória de longo alcance ajuda
quando a sequência tem estrutura por entidade — diferenças pareadas MC − GRU em PR‑AUC e
Recall/FPR no limiar de Validation, por família (brute_force, bot, dos lento, portscan como
famílias com estrutura sequencial; ddos/dos hulk e web_attack como controles sem estrutura
esperada), e GRU_entidade − GRU_global como diferença de construção de sequência. Restrições:
experimento novo com preparação, id de experimento e pré‑registro próprios (o Test de 003 já
foi aberto; constituição I e MR‑012); preprocessing train‑only; Test só após freeze; três
seeds; custo comparado no mesmo ambiente; declarar o risco de atalho por IP fixo do atacante
do CICIDS2017 (agrupar por destino, não por origem, e reportar contexto por família);
resultado de 003 serve de controle negativo. Ablação do agrupamento por origem só para
quantificar o atalho, nunca como resultado principal."

**Authority**: [Constituição v1.1.0](../../.specify/memory/constitution.md). Esta feature
traz para dentro do escopo dois itens que a [feature 003](../003-reference-protocol-revision/spec.md)
declarou fora dele ("sequências por host ou por conexão" e "faixa de guarda entre segmentos
de partições diferentes") e emenda a decisão da feature 001 de que a chave de sequência é a
ordem global de disponibilidade. Nenhum MUST constitucional é dispensado: a mudança
metodológica é registrada como experimento novo, com justificativa e configuração próprias
(princípio I), porque foi motivada por resultados já observados no Test da 003. O uso de
linhas de features de flows de Test como contexto causal sem rótulo (FR‑304) apoia‑se na
emenda 1.1.0 do princípio I e cumpre suas quatro condições: histórico contínuo da mesma
entidade e arquivo, transformação ajustada só no Train, nenhum rótulo/alvo/estatística de
Test lido, e declaração na spec, no plano, no protocolo congelado e nos resultados com o
teste de MR‑302.

## Clarifications

### Session 2026-09-15

- Q: Por que um experimento novo e não uma revisão da 003? → A: Porque o diagnóstico que
  motiva a feature (o contexto global não contém pista distante relevante; a Validation
  adjacente ao Train infla a preferência por contexto longo) foi obtido **depois** de abrir
  o Test da 003. O princípio I exige que mudanças metodológicas feitas após observar o Test
  sejam um novo experimento. A 003 permanece como está e passa a ser o controle negativo:
  em sequência global, o mecanismo não alterou a detecção.
- Q: Chave de agrupamento por origem ou por destino? → A: Destino. No CICIDS2017 o atacante
  é um único IP externo; agrupar por origem tornaria o contexto quase todo ataque e o
  resultado mediria um atalho de identidade, não memória de longo alcance. A vítima recebe
  tráfego benigno e malicioso misturado. O agrupamento por origem existe apenas como
  ablação para **quantificar** o atalho, nunca como resultado principal.
- Q: A chave de entidade pode virar feature? → A: Nunca. Ela existe só no índice de
  sequência, armazenada como hash, e é usada exclusivamente para decidir quais flows
  anteriores compõem a janela. O vetor de features continua o da 003 (69 colunas, sem
  identificadores).
- Q: O que o embargo corrige? → A: A adjacência entre segmentos de Train e de Validation
  (MR‑202 da 003), que faz o contexto longo aprender a vizinhança temporal e explica o
  descolamento crescente entre Validation e Test com L. Um segmento de descarte entre
  partições impede que alvos de Train e de Validation sejam vizinhos imediatos.
- Q: O histórico de um host pode atravessar a fronteira de segmento de partição como
  contexto? → A: Sim, **apenas como contexto**. A janela usa os L flows anteriores do
  mesmo destino dentro do mesmo arquivo/dia, ainda que estejam em segmentos de Train, de
  outra partição ou de gap; a partição do **alvo** decide onde a janela é usada (treino,
  seleção ou Test). Nenhum rótulo de contexto é lido; o preprocessing continua ajustado só
  no Train. É assim que um IDS online opera — tem o histórico da vítima. Motivo: blocos de
  Validation e Test têm um único segmento de 300 s (~4.000 flows para todos os hosts);
  restrito ao bloco, janelas completas de 256 por destino sobrariam quase só para vítimas
  de DoS. Isso emenda a decisão da 001/003 de não cruzar blocos e exige teste de que
  rótulos de outras partições não influenciam treino, seleção nem avaliação (MR‑302).
- Q: O que fazer com alvos cujo host tem menos de L flows anteriores? → A: Descartar o
  alvo (só janelas completas, como hoje) e reportar a cobertura por família e partição
  como resultado; a diferença por construção é calculada no conjunto comum de alvos.
  Padding com máscara mudaria o modelo e os caches do MC e fica fora de escopo.
- Q: Comparação GRU_entidade − GRU_global usa a grade da 003 como lado global? → A: Não.
  Os dois lados rodam sobre a **mesma preparação com embargo** desta feature; caso
  contrário a diferença misturaria construção de sequência com mudança de split. A 003
  entra apenas como referência histórica.

## User Scenarios & Testing *(mandatory)*

O ator é o pesquisador responsável pelo TCC. P1 constrói o desenho que permite responder à
pergunta central em sequências com estrutura; P2 mede o que precisa ser declarado para o
resultado ser interpretável; P3 é opcional e depende de orçamento.

### User Story 1 - US-021 — Embargo entre partições (Priority: P1)

Como pesquisador, quero um segmento de descarte entre segmentos de partições diferentes,
para que nenhum alvo de Validation ou de Test seja vizinho temporal imediato de um alvo de
Train e a preferência da Validation por contexto longo não reflita adjacência.

**Why this priority**: sem embargo, qualquer melhora de detecção sob sequências por
entidade continuaria sob a suspeita registrada na 003 (Validation prefere L maior enquanto
o Test piora). O embargo é pré‑condição para interpretar os demais resultados.

**Independent Test**: preparar uma fonte construída com dois arquivos de minuto e padrão
`[train, train, gap, validation, gap, test, gap]`; conferir que flows de segmentos `gap` não
são alvo em nenhuma partição, que as contagens por partição excluem os gaps, que o manifesto
registra os segmentos descartados e que nenhuma janela de Train tem alvo a menos de um
segmento de um alvo de Validation ou de Test — **inclusive na fronteira entre o último
segmento de um ciclo do padrão e o primeiro do ciclo seguinte** (o padrão é aplicado
ciclicamente dentro de cada arquivo; por isso termina em `gap`).

**Limitação declarada**: o embargo separa **alvos**. Com alcance `file` (FR‑304) o
**contexto** de um alvo de Validation ou Test contém flows de segmentos de Train do mesmo
host, e o de um alvo de Train do ciclo seguinte contém flows de Validation/Test. Não há
leitura de rótulo, mas a diferença "contexto sob embargo" (GRU_glob256 − GRU1) continua
refletindo, em parte, sobreposição de contexto entre partições; a fração de contexto por
partição de origem é reportada (FR‑306) e discutida na análise.

**Acceptance Scenarios**:

1. **Given** `split.pattern` com posições `gap`, **When** a preparação roda, **Then** os
   flows dos segmentos `gap` não pertencem a Train, Validation nem Test como alvos, o
   manifesto lista quantos flows e segmentos foram descartados por arquivo, e a atribuição
   continua cega a rótulos e determinística.
2. **Given** um padrão sem `gap`, **When** a preparação roda, **Then** o comportamento é
   idêntico ao da estratégia da 003 (compatibilidade preservada, sem alterar o hash de
   preparações existentes).
3. **Given** um padrão em que `gap` deixa uma partição vazia em um arquivo, **When** a
   preparação roda, **Then** a partição vazia no arquivo é registrada e a preparação só
   falha se a partição ficar vazia no conjunto.

---

### User Story 2 - US-022 — Sequências por host de destino (Priority: P1)

Como pesquisador, quero que a janela de cada flow alvo seja formada pelos L flows anteriores
dirigidos ao **mesmo host de destino**, na ordem causal admitida, para que o contexto
contenha o histórico da entidade atacada e o mecanismo de memória tenha o que recuperar.

**Why this priority**: é a mudança que responde à pergunta do projeto. Brute force
(tentativas repetidas), bot (beaconing periódico), DoS lento (conexões persistentes) e
PortScan (rajada de flows curtos) têm estrutura sequencial **por entidade**, não na ordem
global misturada.

**Independent Test**: sobre uma fonte construída com três destinos intercalados, conferir
que cada janela contém apenas flows do destino do alvo, em ordem de disponibilidade
crescente, terminando no alvo; que nenhuma janela atravessa arquivo, captura ou dia; que a
chave de entidade não aparece em `features.npy` nem em `feature_names`; e que o índice é
determinístico e reproduzível a partir da preparação.

**Acceptance Scenarios**:

1. **Given** `sequence.key = destination_host`, **When** o índice de sequência é
   construído, **Then** para cada alvo `t` a entrada é `x[t-L+1..t]` restrita aos flows com
   a mesma chave de destino, com todos os ranks de disponibilidade ≤ ao do alvo e nenhum
   flow posterior; `y[t]` é o rótulo do alvo.
2. **Given** um destino com menos de L flows anteriores admissíveis, **When** o índice é
   construído, **Then** o alvo é descartado e o índice registra quantos alvos por partição
   e por família ficaram sem janela completa.
3. **Given** a mesma preparação, **When** `sequence.key = global` e `sequence.history =
   block`, **Then** o índice é idêntico ao da 003 sobre essa preparação (a construção
   global da 003 permanece disponível e inalterada).
4. **Given** um flow de Validation ou Test, **When** a janela é construída, **Then**
   nenhum flow posterior ao alvo e nenhum flow de outro arquivo ou dia entra na janela;
   flows anteriores do mesmo destino em segmentos de outra partição ou de gap entram
   **apenas como contexto**, sem rótulo, e a partição do alvo decide o uso da janela.
5. **Given** o índice por entidade em Train, **When** o treino, a seleção ou o class
   weight são calculados, **Then** apenas rótulos de alvos de Train são usados; um teste
   (i) altera os rótulos de gap e de Test e confirma que índice de Train, treino, class
   weight e seleção não mudam, e (ii) altera os rótulos de Validation e confirma que
   índice de Train, class weight e a loss de treino por epoch não mudam (a seleção lê os
   alvos de Validation por desenho, como na 003, e pode mudar).

---

### User Story 3 - US-023 — Grade e diferenças pré‑registradas (Priority: P1)

Como pesquisador, quero uma grade mínima sobre a mesma preparação com embargo — construção
global e por entidade, GRU e GRU + Memory Caching, três seeds, L = 256, com o controle
L = 1 — e diferenças pareadas declaradas antes de treinar, para que o resultado seja
interpretável seja ele positivo, nulo ou negativo.

**Why this priority**: sem o lado global na mesma preparação, a diferença por construção
se confunde com a mudança de split; sem o pré‑registro, qualquer leitura vira seleção
pós‑hoc.

**Independent Test**: os perfis da grade existem, diferem entre si apenas em
`sequence.key`, `sequence.length` e `model`, compartilham `sequence.history = file`, compartilham `split`, `preprocessing`,
`training`, `evaluation` e seeds; o pré‑registro (esta spec) lista as diferenças a medir e o
conjunto de alvos comuns antes de qualquer `train`.

**Acceptance Scenarios**:

1. **Given** a preparação com embargo, **When** a grade roda, **Then** existem os
   experimentos `cicids-entity-L256` (`sequence.key = destination_host`),
   `cicids-global-embargo-L256` (`sequence.key = global`), ambos com `sequence.history =
   file`, e `cicids-embargo-L1` (controle sem contexto, idêntico para as duas construções), cada um com GRU e MC × seeds 42, 43,
   44, freeze, uma avaliação de Test e comparação.
2. **Given** as avaliações, **When** a análise é escrita, **Then** ela reporta as quatro
   diferenças pré‑registradas: **MC_ent − GRU_ent** (mecanismo sob estrutura),
   **GRU_ent − GRU_glob** (construção), **MC_glob − GRU_glob** (replicação da 003 sob
   embargo) e **GRU_glob256 − GRU1** (contexto sob embargo), em PR‑AUC e em Recall/FPR no
   limiar de Validation, com média e dispersão por seed.
3. **Given** que as construções global e por entidade cobrem conjuntos diferentes de
   alvos, **When** GRU_ent − GRU_glob é calculada, **Then** ela é calculada sobre o
   **conjunto comum de alvos** (flows com janela completa nas duas construções), e a
   cobertura de cada construção é reportada ao lado, por partição e por família.
4. **Given** as famílias, **When** o recall por família é reportado, **Then** brute_force,
   bot, dos (variantes lentas: slowloris, slowhttptest) e portscan são declaradas famílias
   com estrutura sequencial esperada, e ddos, dos hulk/goldeneye e web_attack são
   declaradas controles sem estrutura esperada; a expectativa pré‑registrada é que o efeito
   do mecanismo, se existir, concentre‑se no primeiro grupo.

---

### User Story 4 - US-024 — Cobertura, composição do contexto e ablação do atalho (Priority: P2)

Como pesquisador, quero medir quanto do Test cada construção cobre, quão homogêneo é o
contexto de cada janela e quanto do resultado por entidade um agrupamento por **origem**
capturaria, para declarar honestamente o que a construção por entidade está medindo.

**Why this priority**: no CICIDS2017 as vítimas de DoS recebem milhares de flows de ataque
por minuto; uma janela por destino durante um ataque é quase toda ataque. O contexto
homogêneo é legítimo para um IDS que mantém estado por vítima, mas precisa ser
quantificado para que ganhos não sejam lidos como memória de longo alcance quando são
composição local.

**Independent Test**: sobre a preparação real, um relatório de índice por construção e
partição registra cobertura por família, distribuição do intervalo de disponibilidade das
janelas e a fração média de flows de ataque no contexto por família do alvo — sem ler
rótulos de Test antes do freeze (o relatório de Test só é produzido após a avaliação
autorizada).

**Acceptance Scenarios**:

1. **Given** o índice por entidade, **When** o diagnóstico roda em Train e Validation,
   **Then** ele reporta, por família do alvo, a fração de flows de ataque no contexto e o
   intervalo de disponibilidade coberto pela janela, em unidades de rank e em segundos.
2. **Given** um perfil de ablação `sequence.key = source_host`, **When** ele roda como
   experimento de desenvolvimento, **Then** seus resultados são rotulados como ablação de
   atalho, nunca entram nas diferenças pré‑registradas e não abrem o Test (ficam em
   Validation).

---

### User Story 5 - US-025 — Segmentos de 60 s para PortScan (Priority: P3)

Como pesquisador, quero uma preparação secundária com segmentos de 60 s e o mesmo embargo,
para que a rajada de PortScan (minutos) apareça no Test e o recall dessa família deixe de
ser indisponível.

**Why this priority**: PortScan é a família com estrutura sequencial mais clara e não tem
positivos no Test da 003. Depende de orçamento de Colab; se não couber, a limitação
permanece declarada. A decisão de executar é **exclusivamente orçamentária** e MUST ser
tomada e registrada antes de ler as avaliações de Test da grade de 300 s; não pode ser
condicionada ao resultado observado.

**Independent Test**: a preparação de 60 s registra positivos de portscan em Train,
Validation e Test na composição sem rótulos de Test (contagens só após a avaliação
autorizada); a grade mínima sobre ela é a mesma da US‑023.

**Acceptance Scenarios**:

1. **Given** `split.segment_seconds = 60` com o mesmo padrão com gaps, **When** a
   preparação roda, **Then** o manifesto registra os segmentos por partição e a
   composição por família de Train e Validation inclui portscan.

---

### Edge Cases

- Destino com menos de L flows anteriores no mesmo arquivo/dia ⇒ alvo descartado
  (FR‑305); o índice registra a perda por partição e família.
- Contexto que inclui flows de segmentos de Train para um alvo de Test ⇒ permitido
  (FR‑304); os flows entram sem rótulo e o teste de MR‑302 prova que rótulos de outras
  partições não influenciam nada.
- Destino que só aparece em uma partição ⇒ nada muda; a chave não é feature e não há
  ajuste por entidade.
- Colisão de hash de chave ⇒ dois hosts tratados como um; o hash tem largura suficiente
  para tornar isso desprezível e o manifesto registra a função e o sal usados (não os IPs).
- Mesmo IP em dias diferentes ⇒ dia/arquivo continua fronteira intransponível; a
  entidade recomeça a cada arquivo.
- Janela por destino durante DDoS ⇒ contexto homogêneo de ataque; medido por US‑024 e
  declarado, não corrigido.
- Bloco de Test com poucos flows (o menor na 003 tem 52) ⇒ com alcance `file` as duas
  construções buscam histórico em segmentos anteriores do mesmo dia; com alcance `block`
  (regra da 003) o bloco pode não gerar alvo. A grade usa o mesmo alcance nos dois lados
  para que a diferença por construção meça só a chave.
- Padrão com `gap` em fonte curta ⇒ partição vazia no arquivo é permitida; vazia no
  conjunto é erro.
- Empate de rank de disponibilidade entre flows do mesmo destino no mesmo minuto ⇒ ordem
  estável de arquivo, como na 002; a limitação intra‑minuto permanece declarada.

## Scientific Context & Scope *(mandatory)*

### Research contribution

A 003 respondeu à pergunta central para sequências na ordem global de flows: o Memory
Caching não alterou a detecção (MC256 − GRU256 dentro da dispersão), reduziu a variância
entre seeds e custou 6–11% de throughput; o gate concentra 61% no segmento recente. O
diagnóstico é que a ordem global mistura hosts e não oferece pista distante relevante, e
que a Validation adjacente ao Train infla a preferência por contexto longo. Esta feature
testa a hipótese restante: **memória de longo alcance ajuda quando a sequência tem
estrutura por entidade?** Se a resposta for não, o projeto conclui, com dois desenhos, que
o mecanismo não é adequado a flows de rede agregados dessa forma; se for sim, delimita em
quais famílias.

### Experiment classification

Infraestrutura (split com embargo, chave de sequência, diagnóstico de índice), perfis e
pré‑registro. Execuções sobre fontes construídas são desenvolvimento. A ablação por origem é
desenvolvimento. Os experimentos `cicids-entity-L256`, `cicids-global-embargo-L256` e
`cicids-embargo-L1` são finais após freeze e avaliação com Test intocado até então.

### In scope

- Posições `gap` no padrão do split por blocos, com manifesto dos descartes.
- `sequence.key` com valores `global` (atual), `destination_host` e, apenas para ablação,
  `source_host`; chave persistida como hash no índice de split.
- `sequence.history` com valores `block` (regra da 003) e `file` (histórico do mesmo dia
  como contexto); descarte de janelas incompletas com cobertura reportada (FR‑304, FR‑305).
- Diagnóstico de índice: cobertura por família, intervalo coberto, composição do contexto.
- Perfis da grade mínima e da preparação secundária de 60 s.
- Comparação sobre conjunto comum de alvos entre construções.
- Análise `results/cicids-entity/analysis.md` com as diferenças pré‑registradas.

### Out of scope

- Qualquer mudança em modelo, gate, loss, otimizador, seeds, hidden size, L da referência
  (256), segmento do MC (64) ou orçamento de epochs.
- Chave por conexão de cinco tuplas, por porta ou por par origem‑destino como resultado
  principal (o par pode ser ablação futura, não desta feature).
- Estado carregado entre janelas (streaming) e benchmark em streaming.
- Padding ou máscara de comprimento variável no modelo (decidido: janelas incompletas são
  descartadas).
- Multiclasse, outros datasets, outras arquiteturas.

### Hypothesis handling

Resultados negativos, nulos e condicionais são válidos. As quatro diferenças de US‑023 são
fixadas antes de treinar; a métrica primária no Test é PR‑AUC, seguida de Recall e FPR no
limiar de Validation. Um ganho de MC_ent − GRU_ent restrito às famílias com estrutura
esperada, com controles estáveis, é a evidência positiva pré‑registrada; ganho concentrado
nos controles ou explicado pela homogeneidade do contexto (US‑024) é lido como composição,
não como memória. Três seeds descrevem, não inferem; nenhum teste de significância é
prometido.

Limitações que a análise MUST declarar junto às diferenças: (1) o embargo isola alvos, não
contexto (US‑021); (2) a diferença por construção GRU_ent − GRU_glob, mesmo no conjunto
comum de alvos de Test, inclui a diferença dos conjuntos de **Train** (cobertura por
destino menor que a global, stride por chave, class weight e número de janelas por epoch
distintos), que MUST ser reportada lado a lado; (3) a 004 redistribui os mesmos dias da 003
em ciclos diferentes: a sobreposição entre partições da 003 e da 004 MUST ser medida cega a
rótulos (fração dos alvos de Test da 004 que eram Train, Validation ou Test na 003) e
declarada, porque os agregados de Test da 003 eram conhecidos ao desenhar esta feature.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-301**: `split.pattern` MUST aceitar a posição `gap`; segmentos `gap` não fornecem
  alvos a nenhuma partição e o manifesto MUST registrar, por arquivo, segmentos e flows
  descartados. Um padrão sem `gap` MUST produzir exatamente o manifesto e o hash da
  estratégia da 003.
- **FR-302**: Os índices persistidos da preparação MUST registrar uma chave de entidade
  por flow como hash (função e sal declarados em um artefato da preparação), derivada do
  IP de destino e, para a ablação, do IP de origem; os IPs em claro MUST NOT ser gravados
  em índice, manifesto, registro ou log. A chave MUST NOT alterar o índice de split nem o
  `split_hash` de padrões sem `gap` (FR‑301).
- **FR-303**: `sequence.key` MUST aceitar `global`, `destination_host` e `source_host`;
  a chave MUST NOT constar de `features.npy` nem de `feature_names`. Com `global` e
  alcance `block` (FR‑304) o índice MUST ser idêntico ao da 003 sobre a mesma preparação.
- **FR-304**: `sequence.history` MUST aceitar `block` (regra da 003: a janela não sai do
  bloco do alvo) e `file` (a janela usa os L flows anteriores da mesma chave dentro do
  mesmo arquivo/captura/dia, inclusive de segmentos de outra partição ou de gap, **apenas
  como contexto**; a partição do alvo decide o uso da janela). Arquivo, captura e dia
  permanecem fronteiras intransponíveis nos dois alcances. Os experimentos finais desta
  feature MUST usar `file` nas duas construções, de modo que a diferença por construção
  meça apenas a chave.
- **FR-305**: Um alvo cuja chave não tem L flows anteriores admissíveis MUST ser
  descartado (somente janelas completas); o índice MUST registrar a perda por partição e
  por família, e a comparação entre construções MUST usar o conjunto comum de alvos
  (FR‑307). Padding com máscara está fora de escopo.
- **FR-306**: O índice de sequência MUST reportar, sem entrar no hash, cobertura de alvos
  por família, o intervalo de disponibilidade coberto (ranks e segundos) e a fração de
  flows de ataque no contexto por família do alvo; para Test, somente após avaliação
  autorizada. Rótulos de flows de gap MAY ser persistidos exclusivamente para este
  diagnóstico; treino, class weight e seleção MUST NOT lê‑los, e flows de Test no
  contexto contam como sem rótulo antes da autorização.
- **FR-307**: A comparação MUST aceitar dois experimentos sobre a mesma preparação com
  `sequence.key` diferentes e calcular as diferenças sobre o conjunto comum de alvos,
  identificando os flows por `flow_id`, além das diferenças sobre a cobertura própria de
  cada um.
- **FR-308**: Os perfis `configs/final/entity-L256.json`,
  `global-embargo-L256.json` e `embargo-L1.json` MUST diferir entre si apenas em
  `sequence.key` e `sequence.length` (`model.segment_size` permanece 64 em todos, como em
  `reference-L1.json` da 003), com `sequence.history = file` em todos; o perfil
  `configs/development/entity-source-ablation.json` MUST ser `experiment_kind =
  development`.
- **FR-309**: A preparação com embargo MUST ter identificador próprio
  (`cicids2017-blocked-embargo-v1`) e a de 60 s (`cicids2017-blocked-embargo-60s-v1`);
  nenhuma delas reutiliza diretórios ou hashes da 003.
- **FR-310**: A avaliação e a comparação MUST reportar recall por família separando as
  famílias com estrutura sequencial esperada dos controles, conforme US‑023.
- **FR-311**: O `inspect` MUST funcionar sobre índices por entidade e registrar, por janela,
  a chave de entidade em hash e o intervalo coberto, para que a leitura do gate possa ser
  feita em janelas com ataque e não apenas nas primeiras janelas benignas.
- **FR-312**: Toda execução final MUST registrar `sequence.key`, `sequence.history`, o
  padrão com gaps, os descartes do embargo e a perda por janelas incompletas no protocolo
  congelado.

### Scientific and Methodological Requirements

- **MR-301 — Causalidade por entidade**: para o alvo `t`, a janela contém apenas flows da
  mesma entidade com rank de disponibilidade ≤ ao do alvo, em ordem crescente, terminando
  no alvo; a limitação intra‑minuto da 002/003 permanece declarada.
- **MR-302 — Fronteiras**: arquivo, captura e dia são intransponíveis para o histórico de
  uma chave; com alcance `file` a fronteira de segmento de partição é atravessada apenas
  como contexto sem rótulo. Um teste MUST demonstrar que (i) alterar os rótulos de gap e
  de Test não muda o índice de Train, o treino, o class weight nem a seleção, e (ii)
  alterar os rótulos de Validation não muda o índice de Train, o class weight nem a loss
  de treino por epoch (a seleção usa os alvos de Validation por desenho).
- **MR-303 — Embargo**: alvos de Train e alvos de Validation ou Test MUST estar separados
  por ao menos um segmento descartado, também na fronteira entre ciclos consecutivos do
  padrão dentro de um arquivo; como o padrão é cíclico, o padrão de referência MUST
  terminar em `gap` (`[train ×5, gap, validation, gap, test, gap]`, nominal 50/10/10 com
  30% descartado). A atribuição continua cega a rótulos.
- **MR-304 — Chave não é feature**: a chave de entidade MUST NOT entrar no vetor de
  entrada, no preprocessing, no class weight nem em qualquer decisão de seleção; existe
  apenas para compor a janela.
- **MR-305 — Atalho declarado**: a ablação por origem MUST ser reportada como
  quantificação de atalho de identidade; um resultado por destino cujo ganho desapareça
  quando o contexto é homogêneo MUST ser lido como composição, não como memória.
- **MR-306 — Comparação justa**: GRU e MC compartilham preparação, índice, seeds,
  preprocessing, loss, seleção e avaliação; entre construções, a comparação primária é no
  conjunto comum de alvos de Test, e a diferença de conjuntos de Train entre construções
  (janelas, positivos, class weight) MUST ser declarada ao lado como fator confundido.
- **MR-307 — Test**: aberto uma vez por experimento, após freeze, nunca para a ablação;
  nenhuma estatística de rótulos de Test é lida antes disso, inclusive pelos diagnósticos
  de índice. Toda releitura posterior de rótulos de Test (comparação entre construções,
  relatório de índice, inspeção) MUST ser registrada em `test-access.jsonl` com sua
  finalidade.

### Key Entities *(include if feature involves data)*

- **Entidade**: host de destino (ou de origem, na ablação) de um flow, representada por um
  hash salgado no índice de split; define a sequência, nunca o vetor de entrada.
- **Janela por entidade**: os L flows anteriores da mesma entidade, dentro das fronteiras
  admissíveis, com alvo `y[t]`; registra `flow_id` do alvo, chave, bloco e intervalo
  coberto; janelas incompletas não existem no índice — sua perda é registrada como
  cobertura por partição e família.
- **Segmento gap**: segmento temporal cujos flows não são alvo de nenhuma partição; com
  alcance `file` seus flows podem ser contexto sem rótulo para treino, seleção e
  avaliação; seus rótulos existem apenas no diagnóstico de composição (FR‑306).
- **Conjunto comum de alvos**: interseção, por `flow_id`, dos alvos com janela válida nas
  construções global e por entidade sobre a mesma preparação e partição.

### Required Verification

- Testes unitários: posição `gap` (descartes, compatibilidade sem gap, partição vazia);
  chave de entidade em hash (ausência de IPs em claro, ausência nas features); índice por
  chave (só a mesma chave, ordem causal, fronteiras de arquivo/dia, descarte de janelas
  incompletas, determinismo); alcance `block` versus `file`; igualdade do índice
  `global`+`block` com o da 003; diagnóstico de contexto sem leitura de Test.
- Integração: cadeia completa sobre fonte construída com três destinos intercalados,
  embargo, `destination_host`, GRU e MC, freeze, avaliação e comparação no conjunto comum;
  teste de que a ablação por origem não abre o Test; teste de que alterar rótulos de
  Validation e Test não muda índice de Train, treino, class weight nem seleção com alcance
  `file`.
- Notebook: apenas orquestra a grade sobre a nova preparação, como na 003.

## Success Criteria *(mandatory)*

- **SC-301**: Sobre a fonte real com embargo, nenhum alvo de Validation ou Test está a
  menos de um segmento de um alvo de Train; o manifesto registra os descartes.
- **SC-302**: Sobre a fonte real, o relatório do índice por destino declara a cobertura dos
  alvos por família e partição em Train e Validation, com a composição do contexto; se a
  cobertura de Validation ficar abaixo de 50% dos alvos, a grade não roda antes de o
  desenho ser revisto e registrado; a cobertura de Test é reportada após a avaliação
  autorizada.
- **SC-303**: A grade mínima produz, para cada um dos três experimentos finais, seis runs
  selecionados, freeze, uma avaliação de Test e comparação, com ambiente identificado e
  eventos publicados no MLflow local.
- **SC-304**: A análise reporta as quatro diferenças pré‑registradas com média e dispersão,
  o recall por família separando estrutura esperada de controles, a diferença por
  construção no conjunto comum de alvos e o custo no mesmo ambiente; a conclusão é
  compatível com o sinal observado, inclusive se nulo.
- **SC-305**: A ablação por origem quantifica o atalho em Validation e é reportada como
  tal, fora das diferenças pré‑registradas.
- **SC-306**: Uma segunda execução da preparação com embargo reproduz a identidade
  portátil das partições e o `preprocessing_hash`.

## Assumptions

- Os arquivos `GeneratedLabelledFlows` continuam a fonte admitida (002); `Destination IP` e
  `Source IP` existem em todos os arquivos e são descartados das features como hoje.
- Orçamento: a grade mínima são 18 runs finais em L = 256/1 (três experimentos × dois
  modelos × três seeds), estimados em cerca de três sessões de Colab T4 com base nas
  ~2 h por seis runs da 003; a preparação de 60 s (US‑025) só roda se sobrar sessão.
- A entidade por destino é a escolha principal por ser a que um IDS defensivo mantém como
  estado (por vítima) e por não coincidir com o IP fixo do atacante; o par origem‑destino
  fica para trabalho futuro.
- O hash da chave usa sal fixo e declarado em um artefato da preparação
  (`context/keys.json`, referenciado em `prepared.json`), suficiente para reprodutibilidade
  e para não gravar IPs em claro. Trata‑se de **pseudonimização**, não de anonimização: o
  sal é público no repositório e quem o tem reidentifica IPs por dicionário; aceitável
  porque os IPs do CICIDS2017 são de laboratório, e a minimização se aplica por princípio
  (XVII).
- A 003 não é re‑executada: seus resultados ficam como controle negativo e referência
  histórica, com a ressalva de split sem embargo declarada na análise.
