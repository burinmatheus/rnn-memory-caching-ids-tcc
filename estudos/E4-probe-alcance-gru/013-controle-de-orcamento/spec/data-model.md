# Data Model — Feature 013

## Perfis `configs/probe013/final/probe013-L<L>.json`

É o `configs/probe007/final/probe007-L<L>.json` com estas mudanças, e só estas:

| Campo | Valor |
| --- | --- |
| `models` | `["gru", "gru_mc"]` |
| `training.max_epochs` | 60 |
| `reproducibility.seeds` | `[42, 43, 44, 45, 46, 47]` |
| `learning_criterion.seeds_required` | 4 |
| `runtime.*_root` | `results/probe013`, `checkpoints/probe013`, `data/processed/probe013` |

## Pins da 007 (`config.py`)

Os sha256 de quatro arquivos da 007:
- `preparation-identity.json`;
- `probe-identity-L1024.json`;
- `probe-identity-L4096.json`;
- `summary.json`.

## Registros por experimento e run

Os da 007, sem mudança: `experiment.json`, `run.json`, `history.jsonl`, `frozen-protocol.json`,
`test-access.jsonl`, avaliações, `comparison.json` e `inspection/`.

## `results/probe013/summary.json`

```text
{schema_version, record_hash, learning_threshold: 0.9, seeds_required: 4,
 runs: {gru|gru_mc: {L: {seed: {learned_epoch|null, state, best_validation_pr_auc}}}},
 learned: {gru|gru_mc: {L: {by_epoch_30, by_epoch_60, median_epoch}}},
 l_star: {gru, gru_mc}, l_star_007: {gru: 256, gru_mc: 4096},
 outcome: "H-O" | "H-O partial" | "H-M" | "inconclusive",
 positive_evidence: {L: {mc_learns, base_fails, test_higher_all_seeds, holds}},
 reproducibility_007: {gru|gru_mc: {L: {seed: {max_abs_difference, identical_within_1e-6}}}},
 reference_007: {summary_sha256}}
```
