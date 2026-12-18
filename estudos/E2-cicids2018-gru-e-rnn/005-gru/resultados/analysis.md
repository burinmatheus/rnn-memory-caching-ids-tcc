# Análise — feature 005 (pré-registrada)

**Feature**: [specs/005-cicids2018-admission-grid](../../specs/005-cicids2018-admission-grid/spec.md)
· **ADRs**: [ADR-010](../../docs/adr/010-colab-from-vscode-extension.md),
[ADR-011](../../docs/adr/011-csecicids2018-improved-admission.md) · **Pré-registrado em**: 2026-09-19
(antes de qualquer treino final; nenhum byte do CSE-CIC-IDS2018 corrigido foi baixado nesta data).

Esta é a **estrutura pré-registrada** exigida pela spec (US-030, SC-405) antes de qualquer
número de Test: a ordem das seções, o que cada uma reporta e a fonte de dados declarada de
cada uma são fixadas aqui; o conteúdo é preenchido em T462, após a grade final (Phase 9),
nunca antes. Nenhum resultado desta feature entra no artigo antes da revisão constitucional
(gate 5) mencionada em §10.

**Preenchida em 2026‑10‑01 (T462)**, depois da grade final, a partir só de registros
versionados: `results/cicids2018-*/comparison.json` e os snapshots que ele referencia,
`construction-comparison.json`, `early-detection.json`, os `reports/sequence-report-test.json`,
os `sequence-{train,validation}.json` e `evaluations/*/metrics.json` de cada run, o registro
de identidade portátil e `source-inventory.json`.

**Experimentos finais** (Colab L4, `uv sync --locked`, determinismo estrito no treino, mesmo
`code_hash 7111dd35…` nos 18 runs, commit `0afc345`): `cicids2018-embargo-L1`,
`cicids2018-global-embargo-L256` e `cicids2018-entity-L256`, cada um com GRU e GRU+MC × seeds
42/43/44 (emenda de 2026‑09‑29), `freeze`, avaliação de Test, `compare`; `compare-constructions`
e `early-detection`. Preparação única `cicids2018-improved-blocked-embargo-v1`
(`preparation_hash 71c99adf…`, identidade portátil `9385b74d…`). Nenhum run foi retomado. As
aberturas do Test fora do previsto (a dupla avaliação do global e os registros de detecção
precoce refeitos) estão em §8, limitação 10.

## 0-bis. Custo da preparação completa (T452, medido em 2026-09-22)

**Fonte de dados**: `prepare-budget.json` do runtime Colab, `configs/development/cicids2018-one-day-audit.json`.

- `prepare` de um dia (`csv/Friday-02-03-2018.csv`, 6 311 371 flows, 3,7 GB): **4242 s**
  (70,7 min) na CPU do runtime L4.
- Extrapolação para os dez dias (36,0 GB): **≈ 11,8 h** — acima do limiar de 4 h que a
  spec (R-07) pedia para revisar antes da seção 6.
- **Primeira tentativa (2026‑09‑22)**: a execução foi interrompida às ~12 h sem concluir.
  O `prepare` **não é resumível**, então nada foi aproveitado.
- **Por que custava isso**: um `prepare` fazia sete varreduras completas de cada CSV (quatro
  no `audit` — `inspect_csv`, rótulos, `duplicate_flow_rows`, varredura temporal — e três na
  preparação — metadados/ranks, arrays de train/validation, context store). Medição por
  componente (500k linhas de um CSV real): tokenizar com `csv.reader` e checar a largura
  custa 2,3 s; **materializar as 91 colunas de strings no DataFrame custa mais 9,2 s**. O
  gargalo era a construção do frame, não a leitura.
- **Otimização (2026‑09‑23), antes de qualquer preparação final existir** — é o único momento
  em que ela é admissível, pois nenhuma identidade de preparação da 005 havia sido gravada:
  (a) **projeção de colunas** no `iter_csv`/`inspect_csv` (`columns=`), de modo que as
  passadas que leem uma ou duas colunas não materializem as 91 (medido: 1,613 s → 0,015 s
  por 100k linhas); (b) **fusão das três primeiras passadas do `audit`** numa só, via um
  `observer` no `inspect_csv` (medir linhas, validar rótulos/`Attempted` e contar pares
  duplicados passam a compartilhar uma leitura). Resultado: **7 → 5 passadas**, três delas
  estreitas; estimativa ≈ 2,6× (≈ 4,5 h para os dez dias), a confirmar na execução.
- **O parser C do pandas foi avaliado e recusado** (seria ≈ 2,3× na construção do frame):
  ele preenche linhas curtas com string vazia, indistinguível de um campo vazio, o que
  eliminaria a detecção de CSV truncado — exatamente a falha que a checagem de largura
  existe para pegar. Uma coluna‑sentinela foi testada e não resolve. Nenhuma validação foi
  relaxada: largura, linhas em branco e encoding continuam verificados sobre a linha crua.
- **Prova de que a identidade não mudou**: `test_2017_blocked_embargo_preparation_matches_the_pre_feature_005_golden`
  (golden de `partition_hashes`, `counts`, `embargo`, split portátil, `preprocessing_hash`,
  `feature_names_hash` e hashes do context store, congelado **antes** da feature 005)
  continua passando, com a suíte completa (613 unitários, 155/156 de integração — a falha
  restante é a pré‑existente do `MachineLearningCSV`, anterior a estas mudanças).

## 0-ter. Retomada por fase da preparação (2026‑09‑25)

**Fonte de dados**: `src/ids_experiment/data/preparation.py`, teste
`test_2018_prepare_restarts_by_phase_and_never_trusts_a_truncated_artifact`.

- **Problema observado**: três tentativas da preparação completa foram perdidas — duas por
  disco cheio (2026‑09‑22 e 2026‑09‑23) e uma por desconexão do runtime (2026‑09‑24, durante
  a seção 6). Nada da preparação chega ao Drive antes do tar final, então cada queda custava
  todas as horas já gastas.
- **Mecanismo**: cada fase concluída (`split`, `collect_arrays`, `preprocessor`, `features`,
  `context`) grava em `.phase-state.json`, dentro da saída, o **sha256 de cada arquivo que
  produziu**. Ao reencontrar uma saída parcial, `prepare` a adota **apenas** se o arquivo de
  estado existir e estiver ligado aos mesmos insumos (`inventory_hash`, `evidence_hash`,
  configuração), e então re‑verifica os hashes fase a fase: só pula o que ainda confere. Um
  arquivo truncado pela queda falha o hash e sua fase é refeita. Um diretório sem arquivo de
  estado continua sendo recusado com `FileExistsError`, como antes.
- **Identidade preservada**: `.phase-state.json` é apagado antes do cálculo de `artifacts`,
  de modo que `preparation_hash` é o mesmo valor que uma execução em sessão única
  produziria. Os buffers `float64` intermediários passam a viver em `.raw/` (antes um
  `TemporaryDirectory`) para sobreviver a uma queda, e são removidos assim que as features
  existem — o pico de disco não muda.
- **Provas**: o teste interrompe a preparação após o `split` e após `collect_arrays`, trunca
  um artefato de uma fase concluída e verifica que a preparação retomada tem **`artifacts`
  idênticos** aos de uma execução única; que uma saída parcial de outros insumos é recusada;
  e que o golden 2017 pré‑feature‑005 continua passando.

## 0-quater. Preparação paralela e SQLite em carga em massa (2026‑09‑28)

**Fonte de dados**: `src/ids_experiment/data/bulk.py`, `tests/unit/test_parallel_preparation.py`,
`test_2018_prepare_is_the_same_bytes_for_any_worker_count_and_sqlite_cache`.

- **Problema observado**: a preparação completa passou de 9 h sem terminar, com CPU e RAM
  do runtime quase ociosas. Havia duas causas. (a) As quatro passadas pelos CSVs
  (metadados do split, `collect_arrays`, metadados de novo e features do context store)
  usavam um único núcleo. (b) Todo índice SQLite chaveado por `flow_id` (SHA‑256, logo
  aleatório) era construído com 63 M inserções aleatórias, cache padrão de 2 MB e rollback
  journal. Isso é espera de disco, e o custo cresce mais que linearmente: por isso a
  extrapolação linear de um dia (2806 s × 10 ≈ 7,8 h) subestimou os dez dias. Somavam‑se
  ~10 leituras seriais de 36 GB só para hashing (`discover_csvs` a cada entrada na fonte) e
  nenhuma saída de progresso antes do fim.
- **Mudanças** (nenhuma altera um byte da preparação):
  1. uma passada por arquivo de origem em processos (`spawn`, um por arquivo, limitado por
     núcleos e por metade da RAM; `prepare --workers N`), com os resultados consumidos na
     ordem do inventário. Cada flow é gravado na sua posição admitida, então os arquivos
     escrevem linhas disjuntas dos mesmos memmaps;
  2. o índice temporário `raw` cria suas restrições de unicidade **depois** da carga (uma
     ordenação em vez de inserções aleatórias). Nos SQLite persistidos, esquema, linhas,
     ordem e transação são os mesmos; só mudam PRAGMAs que não alteram o arquivo
     (`journal_mode=OFF`, `synchronous=OFF`, `cache_size` de até 8 GiB, `threads`);
  3. hashing em threads (`hash_files`) em `discover_csvs`, `artifacts` e
     `verify_prepared`;
  4. medianas do `fit` lidas por bloco de colunas (uma leitura sequencial por bloco em vez
     de uma leitura estrida do buffer inteiro por coluna);
  5. progresso ao vivo no stderr (uma linha por fase e por arquivo de cada passada),
     transmitido pelo notebook; o tar é hasheado no caminho para o Drive, não relido.
