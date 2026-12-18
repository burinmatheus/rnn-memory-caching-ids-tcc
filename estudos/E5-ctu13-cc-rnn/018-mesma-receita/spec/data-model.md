# Data Model — Feature 018

Todos os registros usam o selo do projeto (`record_hash` = sha256 do JSON canônico sem o campo)
e `schema_version: 1`.

## Perfil `rec018-<receita>-L<L>.json` (configs/ctu018/final/)

É o `grid010-L<L>.json` com estas mudanças, e só estas (R‑02):

| Campo | Valor |
| --- | --- |
| `models` | `["rnn_mc"]` |
| `training.learning_rate` | `0.0003` (`lr3e-4`) ou `0.0001` (`lr1e-4`) |
| `runtime.*_root` | `results/ctu018`, `checkpoints/ctu018`, `data/processed/ctu018` |

Comparado com o `stab011-<receita>-L<L>.json` da 011, difere só em `models`,
`model.segment_size` (64), `model.gate_size` (64), `model.mc_architecture_version`
(`rnn_mc_state_key_gate_v2`), `gate.decision_sha256` (a decisão da 010) e `runtime`.

**Validação**: a classe de perfil da 018 (um perfil `["rnn_mc"]` é validado como o par da 010),
mais as checagens da 018:
- o nome bate com a receita e o L;
- a taxa é a da receita;
- num perfil `final`, L ∈ {256, 1 024, 4 096} e as duas comparações acima.

## Pins (`config.py`, R‑03)

| Pin | Valor | Fonte |
| --- | --- | --- |
| decisão, visão, `view_hash` e resumo da 010 | os da 011 (`b5b3852d…`, `8f4bcbc5…`, `024b6b88…`, `61f6df15…`) | `ids_ctu13_stability_experiment.config` |
| `SUMMARY_011_SHA256` | `b4516f48317bdaed586efcfa4779f61566eb7bd4ccdd22ccbd8f85014f1c0eda` | `results/ctu011/summary.json` |
| `SUMMARY_011_RECORD_HASH` | `29bf3323615c0b7504e91523e1013563d4d0cc2c44326eff5148499accc0ba10` | idem |

## Experimento e run

São os registros do trainer da 008, sem mudança: `experiment.json`, `run.json`, `states.jsonl`,
`history.jsonl`, `gate-metrics.json` e checkpoints. Estados: `created`, `training`, `selected`,
`failed`, `evaluating`, `completed`. Uma run `failed` registra `reason` (por exemplo,
`non_finite`) e `in_progress_epoch`.

## `frozen-protocol.json` (R‑04)

O formato é o da 009, com três diferenças:
- `models: ["rnn_mc"]`;
- `reference_010`: `{decision_sha256, view_sha256, view_hash}`;
- `reference_011`: `{summary_sha256, summary_record_hash}`.

O estado do experimento passa de `draft` para `frozen` e depois para `evaluated`.

## `comparison-018.json` por experimento (R‑06)

```text
{schema_version, record_hash, created_at, experiment_id, recipe, length, protocol_hash,
 evaluation_id,
 reference_011: {summary_record_hash},
 reference_010: {experiment_id, comparison_record_hash},
 per_seed: {"42": {status, test_pr_auc, test_roc_auc,
                    rnn011_test_pr_auc, mc_minus_rnn011: number|null,
                    mc010_test_pr_auc, mc_minus_mc010: number|null}, ...}}
```

## `summary.json` da 018 (R‑07)

```text
{schema_version, record_hash, created_at, experiment_kind, learns_pr_auc: 0.99,
 recipes: {"lr3e-4": {
     learning_rate,
     runs: {L: {seed: {gate_pr_auc, learns, learning_epoch, state, reason, epochs,
                       max_epoch_drop}}},
     rnn011: {L: {seed: {gate_pr_auc, learns}}},
     l_star_mc, l_star_rnn, failures, non_finite,
     test: {L: per_seed of comparison-018.json},
     evidence: {L: {mc_learns, rnn_learns, test_higher_all_seeds, holds}}},
   "lr1e-4": {...}},
 reference_011: {summary_record_hash, l_star: {"lr3e-4": 4096, "lr1e-4": 4096}},
 reference_010: {summary_record_hash},
 conditions: {improves, worsens, no_improvement},
 outcome: "improves" | "no_improvement" | "worsens" | "mixed"}
```

**Regras**:
- "aprende": PR‑AUC de Validation no conjunto do gate ≥ 0,99; uma run falha nunca aprende; um
  modelo aprende num L com ≥ 2 de 3 seeds.
- `test_higher_all_seeds`: `mc_minus_rnn011 > 0` nas três seeds, sem `null`.
- `holds` (E(r, L)): `mc_learns and not rnn_learns and test_higher_all_seeds`.
- `improves`: `evidence["256"].holds` nas duas receitas.
- `worsens`: `l_star_mc < l_star_rnn` nas duas receitas (`null` é menor que qualquer L; dois
  `null` não são "menor").
- `no_improvement`: nenhum `holds` e `l_star_mc == l_star_rnn` nas duas receitas.
- `outcome`: `mixed` se `improves` e `worsens`; senão o único verdadeiro; senão `mixed`.
