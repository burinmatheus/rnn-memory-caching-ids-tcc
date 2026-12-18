# Data Model — Feature 016

## Condições

| Nome | Estados do segmento 0 a N − 2 | Estado do último segmento |
| --- | --- | --- |
| `original` | da janela | da janela |
| `swap_final` | da janela | do par |
| `swap_cache` | do par | da janela |
| `swap_all` (só conferência) | do par | do par |

As chaves vêm sempre dos estados usados. A consulta vem do último flow da janela, idêntico no par.

## `results/probe016/intervention016-L<L>/<run_id>/logits.npy`

float32 `[W, 3]`, com W = 2 × 4 096 janelas de Validation em ordem de janela e as colunas
`original`, `swap_final` e `swap_cache`.

## `results/probe016/intervention016-L<L>/<run_id>/intervention.json` (selado)

```text
{schema_version, record_hash, kind: "cache_intervention", experiment_id, length, run_id_013,
 seed, run_record_hash_013, checkpoint: {path, sha256, epoch}, probe_identity_hash,
 conditions: ["original", "swap_final", "swap_cache"], windows, pairs,
 logits_sha256,
 reproduction: {recorded_pr_auc, original_pr_auc, abs_difference, tolerance: 1e-4,
                status: "reproduced" | "not_reproduced"},
 swap_all_max_abs_difference,
 metrics: {condition: {pr_auc, roc_auc, paired_accuracy,
                       mean_logit: {negative, positive},
                       gate: {negative|positive: {last_segment, segment_0, uniform}}}},
 commit, environment, created_at}
```

## `results/probe016/summary.json` (selado)

```text
{schema_version, record_hash, threshold: 0.01, bootstrap: {resamples: 2000, seed: 16016,
 unit: "pair", interval: [0.025, 0.975]},
 runs: {L: {seed: {status, pr_auc: {condition: value},
                   delta: {swap_final|swap_cache: {value, low, high, changes}},
                   class: "R" | "C" | "A" | "Q" | null}}},
 outcome: {L: "R" | "C" | "A" | "Q" | "misto"}, counts: {L: {class: n}},
 secondary: {L: {seed: {paired_accuracy, mean_logit, gate}}},
 reference_007, reference_013, created_at}
```