- **O worker count não entra na configuração**: ela faz parte de `inputs_key` e de
  `source-config.json`. Por isso, fases já concluídas por uma execução anterior continuam
  adotáveis pela retomada (§0‑ter).
- **Provas de identidade**: (i) `prepare` com 1 worker e um cache SQLite de 16 KiB (força
  spill no meio da transação) contra 3 workers com o cache padrão produz `artifacts`
  idênticos, incluindo `split-index.sqlite` e `context/index.sqlite`; (ii) um banco com
  chaves aleatórias, índice único e `VACUUM` sai byte a byte igual com e sem os PRAGMAs,
  inclusive com cache de 10 páginas; (iii) numa fonte sintética de 272 495 flows em 2
  arquivos, os 26 artefatos gerados pelo código anterior (commit `c43760a`) e pelo novo
  (1 e 2 workers) são idênticos; (iv) os goldens `split_hash` (SQLite 3.45.3) e o golden
  2017 pré‑feature‑005 continuam passando.
- **Medições locais** (macOS, SSD, 8 GiB de RAM; indicativas, não substituem a medição no
  Colab):
  - índice `raw` com 1 M linhas: 11,7 s → 3,8 s; com 4 M: 140,2 s → 20,4 s. O antigo
    cresce 12× para 4× mais linhas;
  - banco no formato de `split-index.sqlite` com 4 M linhas: 207,2 s → 112,0 s, com bytes
    idênticos;
  - fonte sintética de 272 k flows: 68,1 s → 52,3 s (1 worker) → 44,8 s (2 workers). Com só
    dois arquivos e tudo cabendo em cache, o ganho aqui é o menor possível; os dez
    arquivos reais e os índices de 63 M flows são o caso em que as duas causas pesam.
- **Próxima medição**: a preparação completa no Colab, com o progresso ao vivo; os tempos
  por fase serão registrados aqui. A medição de um dia (seção 5) usa um único arquivo, logo
  um único processo: ela capta os ganhos de SQLite e de hashing, mas não o paralelismo
  entre os dez arquivos, e multiplicá‑la por dez superestima a preparação completa.

## 0. Decisão de `train_stride` (T455, preenchida em 2026-09-29)

**Fonte de dados**: `results/notebook-runtime/colab-cicids2018/train-stride-budget.json`,
gravado pela célula de orçamento (seção 8 do notebook), medido **na L4**. Ela roda um smoke
por construção e modelo: cada smoke é o perfil final com uma seed, duas epochs de 200 batches
de treino e a Validation inteira. As taxas vêm do `history.jsonl` de cada smoke, e o custo
fixo por run é o tempo de parede menos as epochs.

Corrigido em 2026-09-29, antes de qualquer smoke válido. O `run.json` nunca teve segundos por
batch, e a célula anterior lia esses campos ausentes como zero e escolheria o stride 8 com
estimativa de 0 h. Além disso, o perfil do smoke selecionava um dia só, e a preparação é de
dez.

**Emenda de escopo (2026-09-29, spec §Clarifications, antes de qualquer treino final).** Os
primeiros smokes mostraram o treino dominado pela leitura das janelas, não pela GPU. Os
números abaixo são registros de desenvolvimento, não resultados:

| Medição (L4) | Valor |
| --- | --- |
| dados de um batch de treino embaralhado lido do mapa | 5 245 ms |
| o mesmo batch, com as linhas em RAM | 8,0 ms |
| passo de treino só na GPU (GRU / MC) | 13,5 / 15,7 ms |
| forward de um batch de 128 (GRU / MC) | 2,8 / 3,3 ms |
| carga das entradas por processo | 914 s |

Os smokes com o mapa extrapolavam 1 081–1 516 h. Foram adotadas otimizações que não mudam o
que o modelo vê: contexto em RAM ou GPU (R-09 da 004), batch montado de uma vez e reuso das
entradas dentro do processo. Também foi adotado, declarado, o batch de avaliação de 1 024.
Como o limite superior ainda passava de 24 h, o pesquisador reduziu o escopo para **3 seeds
(42–44) e `max_epochs` 20**.

Smokes por construção e modelo (L4, contexto colocado na GPU; batch de treino 128, de
Validation 1 024):

| Construção | modelo | ms/batch de treino | ms/batch de Validation | min/run fora das epochs |
| --- | --- | --- | --- | --- |
| cicids2018-embargo-L1 | gru | 9,4 | 2,0 | 11,2 |
| cicids2018-embargo-L1 | gru_mc | 20,2 | 2,6 | 9,9 |
| cicids2018-global-embargo-L256 | gru | 16,7 | 25,7 | 8,9 |
| cicids2018-global-embargo-L256 | gru_mc | 25,0 | 26,5 | 10,0 |
| cicids2018-entity-L256 | gru | 16,0 | 25,8 | 13,4 |
| cicids2018-entity-L256 | gru_mc | 25,0 | 26,6 | 15,8 |

- Extrapolação da grade emendada (3 seeds × 2 modelos × 3 experimentos × 20 epochs, mais o
  `evaluate` de cada experimento), limite superior: **74,5 h** (stride 8), **46,1 h**
  (stride 16) e **31,9 h** (stride 32). O stride 32 se divide em 14,2 h de treino, 10,8 h de
  Validation, 4,7 h de custo fixo por run e 2,2 h de `evaluate`.
- Nenhum stride coube em 24 h. Emenda de orçamento (pesquisador, 2026-09-29, spec
  §Clarifications): o teto passa a **32 h de L4**, com esperado de ~24 h pela parada
  antecipada típica da 004.
- Observação de custo, sem efeito científico: nas construções L256, a Validation em batches
  de 1 024 custou ~3,2 ms por 128 janelas, o mesmo que batches de 128. Com as linhas do
  contexto ocupando ~19 GiB da L4, o PyTorch registrou falhas de alocação de ~2,2 GB
  (`CUDACachingAllocator ... OOM`) e seguiu por um caminho mais lento. Os runs terminaram
  normalmente.
- `train_stride` escolhido: **32**, o menor de {8, 16, 32} dentro do teto emendado de 32 h
  (nenhum cabia nas 24 h pré-registradas).
- Valor gravado nos três perfis finais (`configs/final/cicids2018-*.json`, campo
  `sequence.train_stride`, removendo `_train_stride_decision`) e no bundle regenerado antes
  da grade.

## 1. Partições, embargo e cobertura (cego a rótulos de Test até `evaluate`)

**Fonte de dados**: `split.json` e o registro de identidade portátil
(`results/validation/cicids2018-improved-blocked-embargo-reconstruction.json`,
`coverage_by_construction`), ambos sem estatística de rótulo de Test. As linhas marcadas
**(após `evaluate`)** vêm de `comparison.json#per_run.coverage` e dos `sequence-report-test.json`,
lidos depois da avaliação autorizada.

- Padrão do split `[train ×5, gap, validation, gap, test, gap]` (`blocked_temporal_segments_v1`),
  `segment_seconds` = 300, `rank_unit_seconds` = 1e‑6 (ranks em microssegundos UTC). Segmentos:
  731 de Train, 142 de Validation, 138 de Test e 421 de `gap`.
- Flows por partição (SC‑402): Train 32 282 760 (51,1 %), Validation 6 337 994 (10,0 %), Test
  6 137 890 (9,7 %); **18 433 892 flows descartados** nos segmentos `gap` (29,2 % dos
  63 192 536). Ataques: Train 1 980 372 (6,1 %), Validation 368 252 (5,8 %) e, **(após
  `evaluate`)**, Test 212 768 (3,5 %).
- Alvos elegíveis por construção, em Train / Validation / Test: L = 1, todos os flows; global,
  todos exceto 2 550 de Train sem 255 flows anteriores no arquivo (32 280 210 / 6 337 994 /
  6 137 890); **por destino**, 29 061 376 / 5 797 539 / 5 667 634 (90,0 % / 91,5 % / 92,3 %).
  Janelas de Train por epoch, com `train_stride` 32: L1 1 008 842, global 1 008 762 e destino
  914 065.
- Cobertura por destino em Train/Validation (gate SC‑403): **falhou para `infiltration`**;
  resultado e decisão em §1.1 (T454, 2026‑09‑29, antes de qualquer treino). `bot`: 84 707 alvos
  de Train e 8 182 de Validation, todos elegíveis.
