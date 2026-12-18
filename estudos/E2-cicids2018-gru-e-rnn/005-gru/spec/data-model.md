# Data Model — Admissão do CSE‑CIC‑IDS2018 corrigido e grade por entidade

**Feature**: [spec.md](spec.md) · **Plano**: [plan.md](plan.md) · **Pesquisa**: [research.md](research.md)

Complementa o modelo de dados das features 001–004. Só o que é novo ou muda está aqui; tudo
o que não é citado (split com `gap`, armazém de contexto, índice por entidade, protocolo,
registros de comparação) é reutilizado byte a byte.

## 1. Fonte admitida (`data/raw/CSECICIDS2018-improved/`)

Versionado no Git: `source-inventory.json`, `temporal-evidence.json`, `label-map.json`.
Fora do Git (`.gitignore`): `CSECICIDS2018_improved.zip` e os CSVs extraídos (`csv/`).

| Artefato | Conteúdo | Regras |
| --- | --- | --- |
| `source-inventory.json` | `{schema_version, dataset_name: "CSE-CIC-IDS2018", dataset_variant: "DistriNet_CNS2022_improved", institution: "Canadian Institute for Cybersecurity / Communications Security Establishment", correction: {authors, paper, venue: "IEEE CNS 2022", page}, official_page, download_url, acquisition_channel, obtained_at, researcher_confirmed, archive: {path_hint, size_bytes, sha256}, selected_files: [{path, capture_id, boundary_id, encoding, rows, rows_blank_trailing, duplicate_flow_rows, sha256, schema: [...header...], excluded_rows?: {ranges: [[início, fim]], count, reason}}], inventory_hash}` | `archive.sha256` medido no primeiro download; `duplicate_flow_rows` = linhas com mesmo (`Flow ID`, `Timestamp`) no arquivo (contadas, nunca removidas); `inventory_hash` cobre tudo menos ele próprio; `excluded_rows` (opcional, índices de linha de dados 0‑based inclusivos) é uma declaração do pesquisador que o `audit` prova contra os bytes — só pode cobrir linhas que contradizem o `capture_id` do arquivo (R‑06, T450) |
| `temporal-evidence.json` | `{method_id: "cicids2018_utc_start_timestamp_v1", method_version: "1", availability_field: "timestamp", availability_kind: "field", semantics: "flow_start", clock: "24h", hour_rule: null, timezone: "+00:00", timezone_reason, unit: "microseconds_since_epoch", resolution: {<path>: "microsecond"}, timestamp_formats: {<path>: ["%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S"]}, plausible_local_range: ["00:00", "23:59"], tie_policy: "same_instant_is_simultaneous", boundary_rules: ["file", "capture_day"], capture_site_offset: "-05:00", capture_site_offset_reason, exporter_identity: "CICFlowMeter (GintsEngelen fork, DistriNet corrected release)", exporter_version, evidence_refs: [...], source_file_hashes: [...], evidence_hash}` | `hour_rule` MUST ser `null` com `clock = 24h`; formatos confirmados pelo `audit` em 100 % das linhas; `capture_site_offset` (só no método UTC) é o relógio em que `capture_day` e a faixa plausível são julgados — o rank continua UTC (R‑06, T450) |
| `label-map.json` | `{schema_version, schema: "cicids2018_improved_v1", attempted_policy: "attack_same_family", labels: {"<rótulo minúsculo>": {family, attempted: bool, category_source: "Attempted Category"}}, family_groups: {...}, label_map_hash}` | todo rótulo do dataset aparece; rótulo ausente ⇒ `INVALID_LABEL` na admissão; o hash entra no `preparation_hash` e no protocolo congelado |

## 2. Schema `cicids2018_improved_v1` (`data/schema.py`)

