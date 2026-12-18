# Data Model — Feature 017

## `results/probe017/stateprobe017-L<L>/<run_id>/scores.npy`

float64 `[W, 2]`, com W = 2 × 4 096 janelas de Validation em ordem de janela e as colunas `final` e
`segment_0`: a probabilidade de positivo dada pela sonda.

## `results/probe017/stateprobe017-L<L>/<run_id>/probe.json` (selado)

```text
{schema_version, record_hash, kind: "state_probe", experiment_id, length, model, seed,
 run_id_013, run_state_013, run_record_hash_013, checkpoint: {path, sha256, epoch},
 probe_identity_hash, windows: {train, validation}, positions: {final: L - 1, segment_0: 63},
 scores_sha256,
 reproduction: {recorded_pr_auc, model_pr_auc, abs_difference, tolerance: 1e-4,
                status: "reproduced" | "not_reproduced"},
 probes: {final|segment_0: {mean, scale, coefficients, intercept, iterations, converged,
                            pr_auc, roc_auc}},
 settings: {C: 1.0, solver: "lbfgs", max_iter: 2000, tol: 1e-6},
 commit, environment, created_at}
```

## `results/probe017/summary.json` (selado)

```text
{schema_version, record_hash, threshold: 0.01, bootstrap: {resamples: 2000, seed: 17017,
 unit: "pair", interval: [0.025, 0.975]},
 runs: {L: {seed: {gru|gru_mc: {status, model_pr_auc, probe_final, probe_segment_0}}}},
 delta: {L: {seed: {final: {value, low, high, sub, inv} | null,
                    segment_0: {value, low, high} | null}}},
 outcome: {L: "H-SUB" | "H-INV" | "H-EQ"}, counts: {L: {sub, inv, neither}},
 reference_007, reference_013, created_at}
```