- **(após `evaluate`)** Alvos de Test descartados pela construção por destino: 469 914 benignos
  e 342 de ataque (`bot` 168 de 14 681, `portscan` 104 de 4 820, `ddos` 28 de 143 976 e os 42
  de `infiltration`, todos). As demais famílias têm cobertura de 100 %. A construção por destino
  não avalia nenhum alvo de `infiltration`.
- Intervalo de disponibilidade coberto por janela, p50 / p95: **por destino**, 34,8 / 4 678 s
  no Test, 12,7 / 4 669 s no Train e 16,5 / 4 563 s na Validation; **global**, 1,27 / 2,31 s no
  Test, 1,26 / 2,34 s no Train e 1,26 / 2,36 s na Validation; L = 1, 0 s. Com os ranks em
  microssegundos, nenhuma janela de Test fica dentro de um único grupo de simultaneidade. A janela por
  destino cobre de fato contexto de longo alcance (até ~78 min no p95); a global de 256 flows
  cobre ~2 s.

### 1.1 Gate SC-403 e revisão do desenho (T454, 2026-09-29, antes de qualquer treino)

**Fonte de dados**: `coverage_by_construction` e `composition_train_validation_only` do
registro de identidade (commit `b50fe09`), só Train e Validation.

| Família | flows em Validation | alvos de Validation por destino (L = 256) | descartados por histórico incompleto | flows em Train | alvos de Train por destino |
| --- | --- | --- | --- | --- | --- |
| bot | 8 182 | 8 182 | 0 | 84 707 | 84 707 |
| infiltration | 35 | 0 | 35 | 145 | 0 |

- **Resultado**: `bot` passa (8 182 ≥ 1 000). `infiltration` falha: nenhum dos seus 35
  flows de Validation tem 255 flows anteriores do mesmo host de destino no mesmo dia, e o
  mesmo vale para os 145 de Train. A construção por destino nunca treina nem valida com um
  alvo de `infiltration`.
- **Por que nenhuma revisão de chave alcança o limiar**: a chave só decide quais alvos são
  elegíveis, não quais flows estão em Validation. Qualquer chave, inclusive `source_host`
  (a revisão sugerida pela spec), fica com no máximo 35 alvos de `infiltration` em
  Validation. Passar de 1 000 exigiria mudar o split, mas o padrão de blocos e o embargo são
  o protocolo replicado da 004. Redesenhá-los depois de ver a cobertura por família em
  Train/Validation ajustaria o split aos rótulos, e ainda exigiria outra preparação
  completa.
- **Decisão (pesquisador, 2026-09-29)**: SC-403 passa a valer só para `bot`.
  `infiltration` mantém o mesmo código de família e continua no alvo binário e no grupo
  `sequential_structure_expected`; label map e preparação ficam inalterados, sem nova
  preparação. O recall por família de `infiltration` (§4) e sua detecção precoce (§6) são
  reportados só com o suporte e marcados como não interpretáveis. Nenhuma conclusão sobre
  `infiltration` entra em §10, e a limitação 8 (§8) registra isso. O gate do notebook passa
  a checar só `bot` e imprime a cobertura de `infiltration`.
- **Declaração de exposição (constituição I)**: ao investigar a falha do gate, o agente de
  código contou, com um `grep` sobre os dez CSVs locais, as linhas de cada rótulo da
  família `infiltration` e de `Infiltration - NMAP Portscan`. Essas linhas incluem os flows
  que o split põe em Test e em `gap`. Somadas às contagens de Train/Validation do registro,
  essas contagens limitam quantos desses flows estão em Test ∪ `gap`. Nenhuma outra
  estatística foi derivada, e nenhum alvo, predição ou métrica de Test foi lido. A decisão
  acima se apoia só na cobertura de Train/Validation do registro e remove uma afirmação em
  vez de escolher uma configuração. As contagens não foram versionadas e não aparecem em
  nenhuma seção desta análise. A revisão constitucional (gate 5, §10) avalia esta
  exposição.

## 2. Métricas de Test por experimento (agregados de três seeds, emenda de 2026-09-29; limiar de Validation congelado por run)

**Fonte de dados**: `comparison.json` de cada experimento (`cicids2018-embargo-L1`,
`cicids2018-global-embargo-L256`, `cicids2018-entity-L256`). Média ± desvio amostral
(ddof = 1, n = 3); a FPR leva mais casas porque fica na ordem de 1e‑5 a 1e‑4.

| Experimento | modelo | PR-AUC | ROC-AUC | Recall@lim.Val | FPR@lim.Val | Precision@lim.Val | alvos de Test |
| --- | --- | --- | --- | --- | --- | --- | --- |
| cicids2018-embargo-L1 | gru | 0,99966 ± 0,00004 | 0,99996 ± 0,00000 | 0,99731 ± 0,00005 | 0,0001124 ± 0,0000122 | 0,99687 ± 0,00034 | 6 137 890 (212 768 ataques) |
| cicids2018-embargo-L1 | gru_mc | 0,99968 ± 0,00001 | 0,99995 ± 0,00000 | 0,99737 ± 0,00029 | 0,0000893 ± 0,0000242 | 0,99751 ± 0,00067 | 6 137 890 (212 768 ataques) |
| cicids2018-global-embargo-L256 | gru | 0,99956 ± 0,00002 | 0,99992 ± 0,00001 | 0,99603 ± 0,00035 | 0,0000930 ± 0,0000138 | 0,99741 ± 0,00038 | 6 137 890 (212 768 ataques) |
| cicids2018-global-embargo-L256 | gru_mc | 0,99857 ± 0,00017 | 0,99980 ± 0,00007 | 0,99440 ± 0,00177 | 0,0002194 ± 0,0000219 | 0,99389 ± 0,00060 | 6 137 890 (212 768 ataques) |
| cicids2018-entity-L256 | gru | 0,99997 ± 0,00002 | 1,00000 ± 0,00000 | 0,99978 ± 0,00010 | 0,0000137 ± 0,0000011 | 0,99965 ± 0,00003 | 5 667 634 (212 426 ataques) |
| cicids2018-entity-L256 | gru_mc | 0,99979 ± 0,00013 | 0,99999 ± 0,00000 | 0,99882 ± 0,00055 | 0,0000549 ± 0,0000119 | 0,99859 ± 0,00031 | 5 667 634 (212 426 ataques) |

`scientifically_valid = true` nas 18 avaliações (eram 30 antes da emenda de escopo);
`cost.comparable = true` nos três experimentos.

Erros no limiar de Validation (FP + FN, média das três seeds, de `metrics_at_validation_threshold`
de cada avaliação): L1 1 239 (GRU) e 1 089 (MC); global 1 395 e 2 491; destino 121 e 550.

**Leitura**: as seis configurações ficam **no teto**. Sem contexto nenhum (L = 1), o PR‑AUC já
é 0,99966, e os erros que sobram são da ordem de mil flows num Test de 6,1 M. Toda diferença
abaixo está na quarta ou quinta casa decimal: ela pode ser consistente entre seeds, mas a
margem que o dataset deixa para contexto ou memória é mínima (limitação 11). Em erros
absolutos, as diferenças relativas são maiores do que o PR‑AUC sugere: o MC por destino erra
~4,5 vezes mais que a GRU por destino.

## 3. As quatro diferenças pré-registradas (idênticas às da 004; FR-hypothesis handling)

**Fonte de dados**: `comparison.json#paired_differences_mc_minus_gru` e
`construction-comparison.json` (via `compare-constructions`), por seed (média ± desvio
amostral, ddof = 1, n = 3; eram n = 5 antes da emenda de escopo de 2026-09-29, que também
tirou das tabelas abaixo as colunas das seeds 45 e 46). Diferenças B − A pareadas por seed;
as do `comparison.json` foram conferidas contra os `per_run` (diferença < 1e‑12).

### 3.1 MC_ent − GRU_ent (mecanismo sob estrutura por entidade)

Mesmos alvos, mesma preparação, índice, seeds, loss, seleção e avaliação.

| Métrica | seed 42 | seed 43 | seed 44 | média ± desvio (n=3) |
| --- | --- | --- | --- | --- |
| PR-AUC | −0,00030 | −0,00012 | −0,00012 | −0,00018 ± 0,00010 |
| Recall@lim.Val | −0,00165 | −0,00083 | −0,00040 | −0,00096 ± 0,00063 |
| FPR@lim.Val | +0,0000352 | +0,0000323 | +0,0000561 | +0,0000412 ± 0,0000130 |

### 3.2 GRU_ent − GRU_glob no conjunto comum de alvos (construção)

Conjunto comum: os 5 667 634 alvos de Test da construção por destino (212 426 ataques), todos
também alvos da global. Interseção por `flow_id`; métricas recalculadas de `predictions.npy`
pelo `compare-constructions`. Fator confundido declarado (MR‑306): o Train difere. A global
tem 1 008 762 janelas por epoch (61 625 positivas, class weight 15,37), e a por destino 914 065
(61 836 positivas, class weight 13,78), ambas com `train_stride` 32 sobre os elegíveis.