| Elemento | Regra |
| --- | --- |
| Identidade (excluída das features) | `flow id`, `src ip`, `src port`, `dst ip`, `dst port`, `timestamp`, `label`, **`attempted category`** |
| Features candidatas | todas as demais colunas do cabeçalho declarado (R‑03); nomes novos adicionados a `CIC_FEATURES`; cabeçalho com nome não registrado ⇒ `INVALID_SCHEMA` |
| Duplicatas registradas | nenhuma |
| Rótulos | `ATTACKS` ∪ `{benign}` com os rótulos do DistriNet e seus ` - attempted` (R‑04) |
| Famílias | `FAMILIES` estendido; `FAMILY_CODES` inalterado |
| Grupos | `family_groups(schema)`: 2018 ⇒ `sequential_structure_expected` inclui `infiltration` |
| Chaves de entidade | `ENTITY_KEY_FIELDS` já aceita `src ip`/`dst ip`; sal e derivação inalterados |

## 3. Método temporal `cicids2018_utc_start_timestamp_v1` (`data/temporal.py`)

| Campo | Valor | Regra |
| --- | --- | --- |
| parse | `datetime.strptime(text, fmt)` com os formatos declarados, hora 0–23 | sem regra de +12 h; hora fora de 0–23 ou formato não casado ⇒ `TIMESTAMP_PARSE_FAILED` |
| rank | `int((local.replace(tzinfo=UTC)).timestamp() * 1e6)` calculado em inteiros (segundos × 10⁶ + microssegundo) | int64; unidade `microseconds_since_epoch` |
| `units_per_second` | 1 000 000 | derivado de `unit`; 2017 ⇒ 1 |
| `capture_day` | data UTC do início | MUST coincidir com `capture_id` do arquivo |
| resolução observada | `microsecond` se algum valor tem microssegundo ≠ 0, senão `second` | comparada com a declarada por arquivo |

## 4. Preparação `cicids2018-improved-blocked-embargo-v1`

Estrutura idêntica à da 004, com estes acréscimos:

| Artefato | Conteúdo | Regras |
| --- | --- | --- |
| `split.json#rank_unit_seconds` | `1e-06` | ausente ⇒ 1 (2017); segmentos = `(rank − first) // (segment_seconds × units_per_second)`; entra no `split_hash` das preparações novas |
| `<split>/attempted.npy` | int8 `[N_split]`: −1 = não se aplica, 0–6 = categoria DistriNet | escrito com `families.npy`; Test só na materialização autorizada; nunca feature; nunca lido por treino/seleção |
| `prepared.json#label_map_hash` | hash de `label-map.json` | entra no `preparation_hash` |
| `prepared.json#source` | `{kind: "cicids2018_improved", variant, inventory_hash, evidence_hash, selected_files: [...]}` | `selected_files` só quando o perfil restringe dias (desenvolvimento) |
| `context/index.sqlite` | inalterado (rank int64 já era `INTEGER`) | — |
| identidade portátil (`preparation-identity`) | `{strategy, segment_seconds, rank_unit_seconds, pattern, counts, partition_hashes, inventory_hash, evidence_hash, label_map_hash, simultaneity_groups, largest_group, blocks_sha256, embargo, segments_per_partition, preprocessing_hash, context_store: {features_sha256, index_sha256, labels_sha256, keys_sha256}, portable_identity_sha256}` | independente de plataforma (não inclui `split_hash`, `preparation_id`, caminhos, versão do SQLite) |

Registro de reconstrução versionado:
`results/validation/cicids2018-improved-blocked-embargo-reconstruction.json` =
`{schema_version, task, config, preparation_id_first, portable_identity, environment, timing, blocks_per_partition, composition_train_validation_only, coverage_by_construction: {destination_host: {...}, global: {...}}, no_test_label_statistics: true}` — criado na primeira construção (`--write`), comparado nas seguintes (`--expect`).

## 5. Perfis (`configs/`)

| Perfil | `experiment_kind` | Diferenças |
| --- | --- | --- |
| `final/cicids2018-entity-L256.json` | final | `source.kind = cicids2018_improved`; `preprocessing.schema = cicids2018_improved_v1`; `sequence = {length 256, stride 1, train_stride <decidido em R‑08>, key destination_host, history file}`; `reproducibility.seeds = [42, 43, 44, 45, 46]`; `experiment_id = cicids2018-entity-L256` |
| `final/cicids2018-global-embargo-L256.json` | final | idem com `key = global` |
| `final/cicids2018-embargo-L1.json` | final | idem com `length = 1`, `key = global` |
| `development/cicids2018-smoke.json` | development | `source.selected_files` (um dia), `development_limits.max_train_batches`/`max_eval_batches`, uma seed; nunca congelado; `run.json` registra segundos por batch de treino e de avaliação para a regra de `train_stride` (menor ∈ {8, 16, 32} com a grade ≤ 24 h na L4) |
| `development/cicids2018-one-day-audit.json` | development | um dia, só para medir `audit`/`prepare` (R‑07) |

