# Research — Sequências por entidade com embargo entre partições

**Feature**: [spec.md](spec.md) · **Data**: 2026-09-15

Fatos citados abaixo foram medidos na preparação real `data/processed/cicids2017-blocked-v1`
(feature 003) e, quando indicado, diretamente nos CSV `GeneratedLabelledFlows` **sem ler a
coluna de rótulo** (contagens de flows por IP de destino e de origem por arquivo). Nenhuma
estatística de rótulos de Test da futura preparação com embargo foi lida; a preparação
`cicids2017-blocked-embargo-v1` ainda não existe.

## R-01 — Posição `gap` no padrão e compatibilidade do manifesto

- **Fato**: `create_split` atribui a partição pela posição do segmento no padrão; o
  manifesto `split.json` é selado por `split_hash`, que inclui `index_sha256` do
  `split-index.sqlite`. Qualquer coluna ou linha nova no índice muda o hash.
- **Decision**: `gap` é uma posição admitida em `split.pattern`. Flows de segmentos `gap`
  **não entram** na tabela `flows` do índice de split (não são alvo de nenhuma partição);
  o manifesto ganha a seção `embargo` com `gap_segments`, `gap_flows` e a lista por
  arquivo (`by_origin_block`) **apenas quando o padrão contém `gap`**. Um padrão sem `gap`
  percorre exatamente o código de hoje e produz manifesto e `split_hash` idênticos aos da
  003 (teste dourado sobre as fixtures de minuto).
- **Rationale**: FR‑301 exige identidade com a 003 para padrões sem gap; emitir chaves
  nulas no manifesto ou colunas novas no SQLite quebraria isso. A regra "cada flow em uma
  única partição" da 001/003 vira "cada flow alvo em uma única partição; flows de gap não
  são alvo".
- **Alternatives considered**: `split = "gap"` como quarta partição na tabela `flows`
  (rejeitado: muda o índice e o hash de toda preparação, e `PARTITIONS` é usado como
  contrato em dezenas de pontos); implementar o embargo como filtro no índice de
  sequência (rejeitado: MR‑303 pede que a atribuição seja propriedade do split e do
  manifesto, cega a rótulos e auditável sem construir janelas).
- **Partição vazia**: com `gap`, um arquivo curto pode não ter segmento de Validation ou
  Test; a regra atual (erro só se a partição fica vazia **no conjunto**) já cobre o caso.
  O manifesto passa a listar `empty_partitions_by_origin_block` quando isso ocorre.

## R-02 — Onde vive o contexto quando a janela atravessa partições

- **Fato**: hoje `features.npy` existe por partição, na ordem de posição da partição;
  `test/features.npy` só é materializado por uma avaliação autorizada. Com
  `sequence.history = file` um alvo de Validation precisa dos L flows anteriores do mesmo
  destino no mesmo arquivo, que podem estar em Train, em gap ou (padrão cíclico) em um
  segmento de Test anterior do mesmo dia.
- **Decision**: a preparação escreve um **armazém de contexto** `context/` com todos os
  flows admitidos de cada arquivo, na ordem de disponibilidade (rank, `flow_id`):
  `context/features.npy` (float32, transformado com o preprocessing ajustado só em
  Train), `context/index.sqlite` (posição, origin block, rank, partição do flow —
  `train`/`validation`/`test`/`gap` —, posição na partição, hashes de entidade) e
  `context/labels.npy` (int8: 0/1 para train, validation e gap; **−1 para Test**). Os
  rótulos de Test continuam existindo apenas em `test/labels.npy`, escrito exclusivamente
  por `materialize_test` após autorização. O armazém é escrito apenas quando o perfil da
  preparação declara `sequence.history = file`; `prepared.json` registra
  `context_store.available`.