| Métrica | seed 42 | seed 43 | seed 44 | média ± desvio (n=3) |
| --- | --- | --- | --- | --- |
| PR-AUC | +0,00023 | +0,00024 | +0,00020 | +0,00022 ± 0,00002 |
| Recall@lim.Val | +0,00355 | +0,00276 | +0,00319 | +0,00317 ± 0,00040 |
| FPR@lim.Val | −0,0000634 | −0,0000829 | −0,0000814 | −0,0000759 ± 0,0000108 |

### 3.2b MC_ent − MC_glob no conjunto comum (mesma comparação para o MC)

Reportada ao lado da 3.2, como na 004; não é uma das quatro diferenças pré‑registradas.

| Métrica | seed 42 | seed 43 | seed 44 | média ± desvio (n=3) |
| --- | --- | --- | --- | --- |
| PR-AUC | +0,00048 | +0,00092 | +0,00090 | +0,00077 ± 0,00025 |
| Recall@lim.Val | +0,00163 | +0,00365 | +0,00608 | +0,00379 ± 0,00223 |
| FPR@lim.Val | −0,0001391 | −0,0001833 | −0,0001050 | −0,0001425 ± 0,0000392 |

### 3.3 MC_glob − GRU_glob (controle: mecanismo sem estrutura por entidade)

| Métrica | seed 42 | seed 43 | seed 44 | média ± desvio (n=3) |
| --- | --- | --- | --- | --- |
| PR-AUC | −0,00076 | −0,00108 | −0,00113 | −0,00099 ± 0,00020 |
| Recall@lim.Val | +0,00031 | −0,00174 | −0,00345 | −0,00163 ± 0,00188 |
| FPR@lim.Val | +0,0001306 | +0,0001497 | +0,0000989 | +0,0001264 ± 0,0000257 |

### 3.4 GRU_glob256 − GRU1 (efeito do contexto global longo, sem MC)

Mesmos 6 137 890 alvos (L = 1 e global/256 elegem todos os flows de Test); pareado por seed,
calculado dos `per_run` dos dois `comparison.json`.

| Métrica | seed 42 | seed 43 | seed 44 | média ± desvio (n=3) |
| --- | --- | --- | --- | --- |
| PR-AUC | −0,00017 | −0,00010 | −0,00005 | −0,00011 ± 0,00006 |
| Recall@lim.Val | −0,00154 | −0,00090 | −0,00138 | −0,00127 ± 0,00033 |
| FPR@lim.Val | −0,0000314 | −0,0000309 | +0,0000041 | −0,0000194 ± 0,0000203 |

### 3.5 Referência descritiva: MC_L1 − GRU_L1 (não pré‑registrada)

Com L = 1 há um único segmento, o peso do cache é 1 e o GRU+MC calcula a mesma função que a
GRU: o mesmo classificador (LayerNorm, dropout, linear) sobre o último estado. As projeções do
gate não afetam a saída e não recebem gradiente. Os dois partem do mesmo backbone, porque a
factory copia GRU e classificador (o `common_backbone_hash` é igual em cada par de seed), e
veem os mesmos batches (mesmo `sampler_seed`). Mesmo assim, as trajetórias de treino divergem
(melhores epochs 11/13/10 contra 11/15/19). A causa não foi isolada; o compatível é que sejam
diferenças de ponto flutuante entre os dois caminhos de cálculo, amplificadas em 20 epochs.
Por isso esta diferença descreve quanto dois modelos equivalentes divergem no treino, sem
inferência:

| Métrica | seed 42 | seed 43 | seed 44 | média ± desvio (n=3) |
| --- | --- | --- | --- | --- |
| PR-AUC | −0,00002 | +0,00002 | +0,00003 | +0,00001 ± 0,00003 |
| Recall@lim.Val | −0,00022 | +0,00020 | +0,00021 | +0,00006 ± 0,00025 |
| FPR@lim.Val | −0,0000079 | −0,0000643 | +0,0000029 | −0,0000231 ± 0,0000361 |

**Leitura das quatro diferenças.**

- **3.1 e 3.3 (mecanismo).** MC − GRU é negativo em PR‑AUC nas três seeds e nas duas
  construções L256, e a FPR no limiar de Validation sobe nas três seeds. Em PR‑AUC, o efeito é
  de −0,00018 por entidade e de −0,00099 na global. A diferença entre dois modelos equivalentes
  (3.5) tem média +0,00001, com sinal misto. O MC não ajuda em nenhuma construção. Ele piora
  pouco, de forma consistente, e o efeito é maior justamente onde a sequência não tem estrutura
  por entidade.
- **3.2 (construção).** A construção por destino é melhor nas três seeds, para a GRU (+0,00022)
  e para o MC (+0,00077), com o mesmo sinal da 004. O tamanho do efeito é limitado pelo teto.
- **3.4 (contexto global).** Os 256 flows globais (~2 s, §1) não ajudam: a diferença é
  −0,00011, negativa nas três seeds. Na 2018 corrigida, o flow isolado já basta para quase
  tudo.

## 4. Recall por família (com e sem `Attempted`) e por grupo (com `infiltration`)

**Fonte de dados**: `comparison.json#aggregates.recall_by_family`,
`#recall_by_family_excluding_attempted`, `#attempted_fraction_by_family`,
`#recall_by_family_group` (grupo `sequential_structure_expected` inclui `infiltration` no
schema `cicids2018_improved_v1`, FR-404).

**Revisão SC-403 (§1.1, 2026-09-29)**: a linha `infiltration` é reportada com o seu suporte
de Test e marcada como não interpretável, sem afirmação de recall por família. O recall do
grupo `sequential_structure_expected` continua incluindo os flows dela, como
pré-registrado, com o suporte de cada família ao lado.

Recall no limiar de Validation, média de três seeds; entre parênteses, o desvio quando
≥ 0,01. A fração `Attempted` é dos alvos de Test e é a mesma nas duas construções, exceto em
`infiltration`.

| Família | Grupo | alvos de Test (global / destino) | Fração `Attempted` | GRU_glob | MC_glob | GRU_ent | MC_ent | GRU_L1 | MC_L1 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| brute_force | sequential_structure_expected | 40 285 / 40 285 | 0,742 | 1,000 | 1,000 | 1,000 | 1,000 | 1,000 | 1,000 |
| bot | sequential_structure_expected | 14 681 / 14 513 | 0,000 | 0,995 | 0,990 | 1,000 | 1,000 | 1,000 | 0,999 |
| dos_slow | sequential_structure_expected | 1 307 / 1 307 | 0,175 | 0,950 (0,03) | 0,887 (0,09) | 0,998 | 0,996 | 0,825 | 0,823 |
| portscan | sequential_structure_expected | 4 820 / 4 716 | 0,000 | 0,912 (0,02) | 0,878 (0,03) | 0,994 | 0,967 (0,02) | 0,953 | 0,952 |
| infiltration | sequential_structure_expected | 42 / 0 | 0,071 / — | *não interpretável* | | — | — | *não interpretável* | |
| ddos | controls_no_structure_expected | 143 976 / 143 948 | 0,000 | 1,000 | 1,000 | 1,000 | 1,000 | 1,000 | 1,000 |
| dos_fast | controls_no_structure_expected | 7 620 / 7 620 | 0,222 | 0,979 | 0,978 (0,02) | 0,999 | 0,999 | 0,998 | 0,999 |
| web_attack | controls_no_structure_expected | 37 / 37 | 0,297 | 0,000 | 0,000 | 0,847 (0,22) | 0,712 (0,25) | 0,568 (0,23) | 0,703 |

Sem os alvos `Attempted` (mesma ordem de colunas; as famílias sem `Attempted` não mudam e
ficam de fora):

| Família | GRU_glob | MC_glob | GRU_ent | MC_ent | GRU_L1 | MC_L1 |
| --- | --- | --- | --- | --- | --- | --- |
| brute_force | 1,000 | 0,999 | 1,000 | 1,000 | 1,000 | 1,000 |
| dos_slow | 0,982 (0,02) | 0,975 (0,03) | 0,998 | 0,995 | 1,000 | 0,998 |
| dos_fast | 0,974 (0,01) | 0,973 (0,02) | 0,999 | 1,000 | 0,998 | 0,999 |
| web_attack | 0,000 | 0,000 | 0,782 (0,31) | 0,641 (0,31) | 0,808 (0,33) | 1,000 |

| Grupo | GRU_glob | MC_glob | GRU_ent | MC_ent | GRU_L1 | MC_L1 |
| --- | --- | --- | --- | --- | --- | --- |
| sequential_structure_expected | 0,9901 | 0,9848 | 0,9995 | 0,9973 | 0,9918 | 0,9917 |
| controls_no_structure_expected | 0,9984 | 0,9983 | 0,9999 | 0,9994 | 0,9995 | 0,9997 |

`infiltration`: 42 alvos de Test na global e no L1, 3 deles `Attempted`; nenhum na construção
por destino. Os valores medidos (GRU_glob 0,008, MC_glob 0,000, GRU_L1 0,095, MC_L1 0,103)
estão no `comparison.json` e não são interpretados (§1.1, limitação 8).

**Leitura.**

- `bot`, a família que a 2018 trouxe com suporte (14 513 alvos de Test por destino), **satura**
  em todas as configurações (≥ 0,990). Não sobra margem para o MC mostrar ganho em `bot`.
