# Data Model — Feature 011

Todos os registros usam o selo do projeto (`record_hash` = sha256 do JSON canônico sem o campo)
e `schema_version: 1`.

## Perfil `stab011-<receita>-L<L>.json` (configs/ctu011/final/)

É o `grid010-L<L>.json` com estas mudanças, e só estas (R‑02):

| Campo | Valor |
| --- | --- |
| `models` | `["rnn"]` |
| `model.segment_size`, `model.gate_size`, `model.mc_architecture_version` | `null` |
| `training.learning_rate` | `0.0003` (`lr3e-4`) ou `0.0001` (`lr1e-4`) |
| `gate.decision_sha256` | `null` (perfil de um só modelo) |
| `runtime.*_root` | `results/ctu011`, `checkpoints/ctu011`, `data/processed/ctu011` |

**Validação**: o `ProfileConfig` da 010, mais as checagens da 011:
- o nome do arquivo bate com a receita e o L;
- a taxa é a da receita;
- comparado com o `grid010-L<L>`, o perfil só muda nos campos acima.

## Pins da 010 (`config.py`, R‑03)

| Pin | Valor |
| --- | --- |
| `DECISION_010_SHA256` | `b5b3852da8545516ab6269f49495a6540771a8d881065288067d7aa0cacd3a4b` |
| `VIEW_010_SHA256` | `8f4bcbc555ae20e24e94645412b4de43095b8a24d342db4514d223a655669ed7` |
| `VIEW_HASH` | `024b6b88aa4117490a42add71210e5c0a3b280d2fb6dc801301186b4a0de3609` |
| `SUMMARY_010_RECORD_HASH` | `61f6df15b6bc075f8df9b23b035f0a17990bea632fb48515525b29e29555b9b8` |

## Experimento e run

São os registros do trainer da 008, sem mudança: `experiment.json`, `run.json`, `states.jsonl`,
`history.jsonl`, `gate-metrics.json` e checkpoints. Cada run tem um destes estados: `created`,
`training`, `selected`, `failed`, `evaluating`, `completed`. Uma run `failed` registra `reason`
(por exemplo, `non_finite`) e `in_progress_epoch`.

## `frozen-protocol.json` (R‑04)

O formato é o da 009 (`protocol_hash`, `checkpoints`, `failed`, `code_hash`, `lock_hash`,
`threshold`, `gate_decision_hash`, …), com duas diferenças:
- `models: ["rnn"]`;
- o campo novo `reference_010`, com `{decision_sha256, view_sha256, view_hash}`.

O estado do experimento passa de `draft` para `frozen` e depois para `evaluated`, como na 009.

## `comparison-011.json` por experimento (R‑05)

```text
{schema_version, record_hash, experiment_id, recipe, length, protocol_hash,
 evaluation_id, reference_010: {comparison_record_hash},
 per_seed: {"42": {status, test_pr_auc, test_roc_auc,
                    mc010_minus_stab: number|null, stab_minus_rnn010: number|null}, ...}}
```

## `summary.json` da 011 (R‑06)

```text
{schema_version, record_hash, created_at, learns_pr_auc: 0.99,
 recipes: {"lr3e-4": {runs: {L: {seed: {gate_pr_auc, learns, learning_epoch, state, reason,
                                         max_epoch_drop}}},
                      l_star, failures, non_finite, valid}, "lr1e-4": {...}},
 reference_010: {summary_record_hash, l_star_rnn_mc: 4096, l_star_rnn: null},
 l_star_rnn_est, outcome: "H-S" | "H-R" | "intermediate" | "inconclusive"}
```

**Regras**:
- `max_epoch_drop` é o maior `pr_auc[e−1] − pr_auc[e]` de Validation entre epochs
  consecutivas, ou 0 se nunca houver queda.
- `valid` exige `non_finite == 0` e um `l_star` não nulo.
- `l_star_rnn_est` é o maior `l_star` entre as receitas válidas.
