# Data Model — Sequências por entidade com embargo entre partições

**Feature**: [spec.md](spec.md) · **Plano**: [plan.md](plan.md) · **Pesquisa**: [research.md](research.md)

Complementa o modelo de dados das features 001–003. Só o que é novo ou muda está aqui.

## 1. Segmento `gap` (split)

| Campo | Onde | Regra |
| --- | --- | --- |
| `split.pattern[i] = "gap"` | configuração | posição admitida; `train`, `validation` e `test` continuam obrigatórios ao menos uma vez |
| flows de segmento `gap` | `split-index.sqlite` | **ausentes** da tabela `flows`; nunca são alvo |
| `embargo` | `split.json` | presente **apenas** quando o padrão contém `gap`: `{gap_segments, gap_flows, by_origin_block: [{origin_block_id, source_hash, capture_id, boundary_id, gap_segments, gap_flows, empty_partitions: [...]}]}` |
| `segments_per_partition.gap` | `split.json` | contagem de segmentos `gap`; ausente sem gap |
| `counts` / `partition_hashes` | `split.json` | inalterados (só alvos) |

Invariantes (MR‑303): para todo alvo de Validation ou Test existe ao menos um segmento
`gap` entre ele e qualquer alvo de Train do mesmo origin block, em ambas as direções,
**inclusive na fronteira entre o último segmento de um ciclo e o primeiro do seguinte**;
por isso o padrão de referência termina em `gap`. A atribuição é função do
rank; nenhum rótulo é lido. Padrão sem `gap` ⇒ manifesto e `split_hash` idênticos ao código
da 003 (teste dourado).

## 2. Armazém de contexto (`context/`)

Escrito por `prepare` quando o perfil declara `sequence.history = file`. Ordem: por origin
block (arquivo, captura, dia), depois (rank, `flow_id`) — a mesma ordem de admissão.

| Artefato | Conteúdo | Regras |
| --- | --- | --- |
| `context/features.npy` | float32 `[N_all, F]`; F = `feature_names` da preparação | transform‑only com o `Preprocessor` ajustado em Train; inclui flows de gap e de Test |
| `context/index.sqlite` | tabela `context(position INTEGER PK, flow_id TEXT UNIQUE, origin_block_id TEXT, source_hash, capture_id, boundary_id, availability_rank INTEGER, partition TEXT, partition_position INTEGER NULL, destination_key TEXT, source_key TEXT)` | `partition ∈ {train, validation, test, gap}`; `partition_position` é a posição em `<split>/*.npy` (NULL para gap); chaves = hash hex de 32 caracteres; índices em `(origin_block_id, destination_key, position)` e `(origin_block_id, source_key, position)` |
| `context/labels.npy` | int8 `[N_all]` | 0/1 para train, validation e gap; **−1 para test**, permanentemente; lido apenas por `sequence-report` |
| `context/keys.json` | `{schema_version, function: "sha256", salt: "ids-experiment-entity-v1", width_bits: 128, fields: {destination_host: "destination ip", source_host: "source ip"}, normalization: "strip"}` | sem IPs |
| `prepared.json#context_store` | `{available: true, num_flows, index_sha256, features_sha256, labels_sha256, keys_ref}` ou `{available: false}` | entra em `artifacts` e no `preparation_hash` |

Proibições: nenhum IP em claro em qualquer artefato; `context/` nunca contém rótulo de Test;
`test/labels.npy` e `test/families.npy` continuam escritos somente por `materialize_test`.
`test/recipe.json` mantém `materialized: false` até a avaliação autorizada; a bandeira de
Test materializado passa a ser a existência de `test/labels.npy` (antes: `test/features.npy`,
que continua sendo escrito por `materialize_test` para o caminho `history = block`).

## 3. Chave de entidade

| Atributo | Valor |
| --- | --- |
| Derivação | `sha256(salt + ":" + ip_normalizado).hexdigest()[:32]` |
| `ip_normalizado` | valor da coluna com espaços externos removidos; não é interpretado como endereço |
| Uso permitido | agrupar flows em listas por (origin block, chave); rotular amostras de `inspect`; relatórios |
| Uso proibido (MR‑304) | features, preprocessing, class weight, seleção, split |
| `sequence.key = global` | chave = `origin_block_id` (uma lista por arquivo/captura/dia) |

## 4. Índice de sequência por entidade (`entity_history_v1`)

Construído em memória a partir de `context/index.sqlite`; persistido em
`sequence-<split>.json` (hash) e reconstruído deterministicamente em cada carga.

| Campo | Regra |
| --- | --- |
| `algorithm` | `entity_history_v1` (vs. `block_offsets_v1` da 003) |
| `key`, `history` | valores da configuração efetiva; `history` é sempre `file` neste algoritmo |
| `length`, `stride`, `split`, `preparation_id` | como hoje |
| lista por chave | posições do armazém com o mesmo (origin block, valor de chave), em ordem crescente de posição |
| alvo elegível | flow da partição `split` com índice `j ≥ length − 1` na sua lista; stride aplicado por chave sobre os elegíveis em ordem de posição (Validation/Test: stride 1) |
| `entry(i)` | `{target_flow_id, partition_position, block_id, entity_key, context_positions: [L posições crescentes, a última é o alvo], availability_span_ranks, availability_span_seconds, context_partitions: {train, validation, test, gap: contagens}}` |
| `num_sequences` | número de alvos após stride |
| `targets_flow_ids_hash` | sha256 dos `flow_id` dos alvos em ordem |
| `sequence_index_hash` | hash de `{schema_version, algorithm, key, history, preparation_id, split, length, stride, num_sequences, targets_flow_ids_hash, context_index_sha256}` |
| `coverage` (fora do hash) | `{unit: "targets", by_family: {família: {eligible, discarded_incomplete}}, total: {...}}`; famílias de `<split>/families.npy`; para `test` só aparece em registros escritos após autorização |
| `availability_span` (fora do hash) | `{unit: "availability_rank_units", rank_unit_seconds: 1, num_windows, p50, p95, max, share_within_one_simultaneity_group}` |