- A construção por destino tem recall igual ou maior que a global em todas as famílias com
  suporte (os empates estão no teto), inclusive nos controles: da global para a por destino,
  `dos_fast` vai de 0,979 para 0,999 e `web_attack` de 0,000 para 0,847 (37 alvos, desvio
  0,22). O ganho é geral, não concentrado no grupo com estrutura esperada.
- Onde há variação, o MC perde mais do que ganha. Na global, `dos_slow` cai de 0,950 para
  0,887 e `portscan` de 0,912 para 0,878; por destino, `portscan` cai de 0,994 para 0,967 e
  `web_attack` de 0,847 para 0,712. O único ganho acima de 0,01 é o de `web_attack` no L1 (0,568 → 0,703),
  com 37 alvos, desvio de 0,23 e numa configuração em que os dois modelos são a mesma função
  (§3.5). É ruído.
- `Attempted`: no L1, `dos_slow` cai de 1,000 para 0,825 quando os alvos `Attempted` (17,5 %)
  entram: o flow isolado não reconhece as tentativas de Slowloris. Por destino elas são
  reconhecidas (0,998 com e sem `Attempted`); na global, só em parte (0,950 com, 0,982 sem).
  Isso descreve o efeito do contexto sobre a categoria `Attempted`, sem afirmação sobre o MC.

## 5. Composição do contexto e condição (d) da emenda 1.1.0

**Fonte de dados**: `sequence-report --split test` das duas construções (entidade e
global), `context/keys.json`, `prepared.json#context_store`.

| Família do alvo (Test) | janelas por destino | ataque no contexto, destino | ataque no contexto, global | origem do contexto por destino: Train / Validation / gap / Test |
| --- | --- | --- | --- | --- |
| benign | 5 455 208 | 0,000 | 0,019 | 0,150 / 0,081 / 0,189 / 0,580 |
| brute_force | 40 285 | 0,999 | 0,145 | 0,000 / 0,000 / 0,016 / 0,984 |
| bot | 14 513 | 1,000 | 0,065 | 0,000 / 0,000 / 0,054 / 0,946 |
| dos_slow | 1 307 | 0,986 | 0,068 | 0,000 / 0,000 / 0,097 / 0,903 |
| portscan | 4 716 | 0,884 | 0,775 | 0,076 / 0,027 / 0,048 / 0,849 |
| infiltration | 0 | — | 0,011 | — |
| ddos | 143 948 | 0,999 | 0,580 | 0,000 / 0,001 / 0,003 / 0,997 |
| dos_fast | 7 620 | 0,999 | 0,459 | 0,000 / 0,000 / 0,017 / 0,983 |
| web_attack | 37 | 0,201 | 0,005 | 0,426 / 0,129 / 0,326 / 0,119 |

- **Composição.** Por destino, o contexto de um alvo de ataque é quase todo ataque (`bot`
  1,000, `brute_force` 0,999, `ddos` 0,999, `dos_slow` 0,986), exceto em `web_attack` (0,201).
  Na global ele é diluído (`brute_force` 0,145, `bot` 0,065, `dos_slow` 0,068), exceto nos
  ataques volumétricos (`ddos` 0,580, `portscan` 0,775). Pela regra MR‑305 da 004 (spec 004),
  mantida pela 005 (Research contribution), o ganho da construção por destino aparece também nos controles (§4) e coincide
  com contexto homogêneo. Por isso ele é lido como **composição do contexto da vítima**, não
  como memória de longo alcance.
- **Origem do contexto.** Na construção global, 99,7 % do contexto das janelas de Test vem de
  segmentos de Test e 0,3 % de `gap`; a janela de ~2 s não sai do segmento. Por destino, 59,5 %
  vem de Test, 14,5 % de Train, 7,8 % de Validation e 18,2 % de `gap` (média ponderada pelas
  janelas), concentrados nas janelas benignas. Nenhum rótulo de contexto ficou sem leitura
  (`unlabeled_context_share` = 0); o relatório leu `context/labels.npy` e, autorizado depois do
  `evaluate`, `test/labels.npy`.
- **Condição (d) da emenda 1.1.0** (features de Test como contexto sem rótulo de alvos de
  Train/Validation). A condição está declarada na spec (MR‑402) e no plano (Temporal
  causality). O protocolo congelado registra a construção que a exige
  (`sequence.history = "file"`, o embargo e `preparation_hash`), mas não reproduz o texto da
  condição, como já acontecia na 004. `context/labels.npy` mantém −1 nas linhas de Test, e o
  teste automatizado `tests/integration/test_label_independence.py`, parametrizado também sobre a fixture
  CSE‑CIC‑IDS2018 (MR‑402), prova que rótulos de Test e de `gap` não mudam o índice de Train, o
  treino, o class weight nem a seleção
  (`test_gap_and_test_labels_do_not_change_train_index_training_class_weight_or_selection`).
  **A fração de contexto de Test dentro das janelas de Train e Validation não foi medida
  nesta grade**: T459 gerou só os relatórios de Test, e os `sequence-{train,validation}.json`
  dos runs registram cobertura e intervalo, mas não a composição. Medi‑la exige
  `sequence-report --split train` e `--split validation` sobre a preparação, que só existe no
  Colab; nenhum rótulo de Test é necessário para isso. Pendência registrada em §10.
- **Train comum vs. diferença entre as construções (MR‑306 da 004)**, de
  `construction-comparison.json#train_sets`: global 1 008 762 janelas por epoch (61 625
  positivas, 947 137 negativas, class weight 15,37); por destino 914 065 (61 836 positivas,
  852 229 negativas, class weight 13,78); `train_stride` 32 nas duas. A construção por destino
  descarta 3 221 384 alvos de Train sem histórico completo; a global, 2 550.

## 6. Detecção precoce por família (destino primário, origem secundário)

**Fonte de dados**: `early-detection.json` dos três experimentos
(`results/cicids2018-*/early-detection/<record_id>.json`).

Registros `early-detection-54cd9d7b…` (L1), `-3fb5ee05…` (global) e `-9af6ff4e…` (destino),
gerados em 2026‑10‑01 no commit `a23e5ed` (os de 2026‑09‑30 eram inválidos; limitação 10).
Episódios de Test, com corte em 300 s ou na troca de dia (derivados sobre todas as partições,
para que `truncated_before` enxergue as anteriores): 62 por destino e 125 por origem, os
mesmos nos três experimentos (eles não dependem do modelo). Nenhum episódio de Test
tem ataque da mesma família e chave nos 300 s anteriores em outra partição
(`truncated_before` = 0). "Detectados" é a fração de episódios × seeds com algum alarme no
limiar de Validation do run. A mediana e o p90 de alvos até o primeiro alarme são calculados só
sobre os detectados. `r@k` é a fração de alarmes entre os primeiros min(k, `size_indexed`) alvos
indexados. `significance: null` (`no_prior_statistical_protocol`).

**Como ler "detectados" entre construções.** Pela implementação de R‑09, um episódio sem nenhum
alvo indexável na construção avaliada (`size_indexed` = 0) conta como não detectado. Na global
e no L1 todo alvo de Test é indexável. Por destino não: dos 14 episódios de `ddos` por destino,
10 têm 2 ou 3 flows e somam exatamente os 28 alvos de `ddos` que a construção descarta (§1).
Isso é consistente com 10 episódios inteiramente não indexáveis e com os 4 indexáveis todos
detectados: 4/14 = 0,286, igual nas três seeds e nos dois modelos. `portscan` (0,769 = 10/13) é consistente com o mesmo efeito dos 104 alvos
descartados. O registro não persiste `size_indexed` por episódio. Por isso **a fração detectada
não é comparável entre construções**. Dentro de cada construção, GRU e MC têm o mesmo
denominador, e a diferença MC − GRU não é afetada (limitação 12).

### 6.1 Chave `destination_host` (primária)

