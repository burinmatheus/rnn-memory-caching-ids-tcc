# Data Model — Feature 015

## Perfis `configs/probe015/final/probe015-K<K>.json`

O `configs/probe007/final/probe007-L256.json` com os campos de orçamento da 013 (`models` =
`["gru", "gru_mc"]`, `training.max_epochs` = 60, `reproducibility.seeds` = 42–47,
`learning_criterion.seeds_required` = 4), o `runtime` na raiz da 015 e mais o bloco:

```json
"interleave": {"k": K, "distance": 256, "seed": 15015,
               "distractor_positive_rate": 0.5,
               "distractor_policy": "other_pair_avoid_same_host"}
```

## Arrays por K e partição (`scratch/probe015-K<K>/<partição>/`)

| Arquivo | Tipo | Forma | Conteúdo |
| --- | --- | --- | --- |
| `distractors.npy` | int64 | [P, K − 1] | índices de pares distratores (≠ o próprio par) |
| `distractor_positive.npy` | bool | [P, K − 1] | se o distrator entra como positivo |
| `streams.npy` | uint8 | [P, K·256] | fluxo de cada posição; 0 é o alvo, e a última posição é 0 |

## `results/probe015/interleave-identity-K<K>.json` (selado)

```text
{schema_version, record_hash, kind: "interleaved_probe", k, distance, length: K·256, seed,
 interleave: <bloco do perfil>, probe: <bloco probe da base>, base_identity_hash,
 arrays: {partição: {nome: sha256}},
 composition: {partição: {pairs, distractor_positive_rate, same_host_fraction}},
 feature_names: <007> + ["is_target_host"], preparation: <da base>, created_at}
```

## Registros por experimento e run

Os da 007, sem mudança; `probe_identity_hash` aponta para a identidade intercalada.

## `results/probe015/summary.json`

```text
{schema_version, record_hash, learning_threshold, seeds_required,
 runs: {gru|gru_mc: {K: {seed: {state, learned_epoch, history_learned_epoch, stable, epochs,
                                best_validation_pr_auc, gate|null}}}},
 learned: {gru|gru_mc: {K: {seeds, by_epoch_30, by_epoch_60, median_epoch, stable}}},
 learns, k_star: {gru, gru_mc}, outcome: "H-S" | "H-T" | "H-N" | "inconclusive",
 gate_reading: {K: {seed: "selective" | "other"}}, positive_evidence, reference_007}
```