- **Consequência declarada**: as **features** dos flows de Test ficam legíveis como
  contexto sem rótulo desde a preparação. É o que a spec decidiu (Clarifications: "ainda
  que estejam em segmentos de Train, de outra partição ou de gap") e o que um IDS online
  tem (o histórico da vítima). A leitura literal do princípio I ("conjunto de teste
  indisponível") conflitava com isso; a emenda 1.1.0 da constituição (2026-09-15)
  delimita o que MUST ficar indisponível (rótulos, alvos, estatísticas, sinal de seleção)
  e admite linhas de features de Test como contexto causal sem rótulo sob quatro
  condições, todas cumpridas aqui. O que a constituição protege — rótulos de Test,
  avaliação em Test, seleção contra Test — continua atrás do gate de `open_test_access`: nenhum
  rótulo de Test é lido, nenhum alvo de Test é classificado e nenhuma estatística de Test
  é calculada antes do freeze. O teste de integridade que hoje exige a ausência de
  `test/features.npy` passa a exigir a ausência de `test/labels.npy`, `test/families.npy`
  e de qualquer leitura do `context/` com `partition = test` como **alvo**.
- **Alternatives considered**: (a) excluir flows de Test do contexto (rejeitado: abre
  "buracos" nas janelas de Train que sucedem um segmento de Test, enquanto no Test a
  janela teria os flows mais recentes; a construção deixaria de ser a mesma nas três
  partições e a diferença por construção ficaria confundida); (b) materializar
  `context/features.npy` só para train/validation/gap e completar Test na avaliação
  (rejeitado: o índice de Train mudaria após a avaliação, quebrando determinismo e
  `sequence_index_hash`); (c) manter `history = block` (rejeitado pela spec: blocos de
  Validation e Test têm um único segmento de 300 s e sobrariam janelas completas quase só
  para vítimas de DoS).
- **Custo**: 2.830.743 × 69 × 4 bytes ≈ 780 MB a mais no disco do runtime (a preparação
  de 003 ocupa ~750 MB de features). No Colab a preparação já é feita em
  `/content/scratch`, fora do Drive; nada muda no notebook além do perfil.

## R-03 — Chave de entidade como hash e onde persistir

- **Fato**: `Destination IP` e `Source IP` existem em todos os oito arquivos admitidos e
  hoje são descartados por `IDENTIFIERS` antes de `numeric_features`; nunca chegam a
  `features.npy`.
- **Decision**: `entity_key = sha256(salt || ":" || ip_normalizado)[:16]` (128 bits, hex de
  32 caracteres), com `ip_normalizado` = string do CSV com espaços removidos, sem
  interpretar o endereço; `salt` fixo e declarado (`"ids-experiment-entity-v1"`) e função
  registradas em `context/keys.json` e no `prepared.json`. Os dois hashes (destino e
  origem) são calculados no mesmo passo de leitura que já percorre o CSV
  (`_collect_training_arrays`), gravados em `context/index.sqlite` e nunca mantidos em
  claro em memória além do chunk corrente. Nenhum IP vai a manifesto, registro, tracking
  ou log.
- **Interpretação de FR‑302**: "índice de split" é lido como *os índices persistidos da
  preparação*; a chave fica no índice do armazém de contexto (`context/index.sqlite`) e
  não em `split-index.sqlite`, porque acrescentar colunas ali violaria FR‑301 (hash da
  003 para padrões sem gap). Registrado como decisão do plano.
- **Colisão**: 128 bits tornam colisões desprezíveis para < 10⁴ hosts por arquivo (medido:
  8.490 destinos na terça, 9.012 na quarta). O manifesto registra função, sal e largura.
- **Alcance honesto**: é pseudonimização, não anonimização. O sal é versionado e público;
  quem tem o repositório reidentifica IPs por dicionário. O objetivo é não gravar IPs em
  claro em artefatos, registros e tracking (princípio XVII), e é aceitável porque os IPs
  do CICIDS2017 são de laboratório.
- **Alternatives considered**: hash sem sal (rejeitado: sem o sal declarado a função não
  documenta a própria derivação; a proteção contra dicionário é a mesma, nula, nos dois
  casos); ID inteiro sequencial por
  arquivo (rejeitado: dependeria da ordem de leitura e não seria reproduzível entre
  reexecuções sem gravar a tabela IP→id).

## R-04 — Algoritmo do índice por entidade (`entity_history_v1`)

- **Fato medido (cego a rótulos)**: fração de flows cujo host tem ≥ 256 flows no mesmo
  arquivo — destino: 74,7% (terça), 87,2% (sexta PortScan), 84,1% (quarta); origem: 86,3%,
  93,5% e 91,6%. Fração aproximada de flows com janela completa de 256 por destino no
  arquivo inteiro: 70–85%. Os cinco maiores destinos concentram 135.934 / 59.835 / 19.973
  / 18.944 / 8.384 flows na terça. Com `history = file` a cobertura real por partição será
  menor que isso nos primeiros minutos de cada arquivo e maior nas partições tardias.
- **Decision**: para cada partição alvo P, chave K ∈ {`global`, `destination_host`,
  `source_host`} e alcance `file`:
  1. do `context/index.sqlite`, ordenar todos os flows por (`origin_block`, `position`)
     — `position` já é a ordem (rank, `flow_id`) de admissão; `global` usa o próprio
     `origin_block` como valor de chave;
  2. agrupar por (`origin_block`, valor da chave) em **listas de posições** contíguas
     (`context/lists-<key>.npy` derivável, não persistido: ~11 MB em int32 por chave,
     reconstruído a cada carga em segundos);
  3. um flow t da partição P com índice j na sua lista é **alvo elegível** se j ≥ L − 1
     (há L − 1 flows anteriores da mesma chave no mesmo origin block); sua janela é
     `lista[j−L+1 .. j]`, que termina em t, respeita rank ≤ rank(t) e nunca cruza
     arquivo/captura/dia porque o origin block é parte da chave;
  4. o stride é aplicado **por chave**, sobre a sequência de alvos elegíveis da partição P
     em ordem de posição (o análogo do stride por bloco da 003: janelas consecutivas da
     mesma chave se sobrepõem em L − 1 flows); Validation e Test usam stride 1;
  5. o índice persiste os alvos como pares (`key_slot`, `j`) em ordem de posição do
     alvo; `entry(i)` devolve `context_positions` (L posições), `target_flow_id`,
     `partition_position` (posição em `<split>/labels.npy`), `entity_key`, `block_id` do
     alvo e o intervalo de rank coberto;
  6. `sequence_index_hash` cobre `algorithm`, `key`, `history`, `length`, `stride`,
     `split`, `preparation_id`, `num_sequences` e o sha256 dos `flow_id` dos alvos em
     ordem; cobertura e intervalos ficam fora do hash (FR‑306).
- **`history = block`**: o `SequenceIndex` atual (`block_offsets_v1`) permanece
  intocado e é o único caminho quando `history = block`; com `key = global` ele é o índice
  da 003 (FR‑303). `history = block` com `key ≠ global` é rejeitado na configuração: não é
  necessário pela spec e evitaria uma terceira construção sem uso.
- **Leitura de features**: `SequenceDataset` por entidade lê `context/features.npy` em
  memmap e faz `features[context_positions]` (gather de L linhas); para `global` as
  posições são contíguas e o gather degenera na fatia atual. O alvo `y[t]` vem de
  `<split>/labels.npy[partition_position]`, nunca de `context/labels.npy`.
- **Alternatives considered**: persistir as L posições por janela (rejeitado: 256 × 8
  bytes × ~250 mil janelas de Train com stride 8 ≈ 500 MB); padding/máscara (fora de
  escopo por decisão da spec); índice por conexão (fora de escopo).

## R-05 — Diagnósticos do índice sem tocar Test

- **Decision**: dois níveis. (1) `sequence-<split>.json`, escrito pelo `train` como hoje,
  ganha `coverage` (alvos elegíveis e descartados por família do alvo, lendo apenas
  `<split>/families.npy` da própria partição) e `availability_span` em ranks e em
  segundos (`rank_unit_seconds = 1` no método admitido da 002). (2) Um comando novo,
  `sequence-report`, produz `sequence-report-<split>.json` com a **composição do
  contexto** (fração de flows de ataque no contexto por família do alvo, fração de
  contexto sem rótulo, fração do contexto que vem de segmentos de outra partição ou gap) a
  partir de `context/labels.npy`; para `test` ele exige `require_test_opened` e junta
  `test/labels.npy` pelo `partition_position`. Flows de Test que sirvam de contexto a alvos
  de Train/Validation contam como **sem rótulo** antes da autorização.
- **Rationale**: o `train` continua sem ler rótulo de contexto (MR‑302); o relatório é
  separado, reproduzível e nunca abre Test por conta própria (MR‑307).
- **`inspect`**: aceita índices por entidade; cada amostra registra `entity_key`,
  `availability_span` e `context_partitions`; ganha `--targets any|attack|benign` para
  escolher as primeiras `limit` janelas cujo alvo tem a classe pedida (rótulos de
  Validation, ou de Test já aberto) — FR‑311.

## R-06 — Comparação entre construções no conjunto comum de alvos

- **Fato**: `evaluate` guarda métricas agregadas; os logits por alvo não são persistidos,
  e `compare` só opera dentro de um experimento.
- **Decision**: cada avaliação passa a gravar `evaluations/<id>/predictions.npy` (float32,
  um logit por janela na ordem do índice de Test) e `predictions.json` (`sha256`,
  `num_sequences`, `sequence_index_hash`, `flow_ids_hash`). Um comando novo,
  `compare-constructions --experiment-id A --experiment-id B`, exige as duas comparações
  válidas, verifica mesma `preparation_hash`, mesmos seeds, mesmos `feature_names`, mesma
  `length` e `history`, e **chaves diferentes**; reconstrói os `flow_id` dos alvos de cada
  índice a partir da preparação (Test já aberto nos dois experimentos, verificado em
  `test-access.jsonl`), intersecta por `flow_id`, recalcula PR‑AUC, ROC‑AUC e
  Recall/FPR/Precision/F1 no limiar de Validation de cada run sobre o conjunto comum, e
  escreve `results/<A>/construction-comparisons/<id>/` com as diferenças B − A por seed
  (média e desvio), a cobertura de cada construção por partição e família e as métricas na
  cobertura própria. Tamanho: ~1,6 MB por run de L = 256 (≈ 400 mil logits float32);
  ~29 MB para a grade — versionável, mas listado no plano para decisão consciente.
- **Alternatives considered**: reavaliar os checkpoints sobre o conjunto comum (rejeitado:
  reabriria Test uma segunda vez por experimento, MR‑307); guardar `flow_id` ao lado de
  cada logit (rejeitado: 64 bytes por janela, 25 MB por run; os ids são reconstruíveis
  deterministicamente do índice).

## R-07 — Configuração, valores padrão e guarda da ablação

- **Decision**: `sequence.key` (padrão `global`) e `sequence.history` (padrão `block`)
  são **opcionais** na validação e preenchidos em `effective()`; assim os perfis da 003 e
  os registros existentes continuam válidos e reproduzíveis. `key = source_host` exige
  `experiment_kind = development`; `freeze` recusa qualquer experimento com
  `key = source_host` ("ablação de atalho: somente Validation"), logo `evaluate`, `inspect
  --split test` e `compare` são inalcançáveis para ela. `compare --partition validation`
  agrega, sem protocolo nem Test, as métricas de Validation da melhor epoch
  (`selection_summary` + `history.jsonl`) por modelo e seed e rotula o registro como
  `partition = validation` e `ablation = true` quando `key = source_host`.
- **Rationale**: US‑024 e MR‑305 exigem que a ablação seja reportada como quantificação de
  atalho, fora das diferenças pré‑registradas e sem abrir Test.
- **Perfis**: `configs/final/entity-L256.json`, `global-embargo-L256.json` e
  `embargo-L1.json` diferem só em `sequence.key`, `sequence.length` e nomes de arquivo;
  `model.segment_size` fica 64 em todos, como `reference-L1.json` da 003 (em L = 1 há um
  único segmento e o MC reduz‑se à baseline). O `experiment_id` é dado na linha de
  comando/notebook (`cicids-entity-L256`, `cicids-global-embargo-L256`,
  `cicids-embargo-L1`). Os três compartilham `source`, `split` e `preprocessing`, condição
  que `create_run` já impõe para uma preparação compartilhada. Perfis `-60s` (US‑025)
  mudam apenas `split.segment_seconds` e por isso exigem preparação própria
  (`cicids2017-blocked-embargo-60s-v1`).

## R-08 — Fonte construída com destinos intercalados

- **Decision**: variante sintética `entity_interleaved_v1`: K entidades (padrão 3) cujos
  flows são intercalados em ordem global; cada entidade carrega um fluxo de bits em ±2 em
  `x0`, e o rótulo do flow t da entidade e é o bit do flow t − D **da mesma entidade**
  (D = L − 1), como em `delayed_copy_v1` mas por entidade. O CSV traz `destination ip` e
  `source ip` sintéticos (`10.0.0.<e>` e `10.1.0.<e>`, ou embaralhados para a ablação),
  que `IDENTIFIERS` já exclui das features. Na construção global a pista de t − D da
  entidade está a ~K·D posições atrás e sai da janela; na construção por entidade fica
  exatamente na primeira posição. Isso dá um teste de integração com diferença esperada
  de sinal conhecido e um probe de desenvolvimento (`configs/development/probe-entity-L64.json`).
- **Rationale**: US‑022 pede uma fonte com três destinos intercalados para provar que a
  janela só contém flows do destino do alvo, em ordem, sem cruzar arquivo; a mesma fonte
  serve para o teste de MR‑302 e para a cadeia completa com embargo.

## R-09 — Orçamento e execução

- **Fato**: seis runs de L = 256 levaram ~2 h em T4 (003). Com a janela por entidade o
  gather de 256 linhas dispersas do memmap custa mais que a fatia contígua; em disco local
  do runtime (`/content/scratch`) o custo esperado é de I/O de página, não de rede.
- **Decision**: 18 runs finais (três experimentos × dois modelos × três seeds) em ~3
  sessões; ordem: `cicids-embargo-L1` (mais barato, controle), `cicids-global-embargo-L256`,
  `cicids-entity-L256`; a preparação de 60 s só se sobrar sessão. O smoke local sobre a
  fonte construída mede o throughput do loader por entidade antes do Colab; se o gather
  dominar, a mitigação prevista é carregar `context/features.npy` em RAM no runtime
  (780 MB cabem na T4 Colab) sem mudar a ciência.
- **Padrão do embargo**: `[T,T,T,T,T,gap,V,gap,Te,gap]` com 300 s: proporção nominal
  50/10/10 e 30% descartado. O `gap` final é obrigatório porque `split.py` aplica o padrão
  ciclicamente dentro de cada arquivo (`pattern[segment % len(pattern)]`): sem ele, o
  segmento de Test seria seguido imediatamente por Train do ciclo seguinte, violando
  MR‑303. Registrado como custo declarado do embargo; a 003 (71/14/14) é referência
  histórica, não comparável em tamanho de partição.
- **Embargo isola alvos, não contexto**: com `history = file`, a janela de um alvo de
  Validation/Test contém flows de Train do mesmo host e vice‑versa. Sem leitura de rótulo,
  mas GRU_glob256 − GRU1 sob embargo ainda reflete em parte sobreposição de contexto entre
  partições; o relatório reporta a fração de contexto por partição de origem e a análise
  discute (spec, US‑021).
- **Sobreposição 003 → 004**: os mesmos dias são redistribuídos em ciclos de 10 segmentos;
  a fração de alvos de Test da 004 que eram Train/Validation/Test na 003 é calculada cega a
  rótulos a partir dos dois `split-index.sqlite` e declarada (spec, Hypothesis handling).

## R-10 — Famílias com estrutura esperada e controles

- **Fato**: o registro atual mapeia slowloris, slowhttptest, hulk e goldeneye para a mesma
  família `dos`; FR‑310 pede separar as variantes lentas dos controles.
- **Decision**: `FAMILY_CODES` ganha `dos_slow` (slowloris, slowhttptest) e `dos_fast`
  (hulk, goldeneye) **acrescentados ao fim** da lista; `dos` continua registrado para ler
  preparações antigas (`families.json` persiste o registro por preparação). Novo registro
  `FAMILY_GROUPS`: `sequential_structure_expected = {brute_force, bot, dos_slow, portscan}`,
  `controls_no_structure_expected = {ddos, dos_fast, web_attack}`, `other = {heartbleed,
  infiltration, attack}`. A avaliação adiciona `recall_by_family_group` e `compare` agrega
  por grupo.
- **Alternatives considered**: separar no relatório por rótulo original (rejeitado: o
  rótulo original não é persistido por flow, só o código de família).