| Família | episódios (por seed) | experimento | detectados GRU / MC | alvos até o 1º alarme, mediana (p90), GRU / MC | r@1 GRU / MC | r@10 GRU / MC | r@100 GRU / MC |
| --- | --- | --- | --- | --- | --- | --- | --- |
| brute_force | 5 | L1 | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 1,000 / 1,000 |
|  |  | global | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 1,000 / 1,000 |
|  |  | destino | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 1,000 / 1,000 |
| bot | 7 | L1 | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 1,000 / 0,999 |
|  |  | global | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 0,967 / 0,981 | 0,978 / 0,975 |
|  |  | destino | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 1,000 / 1,000 |
| dos_slow | 1 | L1 | 1,000 / 1,000 | 3 (3,0) / 3 (3,0) | 0,000 / 0,000 | 0,600 / 0,600 | 0,810 / 0,810 |
|  |  | global | 1,000 / 1,000 | 0 (0,0) / 0 (2,4) | 1,000 / 0,667 | 0,967 / 0,867 | 0,953 / 0,883 |
|  |  | destino | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 0,997 / 0,963 |
| portscan | 13 | L1 | 1,000 / 1,000 | 0 (1,2) / 0 (1,2) | 0,795 / 0,769 | 0,833 / 0,828 | 0,779 / 0,776 |
|  |  | global | 0,923 / 0,897 | 2 (21,5) / 5 (25,4) | 0,179 / 0,000 | 0,456 / 0,215 | 0,549 / 0,389 |
|  |  | destino | 0,769 / 0,769 | 1 (5,2) / 1 (3,0) | 0,333 / 0,333 | 0,773 / 0,807 | 0,970 / 0,920 |
| infiltration | 16 | L1 | — | — | — | — | — |
|  |  | global | — | — | — | — | — |
|  |  | destino | — | — | — | — | — |
| ddos | 14 | L1 | 0,929 / 0,929 | 0 (0,0) / 0 (0,0) | 0,929 / 0,929 | 0,929 / 0,929 | 0,921 / 0,924 |
|  |  | global | 0,524 / 0,619 | 0 (1,0) / 0 (1,0) | 0,429 / 0,381 | 0,440 / 0,487 | 0,444 / 0,491 |
|  |  | destino | 0,286 / 0,286 | 0 (2,8) / 0 (1,8) | 0,750 / 0,833 | 0,883 / 0,908 | 0,985 / 0,917 |
| dos_fast | 1 | L1 | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 1,000 / 1,000 |
|  |  | global | 1,000 / 1,000 | 1 (2,6) / 1 (1,0) | 0,000 / 0,333 | 0,833 / 0,933 | 0,983 / 0,993 |
|  |  | destino | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 1,000 / 1,000 |
| web_attack | 5 | L1 | 0,800 / 1,000 | 0,5 (1,0) / 0 (1,0) | 0,400 / 0,600 | 0,600 / 0,800 | 0,600 / 0,800 |
|  |  | global | 0,000 / 0,000 | — / — | 0,000 / 0,000 | 0,000 / 0,000 | 0,000 / 0,000 |
|  |  | destino | 0,800 / 0,867 | 0 (0,0) / 0 (2,8) | 0,800 / 0,667 | 0,773 / 0,667 | 0,773 / 0,662 |

MC − GRU por destino, pareado por episódio e seed (média ± desvio entre seeds, n = 3; `infiltration` omitida):
| Família | experimento | Δ detectados | Δ r@1 | Δ r@10 | Δ r@100 |
| --- | --- | --- | --- | --- | --- |
| brute_force | L1 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
|  | global | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
|  | destino | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
| bot | L1 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | −0,000 ± 0,001 |
|  | global | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,014 ± 0,014 | −0,003 ± 0,014 |
|  | destino | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
| dos_slow | L1 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
|  | global | +0,000 ± 0,000 | −0,333 ± 0,577 | −0,100 ± 0,265 | −0,070 ± 0,072 |
|  | destino | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | −0,033 ± 0,042 |
| portscan | L1 | +0,000 ± 0,000 | −0,026 ± 0,044 | −0,005 ± 0,009 | −0,003 ± 0,012 |
|  | global | −0,026 ± 0,044 | −0,179 ± 0,247 | −0,241 ± 0,239 | −0,160 ± 0,187 |
|  | destino | +0,000 ± 0,000 | +0,000 ± 0,100 | +0,033 ± 0,032 | −0,050 ± 0,045 |
| ddos | L1 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,002 ± 0,004 |
|  | global | +0,095 ± 0,165 | −0,048 ± 0,180 | +0,048 ± 0,082 | +0,047 ± 0,083 |
|  | destino | +0,000 ± 0,000 | +0,083 ± 0,144 | +0,025 ± 0,132 | −0,068 ± 0,063 |
| dos_fast | L1 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
|  | global | +0,000 ± 0,000 | +0,333 ± 0,577 | +0,100 ± 0,100 | +0,010 ± 0,010 |
|  | destino | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
| web_attack | L1 | +0,200 ± 0,346 | +0,200 ± 0,346 | +0,200 ± 0,346 | +0,200 ± 0,346 |
|  | global | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
|  | destino | +0,067 ± 0,503 | −0,133 ± 0,643 | −0,107 ± 0,601 | −0,111 ± 0,605 |

### 6.2 Chave `source_host` (secundária)

| Família | episódios (por seed) | experimento | detectados GRU / MC | alvos até o 1º alarme, mediana (p90), GRU / MC | r@1 GRU / MC | r@10 GRU / MC | r@100 GRU / MC |
| --- | --- | --- | --- | --- | --- | --- | --- |
| brute_force | 5 | L1 | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 1,000 / 1,000 |
|  |  | global | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 1,000 / 1,000 |
|  |  | destino | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 1,000 / 1,000 |
| bot | 58 | L1 | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 0,999 / 0,999 | 1,000 / 1,000 |
|  |  | global | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 0,986 / 0,979 | 0,994 / 0,988 |
|  |  | destino | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 1,000 / 1,000 |
| dos_slow | 1 | L1 | 1,000 / 1,000 | 3 (3,0) / 3 (3,0) | 0,000 / 0,000 | 0,600 / 0,600 | 0,810 / 0,810 |
|  |  | global | 1,000 / 1,000 | 0 (0,0) / 0 (2,4) | 1,000 / 0,667 | 0,967 / 0,867 | 0,953 / 0,883 |
|  |  | destino | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 0,997 / 0,963 |
| portscan | 4 | L1 | 1,000 / 1,000 | 0 (18,4) / 0,5 (22,0) | 0,583 / 0,500 | 0,617 / 0,583 | 0,737 / 0,724 |
|  |  | global | 1,000 / 1,000 | 6 (23,0) / 20,5 (47,3) | 0,083 / 0,000 | 0,275 / 0,100 | 0,419 / 0,255 |
|  |  | destino | 1,000 / 1,000 | 0 (1,9) / 0 (1,0) | 0,667 / 0,667 | 0,875 / 0,942 | 0,953 / 0,952 |
| infiltration | 10 | L1 | — | — | — | — | — |
|  |  | global | — | — | — | — | — |
|  |  | destino | — | — | — | — | — |
| ddos | 41 | L1 | 0,976 / 0,984 | 0 (0,0) / 0 (0,0) | 0,976 / 0,984 | 0,973 / 0,981 | 0,973 / 0,980 |
|  |  | global | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 0,967 / 0,967 | 0,980 / 0,976 | 0,981 / 0,980 |
|  |  | destino | 0,976 / 0,976 | 0 (0,0) / 0 (0,0) | 0,975 / 0,983 | 0,988 / 0,975 | 0,998 / 0,984 |
| dos_fast | 1 | L1 | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 1,000 / 1,000 |
|  |  | global | 1,000 / 1,000 | 1 (2,6) / 1 (1,0) | 0,000 / 0,333 | 0,833 / 0,933 | 0,983 / 0,993 |
|  |  | destino | 1,000 / 1,000 | 0 (0,0) / 0 (0,0) | 1,000 / 1,000 | 1,000 / 1,000 | 1,000 / 1,000 |
| web_attack | 5 | L1 | 0,800 / 1,000 | 0,5 (1,0) / 0 (1,0) | 0,400 / 0,600 | 0,600 / 0,800 | 0,600 / 0,800 |
|  |  | global | 0,000 / 0,000 | — / — | 0,000 / 0,000 | 0,000 / 0,000 | 0,000 / 0,000 |
|  |  | destino | 0,800 / 0,867 | 0 (0,0) / 0 (2,8) | 0,800 / 0,667 | 0,773 / 0,667 | 0,773 / 0,662 |

MC − GRU por origem, pareado por episódio e seed (média ± desvio entre seeds, n = 3; `infiltration` omitida):
| Família | experimento | Δ detectados | Δ r@1 | Δ r@10 | Δ r@100 |
| --- | --- | --- | --- | --- | --- |
| brute_force | L1 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
|  | global | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
|  | destino | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
| bot | L1 | +0,000 ± 0,000 | +0,000 ± 0,000 | −0,001 ± 0,001 | −0,000 ± 0,000 |
|  | global | +0,000 ± 0,000 | +0,000 ± 0,000 | −0,006 ± 0,007 | −0,006 ± 0,004 |
|  | destino | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
| dos_slow | L1 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
|  | global | +0,000 ± 0,000 | −0,333 ± 0,577 | −0,100 ± 0,265 | −0,070 ± 0,072 |
|  | destino | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | −0,033 ± 0,042 |
| portscan | L1 | +0,000 ± 0,000 | −0,083 ± 0,144 | −0,033 ± 0,029 | −0,013 ± 0,011 |
|  | global | +0,000 ± 0,000 | −0,083 ± 0,144 | −0,175 ± 0,218 | −0,164 ± 0,188 |
|  | destino | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,067 ± 0,063 | −0,002 ± 0,021 |
| ddos | L1 | +0,008 ± 0,014 | +0,008 ± 0,014 | +0,008 ± 0,014 | +0,007 ± 0,012 |
|  | global | +0,000 ± 0,000 | +0,000 ± 0,000 | −0,004 ± 0,008 | −0,001 ± 0,006 |
|  | destino | +0,000 ± 0,000 | +0,008 ± 0,014 | −0,013 ± 0,017 | −0,015 ± 0,014 |
| dos_fast | L1 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
|  | global | +0,000 ± 0,000 | +0,333 ± 0,577 | +0,100 ± 0,100 | +0,010 ± 0,010 |
|  | destino | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
| web_attack | L1 | +0,200 ± 0,346 | +0,200 ± 0,346 | +0,200 ± 0,346 | +0,200 ± 0,346 |
|  | global | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 | +0,000 ± 0,000 |
|  | destino | +0,067 ± 0,503 | −0,133 ± 0,643 | −0,107 ± 0,601 | −0,111 ± 0,605 |