Invariantes (MR‑301/302): toda posição da janela pertence ao mesmo origin block e à mesma
chave do alvo; posições e ranks são não decrescentes; a última posição é o alvo; nenhuma
posição é posterior ao alvo. Com `key = global` e `history = block` o índice é o
`SequenceIndex` da 003, byte a byte.

## 5. Dataset por entidade

| Item | Regra |
| --- | --- |
| `x` | `torch.from_numpy(np.array(context_features[context_positions], copy=True))` → `[L, F]` float32 |
| `y` | `<split>/labels.npy[partition_position]` → escalar float32 (0/1) |
| `target_counts()` | apenas rótulos de alvos da partição; base do class weight em Train |
| leitura de `context/labels.npy` | **nunca** pelo dataset, pelo trainer, pelo class weight ou pela seleção |
| Batch | `[B, L, F]` → `[B]`, contratos inalterados |

## 6. Predições por alvo (avaliação)

| Artefato | Conteúdo |
| --- | --- |
| `evaluations/<id>/predictions.npy` | float32 `[num_sequences]`, um logit por janela na ordem do índice de Test |
| `evaluations/<id>/predictions.json` | `{schema_version, evaluation_id, run_id, sequence_index_hash, targets_flow_ids_hash, num_sequences, predictions_sha256}` |
| `metrics.json` | ganha `predictions_ref`, `coverage` do índice de Test, `diagnostics.by_threshold.*.recall_by_family_group` |

## 7. Comparação entre construções

| Campo | Regra |
| --- | --- |
| entradas | dois experimentos com comparação válida, Test já aberto em ambos, mesma `preparation_hash`, seeds, `feature_names`, `length`, `history`, `threshold`; `sequence.key` diferente |
| trilha de acesso | antes de ler qualquer `test/labels.npy`, `require_test_opened(root, purpose="compare-constructions:<outro>")` em **cada** experimento; a linha resultante em `test-access.jsonl` é referenciada no registro (`test_access_refs`) |
| fator confundido declarado | `train_sets: {A, B}` com `num_sequences`, positivos, negativos e `class_weight` de Train de cada construção (de `run.json`/protocolo), reportado ao lado das diferenças |
| conjunto comum | interseção por `flow_id` dos alvos de Test dos dois índices (reconstruídos da preparação) |
| por (modelo, seed) | métricas de cada experimento sobre o conjunto comum (PR‑AUC, ROC‑AUC, Precision/Recall/F1/FPR no limiar de referência e no limiar de Validation do run) e sobre a cobertura própria |
| diferenças | B − A por seed; média e desvio (ddof = 1); `significance: null` com motivo, como em `compare` |
| cobertura | por construção, partição e família: alvos elegíveis / total de flows da partição |
| saída | `results/<A>/construction-comparisons/<id>/{comparison.json, comparison.csv}` selados; ponteiro `results/<A>/construction-comparison.json` |

## 8. Famílias e grupos

| Registro | Valores |
| --- | --- |
| `FAMILY_CODES` | `benign, brute_force, dos, heartbleed, web_attack, infiltration, bot, portscan, ddos, attack, dos_slow, dos_fast` (dois últimos novos, ao fim) |
| `FAMILIES` (rótulo → família) | slowloris, slowhttptest → `dos_slow`; hulk, goldeneye → `dos_fast`; demais inalterados; `dos` só para preparações antigas |
| `FAMILY_GROUPS` | `sequential_structure_expected: {brute_force, bot, dos_slow, portscan}`; `controls_no_structure_expected: {ddos, dos_fast, web_attack}`; `other: {heartbleed, infiltration, attack}` |

## 9. Relatório de sequência (`sequence-report-<split>.json`)

| Campo | Regra |
| --- | --- |
| `split`, `key`, `history`, `length`, `stride`, `sequence_index_hash` | do índice reconstruído |
| `coverage` | como no índice |
| `availability_span` | ranks e segundos |
| `context_composition.by_target_family` | `{attack_share_labeled, unlabeled_share, context_partition_shares: {train, validation, test, gap}, num_windows}` — a fração vinda de `test` quantifica a exposição autorizada pela emenda 1.1.0 (condição d) |
| acesso | `train`/`validation`: sempre; `test`: exige `require_test_opened` e junta `test/labels.npy` |

## 10. Ablação por origem (registro de Validation)

`compare --partition validation` escreve `results/<exp>/validation-comparison.json`:
`{partition: "validation", ablation: bool, key, per_run: [{model, seed, best_epoch,
pr_auc, roc_auc, validation_threshold, precision, recall, f1, fpr}], aggregates,
paired_differences_mc_minus_gru}`; nunca lê protocolo, Test ou checkpoints. Com
`key = source_host` o registro leva `ablation: true` e `label: "identity_shortcut_ablation"`.