Invariante (FR‑407): os três perfis finais diferem entre si apenas em `sequence.key` e
`sequence.length`; um teste compara os JSONs após remover esses campos e `experiment_id`.

## 6. Episódio de ataque e relatório de detecção precoce

| Entidade | Campos | Regras |
| --- | --- | --- |
| Episódio | `episode_id` (sha256 de `key_kind:family:entity_key:first_flow_id`[:32]), `key_kind` ∈ {`destination_host` (primário), `source_host` (secundário)}, `family`, `entity_key` (hash), `partition`, `capture_id`, `start_rank`, `end_rank`, `start_seconds_in_day`, `size`, `size_indexed`, `truncated_before` (bool), `attempted_fraction` | derivado de `<split>/labels.npy`, `families.npy`, `attempted.npy`, chaves e ranks do `context/index.sqlite`; alvos `Attempted` incluídos; corte quando o intervalo entre ataques consecutivos > `segment_seconds` ou muda o dia; derivado uma vez por `key_kind`; Test só após avaliação autorizada |
| Métrica por run × episódio | `run_id`, `model`, `seed`, `episode_id`, `detected`, `targets_until_first_alarm` (int ou null), `seconds_until_first_alarm` (float ou null), `recall_at_k: {1, 10, 100}`, `size_indexed` | alarme = `sigmoid(logit) ≥ validation_threshold` do run; ordem por rank |
| Agregado | por (`key_kind`, família, modelo): `episodes`, `detected_fraction`, `targets_until_first_alarm: {median, p90}` (detectados), `recall_at_k: {k: mean}`; por (`key_kind`, família): `mc_minus_gru: {metric: {mean, std, per_seed}}` pareado por episódio e seed | `significance: null`; `destination_host` é o resultado primário |
| Registro | `results/<experimento>/early-detection/<record_id>.json` selado (`record_hash`), `record_id = "early-detection-" + hash(conteúdo sem test_access_refs)[:32]`; resumo em `results/<experimento>/early-detection.json` | acesso a Test em `test-access.jsonl` (`purpose: early-detection`) |

## 7. Registros do protocolo (acréscimos)

| Registro | Campo novo | Regra |
| --- | --- | --- |
| `frozen-protocol.json` | `label_map_hash`, `attempted_policy`, `inventory_hash`, `rank_unit_seconds`, `coverage` (já existia) | recusa freeze se os runs discordam de qualquer um |
| `comparison.json` (`compare`) | `recall_by_family_excluding_attempted` (Test), `attempted_fraction_by_family` | só quando `attempted.npy` existe na partição; senão `null` com razão |
| `test-access.jsonl` | `purpose: early-detection` | um evento por invocação |

## 8. Notebook `notebooks/run_cicids2018_entity.ipynb` (orquestração)

Estado do notebook = artefatos no Drive (`MyDrive/ids-experiment/`):

| Caminho no Drive | Conteúdo | Quem escreve |
| --- | --- | --- |
| `repo/ids-experiment.bundle`, `repo/bundle.json` | código pinado | `scripts/sync_colab_bundle.py` (local) |
| `dataset/CSECICIDS2018_improved.zip` | arquivo original (Drive ≥ 30 GB livres, Clarifications) | `acquire` |
| `prepared/<preparation_id>.tar`, `.sha256` | preparação completa | célula de persistência após `prepare` |
| `results/…`, `checkpoints/…` | registros e checkpoints | CLI (`runtime.results_root/checkpoints_root`) |
| `results/notebook-runtime/<run_tag>-cicids2018/` | cópias de perfil em runtime, relatórios de audit, medições de orçamento | notebook |

Nenhum caminho do Drive recebe memmap ou SQLite em uso (ADR‑008 §4): tudo que é lido por
`prepare`/`train` fica em `/content/scratch`.