`infiltration`: 16 episódios por destino e 10 por origem, sem interpretação (§1.1). Por
destino, nenhum dos seus alvos é indexável.

**Leitura.**

- **Não há detecção mais precoce pelo MC.** Em `brute_force` e `bot` (em todas as
  construções), em `dos_fast` (L1 e por destino) e em `ddos` por origem, o primeiro alvo de quase
  todo episódio já dispara o alarme (mediana 0, `r@1` ≈ 1) nos dois modelos. Ali não há como
  o MC detectar antes. Onde há margem, as diferenças MC −
  GRU têm desvio da ordem da média ou maior, e o sinal muda entre famílias e construções.
  Na global, o MC piora em `portscan` (Δ `r@10` −0,241 ± 0,239 por destino) e em `dos_slow`
  (Δ `r@1` −0,333 ± 0,577, um único episódio). Por destino, as diferenças em `portscan`, `ddos`
  e `web_attack` têm sinal misto entre as métricas e dispersão da ordem da média ou maior.
- A predição pré‑registrada que valeria como primeira evidência positiva, "detecção mais precoce
  com o mesmo PR‑AUC", **não se observa**: o PR‑AUC do MC é menor (§3) e a detecção não é mais
  precoce.
- Entre construções, só `r@k` e alvos até o alarme são legíveis (por causa do denominador). Por
  destino, `portscan` tem `r@100` 0,970, contra 0,549 na global. Na global, `web_attack` nunca é
  detectado, o que repete o recall 0,000 de §4.

## 7. Custo (L4; não comparável com a T4 da 004)

**Fonte de dados**: `comparison.json#per_run.throughput` e `#cost` de cada experimento;
`environment.json` de cada run. A latência e o pico de memória vêm de
`evaluations/*/metrics.json#benchmark` (escopo `forward_batch`, 3 passadas, batch de 1 024).

| Experimento | throughput GRU (seq/s, 3 seeds) | throughput MC | MC − GRU por seed | Δ relativo | latência p50 por batch, GRU / MC (ms) | pico de memória CUDA (GiB) |
| --- | --- | --- | --- | --- | --- | --- |
| cicids2018-embargo-L1 | 788 833, 785 408, 785 626 | 566 826, 564 669, 566 202 | −222 007, −220 739, −219 424 | −28,1 % | 0,85 / 1,35 | 19,1 |
| cicids2018-global-embargo-L256 | 65 834, 65 956, 66 144 | 65 533, 65 554, 65 581 | −300, −402, −562 | −0,6 % | 13,16 / 13,67 | 21,6 |
| cicids2018-entity-L256 | 66 633, 66 709, 66 667 | 64 878, 64 921, 64 975 | −1 755, −1 787, −1 692 | −2,6 % | 13,26 / 13,67 | 21,7 |

Latência por batch de 1 024 (ms, média das três seeds; princípio X da constituição):

| Experimento | GRU p50 / p95 / p99 | MC p50 / p95 / p99 |
| --- | --- | --- |
| cicids2018-embargo-L1 | 0,85 / 0,87 / 0,90 | 1,35 / 1,39 / 1,51 |
| cicids2018-global-embargo-L256 | 13,16 / 13,44 / 13,50 | 13,67 / 13,94 / 14,04 |
| cicids2018-entity-L256 | 13,26 / 13,47 / 13,53 | 13,67 / 13,92 / 14,03 |

- `cost.comparable = true` nos três experimentos: dentro de cada um, GRU e MC rodaram na mesma
  L4, com o mesmo protocolo de benchmark.
- O MC custa de 0,6 % a 2,6 % de throughput com L = 256. Com L = 1 custa 28 %, porque o forward
  é tão curto que as operações extras do cache (projeções, softmax sobre um segmento) pesam.
- Declaração explícita: o custo entre esta grade (L4) e a grade da 004 (T4) **não é
  comparável** (limitação 7); apenas o custo entre construções dentro desta mesma grade,
  na mesma GPU, é comparável.
- Pela emenda de 2026-09-29, o benchmark mede a latência por batch de 1 024
  (`evaluation.batch_size`), e as janelas já chegam montadas na GPU quando o contexto está
  colocado nela. O pico de memória da GPU inclui as linhas do contexto (~19 GiB), igual nos
  dois modelos: a diferença MC − GRU continua legível, mas o valor absoluto não é a memória
  do modelo.
- **Observado, contra o esperado acima**: os picos de GRU e MC ficaram iguais até 0,001 GiB
  em cada experimento (19,1 / 21,6 / 21,7 GiB), nas três seeds. O pico não depende do modelo e
  é dominado pelo contexto colocado na GPU. Por isso a diferença de memória MC − GRU **não**
  ficou legível nesta grade.

## 8. Limitações obrigatórias (spec, Hypothesis handling)

1. O embargo isola **alvos**, não contexto: uma janela de Validation/Test ainda pode conter
   flows de Train do mesmo host (e vice-versa). **Observado** (§5): nas janelas de Test por
   destino, 14,5 % do contexto vem de Train e 7,8 % de Validation (média ponderada pelas
   janelas), quase tudo em janelas benignas (15,0 % e 8,1 %); `portscan` tem 7,6 % e 2,7 %, e
   `web_attack` (37 alvos) 42,6 % e 12,9 %. Nas demais famílias de ataque o contexto de Train
   é ≈ 0. A janela global (~2 s) não sai do segmento de Test. A fração de Test dentro de janelas
   de Train/Validation não foi medida (§5).
2. O Train difere entre construções (cobertura, stride por chave, class weight, janelas por
   epoch); reportado lado a lado em `train_sets` de `construction-comparison.json`.
   **Observado** (§3.2, §5): global 1 008 762 janelas (class weight 15,37) contra 914 065 por
   destino (13,78), stride 32 nas duas; a construção por destino descarta 10,0 % dos alvos de
   Train. A diferença 3.2 inclui esse fator.
3. A política de `Attempted` (ataque da mesma família) e a fração desses flows por família
   (§4) são declaradas explicitamente, nunca escondidas atrás de um recall agregado só.
   **Observado** (§4): frações no Test de `brute_force` 0,742, `web_attack` 0,297, `dos_fast`
   0,222, `dos_slow` 0,175 e `infiltration` 0,071 (3 de 42); 0 em `bot`, `ddos` e `portscan`.
   O recall muda com ou sem eles sobretudo em `dos_slow` no L1 (0,825 contra 1,000).
4. Os erros conhecidos do dataset original e as correções do DistriNet (rotulagem revista,
   ICMP, RST, fragmentação de flows longos) são declarados, com a versão e a data do zip
   (`source-inventory.json#archive`, `#obtained_at`). **Declarado**: Liu, Engelen, Lynar, Essam
   e Joosen, "Error Prevalence in NIDS Datasets: A Case Study on CIC‑IDS‑2017 and
   CSE‑CIC‑IDS‑2018" (IEEE CNS 2022), reextraíram o CSE‑CIC‑IDS2018 dos pcaps originais com um
   CICFlowMeter corrigido: término de flow por FIN/RST mútuos e por ICMP, correções de bulk e de
   TCP segmentation offset. Eles rotularam de novo por janela de tempo × IP × filtro e criaram a
   categoria `Attempted` (ADR‑011). Arquivo `CSECICIDS2018_improved.zip` (10 426 851 729 bytes,
   SHA‑256 `7f7b6f80…`), obtido em 2026‑09‑20T17:48:05Z da página do DistriNet. A versão
   corrigida não publica número de versão, então a identidade é pelos hashes do zip e dos CSVs
   (`source_version = null`, com o motivo no inventário). Erros remanescentes da reextração não
   são conhecidos nem corrigidos por este projeto.
5. A comparação com a 004 (§9) é **qualitativa**: datasets, anos, topologias e composições
   de Test diferentes; nenhuma métrica é comparada numericamente entre as duas features.
6. A limitação intra-minuto da disponibilidade por início de flow (ADR-006) permanece para
   o método de 2017; o método de 2018 (microssegundos) não a tem, mas isso não é comparado
   como "melhoria" entre datasets — são fontes diferentes.
7. O custo entre construções desta grade (L4) não é comparável ao custo da 004 (T4) — apenas
   comparável dentro desta grade, na mesma GPU (§7).
8. `infiltration` não tem suporte para análise por família (acrescentada pela revisão do
   gate SC-403, §1.1): nenhum alvo por destino em Train ou Validation, e só 35 flows em
   Validation. Ela entra apenas no alvo binário e no grupo `sequential_structure_expected`,
   e nenhuma conclusão por família é tirada dela. **Observado**: 42 alvos no Test, nenhum
   indexável por destino; 16 episódios por destino e 10 por origem.
9. Escopo reduzido pela emenda de 2026-09-29, antes de qualquer treino final: três seeds
   (42–44) em vez de cinco, o que dá menos resolução às médias e desvios, e `max_epochs` 20
   em vez de 30. Validation e Test são pontuados em batches de 1 024; a diferença vs.
   batches de 128 fica no arredondamento de ponto flutuante (≤ 1e-6 nas métricas do teste
   local), igual nos dois modelos. **Observado**: três runs pararam no teto de 20 epochs ainda
   melhorando a Validation (paciência 5): `cicids2018-embargo-L1-gru_mc-44` (melhor epoch
   19), `cicids2018-global-embargo-L256-gru-43` (19) e `cicids2018-entity-L256-gru-42` (18). Os
   outros 15 pararam pela paciência; um deles, `cicids2018-embargo-L1-gru_mc-43`, exatamente na
   epoch 20 (melhor epoch 15).
10. **Aberturas do Test além da avaliação única** (acrescentada em T462; tudo em
    `test-access.jsonl`). Nenhuma mudou checkpoint, limiar, seleção ou configuração.
    - `cicids2018-global-embargo-L256` **abriu o Test duas vezes**. O primeiro `evaluate`
      (2026‑09‑30) morreu por falta de memória da GPU no benchmark de custo, depois de pontuar
      o primeiro run e sem gravar nenhum registro. A nova tentativa, com
      `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`, avaliou os seis runs
      (`prior_test_access: true`). As métricas de §2–§4 vêm só dessa segunda avaliação,
      completa.
    - **Detecção precoce refeita.** Em 2026‑09‑30, a primeira tentativa no L1 morreu por falta de
      RAM (exit 137) depois de registrar o acesso. As três seguintes geraram registros
      **inválidos** por dois defeitos de implementação: a unidade do rank invertida (cada alvo
      virava um episódio) e o agregado sobre episódios de Train/Validation, que não têm
      alarmes. Os defeitos foram vistos ao inspecionar esses registros: episódios de um alvo só
      e frações diluídas. A correção (`b4942fe`, com teste de regressão) restaura a definição
      pré‑registrada (R‑09: intervalos em segundos, só episódios de Test). Ela não muda a
      definição, os limiares nem os modelos. Os registros foram regenerados em 2026‑10‑01 (§6); os inválidos
      ficam fora de `results/`.
    - `sequence-report` de Test: três vezes em cada construção. O primeiro do global usou o
      perfil por destino e foi refeito; o runtime de 2026‑10‑01 refez os dois, com conteúdo
      idêntico. `compare-constructions` abriu o Test uma vez.
11. **Teto** (acrescentada em T462). Todas as configurações ficam com PR‑AUC ≥ 0,9986 e o
    L = 1 já atinge 0,99966 (§2). As diferenças são da ordem de 1e‑4 a 1e‑3 em PR‑AUC, entre
    configurações que erram de ~120 a ~2 500 flows por run num Test de 6,1 M. Sinais
    consistentes entre três seeds são descritos, não inferidos; não há teste de significância (`significance: null`). Com tão
    pouca margem, este dataset distingue mal mecanismos de sequência.
12. **Denominador da fração detectada** (acrescentada em T462, §6). Um episódio sem alvo
    indexável conta como não detectado. Por destino isso derruba `ddos` (4/14) e `portscan`
    (10/13) por falta de cobertura, não por falha do modelo. A fração detectada só é legível
    dentro de cada construção. O registro não persiste `size_indexed` por episódio, e a
    definição não foi alterada depois de ver o Test.

## 9. Comparação qualitativa com a feature 004

**Fonte de dados**: leitura lado a lado de `results/cicids-entity/analysis.md` (004) e das
seções acima; nenhum teste estatístico entre as duas features.

- **Mecanismo (MC − GRU) — concorda.** Na 004 o MC ficou nulo nas duas construções, com sinal
  misto entre seeds (004 §3.1, §3.3). Aqui também não ajuda, e o sinal é negativo nas três
  seeds das duas construções L256 (§3.1, §3.3). Nos dois datasets falta qualquer evidência de
  benefício do MC. Também não aparece nenhuma das condições que contariam como primeira
  evidência positiva: nem ganho concentrado em `bot`/`infiltration` com controles estáveis,
  nem detecção mais precoce com o mesmo PR‑AUC.
- **Construção por destino — concorda no sinal.** Nos dois datasets ela melhora em todas as
  seeds. Também é igual ou melhor que a global em todas as famílias com suporte, inclusive
  nos controles (aqui os empates estão no teto), e coincide com contexto de ataque homogêneo.
  Nos dois casos lê‑se como composição do contexto da vítima (MR‑305 da 004), com o Train
  diferente entre construções (MR‑306). Aqui o tamanho do efeito é limitado pelo
  teto.
- **Contexto global longo (GRU_glob256 − GRU1) — diverge.** Na 004, sob embargo, o contexto
  global de 256 flows melhorava claramente (004 §3.4). Aqui não ajuda e fica ligeiramente
  negativo. Há duas diferenças de desenho que podem explicar isso, nenhuma delas testada: (a)
  no CSE‑CIC‑IDS2018 corrigido, um flow isolado já separa quase tudo (L = 1 no teto), e na 004
  o L = 1 estava longe do teto; (b) a janela global cobre ~2 s aqui (ranks em microssegundos,
  taxa de flows alta), contra uma janela intra‑minuto na 2017.
- **Suporte por família.** O objetivo da 005 de dar suporte a `bot` foi alcançado (14 513 alvos
  de Test por destino, contra poucas centenas na 004), mas `bot` satura em todas as
  configurações. `infiltration` continua sem suporte. `web_attack` repete o padrão da 004
  (≈ 0 na global e alto por destino), agora com 37 alvos.
- **Diferenças de desenho** que tornam qualquer concordância uma observação, e não uma
  replicação formal: datasets, anos, topologias e composições de Test diferentes; ranks em
  segundos (2017) e em microssegundos (2018); `train_stride` 8 (004) e 32 (005);
  `max_epochs` 30 (004) e 20 (005); GPU T4 (004) e L4 (005); 3 seeds nas duas.

## 10. Conclusão (SC-405)

**Fonte de dados**: síntese de §2–§8; compatível com o sinal observado, inclusive nulo.

- **MC_ent − GRU_ent = −0,00018 ± 0,00010 PR‑AUC** e **MC_glob − GRU_glob = −0,00099 ±
  0,00020** (n = 3, negativos nas três seeds). Nas duas, a FPR no limiar de Validation sobe nas
  três seeds. Entre dois modelos equivalentes (L = 1, §3.5), a diferença é +0,00001 ± 0,00003.
  O Memory Caching, tal como adaptado, **não melhora** a detecção em nenhuma construção do
  CSE‑CIC‑IDS2018 corrigido: piora pouco e de forma consistente, mais na ordem global. Também
  não detecta mais cedo (§6) e não tem como ganhar em `bot`, que satura (§4). A predição
  pré‑registrada era MC − GRU nulo. O observado vai de nulo a ligeiramente negativo, e nenhuma
  das condições de evidência positiva se cumpre. Somado à 003 e à 004, é um resultado nulo
  (com tendência negativa) observado em dois datasets. Ele não é uma replicação formal (§9).
- **GRU_ent − GRU_glob = +0,00022 ± 0,00002** no conjunto comum (+0,00077 ± 0,00025 para o
  MC). A construção por destino é a melhor configuração, como na 004. O ganho é geral, inclui
  os controles e coincide com contexto homogêneo da vítima (§5), com Train diferente entre
  construções (§8.2). Pela regra MR‑305 da 004, lê‑se como **composição do contexto**, não como
  memória de longo alcance.
- **GRU_glob256 − GRU1 = −0,00011 ± 0,00006.** O contexto global de 256 flows (~2 s) não
  ajuda.
- **Leitura geral.** O CSE‑CIC‑IDS2018 corrigido, com estas features, fica no teto já com um
  flow isolado (§2, limitação 11). Ele confirma a ausência de benefício do MC, mas tem pouca
  resolução para discriminar mecanismos de sequência. Como baseline para a 006, o número de
  referência é a GRU por destino (PR‑AUC 0,99997 ± 0,00002, 121 erros por run no limiar de
  Validation). Qualquer ganho futuro nesse cenário precisa ser lido contra esse teto.
- **Pendências antes do uso no artigo**:
  - o aceite da revisão constitucional (gate 5). A verificação dos seis itens está em
    [constitutional-review.md](constitutional-review.md), junto com as decisões que cabem ao
    pesquisador, inclusive a exposição de §1.1 e as aberturas do Test da limitação 10;
  - a fração de contexto de Test dentro de janelas de Train/Validation (condição (d), §5),
    que exige `sequence-report --split train/validation` no Colab;
  - SC‑402 parte 2 (T460): a reconstrução da preparação numa segunda sessão.
