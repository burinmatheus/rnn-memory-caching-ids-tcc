# ADR-007: Blocked temporal split and revised reference protocol

## Title

Replace the global 70/15/15 chronological cut by a blocked temporal split inside each
capture file, and revise the reference protocol before any Test access (train stride,
context grid, PR-AUC selection with a Validation-chosen threshold, family diagnostics,
state-key gate v2, delayed-copy probe).

## Status

Accepted

## Date

2026-09-13

## Context

The review of 2026-09-13 measured, on the admitted preparation of the real CICIDS2017
source, that the global chronological split of feature 001 assigns attack families by
partition: Train held brute force, DoS, Heartbleed, web attacks and part of Infiltration;
Validation held 2 352 positives in 428 253 flows, almost all Bot; Test, inferred from the
public attack schedule without reading it, held only PortScan and DDoS. The paired
comparison would therefore measure generalization to unseen families, not the effect of
Memory Caching, and model selection would be driven by a family absent from Train.

Any strictly past-to-future split on this dataset has the same property, because each
attack is a single burst on one day; a per-file 70/15/15 leaves most afternoons without
attacks. The review also measured that 57 % of Train windows and 75 % of Validation
windows lie inside one minute-resolution simultaneity group, that the F1@0.5 selection
picked a degenerate predictor on the synthetic probe, that the v1 gate keys built from
input means of noise were uniform by construction, and that the probe itself left both
models at chance.

Alternatives considered:

- **Per-file chronological split** — same family separation; rejected.
- **Stratified random split** — violates causal sequences; rejected.
- **Guard gap between segments** — would leave flows outside every partition; rejected
  in favour of declaring adjacency as a limitation.
- **Keeping F1@0.5 selection** — demonstrably fragile; rejected.
- **Replacing gate v1 silently** — would remove the ablation; rejected in favour of a
  versioned v2 with v1 kept.

## Decision

1. `split.strategy = blocked_temporal_segments_v1`: within each file and capture day,
   contiguous segments of `segment_seconds` (reference: 300 s) follow a fixed pattern
   (reference: `[train, train, train, train, train, validation, test]`) from the file's
   first rank. The partition is a function of the rank alone, so simultaneity groups are
   never divided; windows still never cross file, day or partition. The global split
   remains available as an optional secondary experiment.
2. `sequence.train_stride = 8` for Train only; Validation and Test keep stride 1.
3. A context grid with the same architecture: L = 1, 16 and 256 (`reference-L1.json`,
   `reference-L16.json`, `reference.json`).
4. Selection by PR-AUC on Validation; the F1-optimal probability threshold of the selected
   epoch is recorded on the run, copied into the frozen protocol and verified against the
   checkpoint at evaluation. Test reports metrics at the reference threshold 0.5, at the
   Validation threshold, plus PR-AUC and ROC-AUC.
5. Family codes per flow are persisted beside the binary target; evaluation and
   comparison report recall per family and FPR per capture file as diagnostics only.
6. `gru_mc_state_key_gate_v2` becomes the reference gate; `v1` stays as ablation.
7. `delayed_copy_v1` replaces `delayed_bit_v1` as the development probe, graded over
   L = 32, 64, 128, 256.
8. The intra-minute causality limitation is declared: a window may include flows started
   up to 59 s after its target; causality holds at minute resolution.

## Consequences

Positive:

- Every family with a burst longer than 35 minutes can appear in all partitions; the
  comparison isolates the mechanism under one split and one selection rule.
- The operating point is fixed before Test from Validation only; threshold-free scores
  remove the dependence on 0.5.
- The per-epoch cost drops by about eight times for Train while every Validation and
  Test flow is still classified.

Negative:

- Train no longer strictly precedes Validation and Test globally; segments of different
  partitions are adjacent in time, which is a declared limitation on temporal
  autocorrelation.
- Results of the previous global-split preparation are not comparable with the revised
  protocol and remain development evidence only.

Neutral:

- Split manifests of the new strategy carry null cuts and populated segment statistics.
- Older evaluation records without ranking or family fields are still comparable; the
  comparison reports null with a reason for them.

## Compliance

- `uv run --locked pytest -q tests/unit/test_temporal_split.py tests/unit/test_training_policy.py tests/unit/test_metrics_core.py tests/unit/test_gru_memory_caching.py tests/unit/test_synthetic.py tests/integration/test_blocked_protocol.py tests/integration/test_evaluation.py`
- `configs/final/reference.json` declares the blocked split, `train_stride`, `pr_auc`
  selection and gate v2; `frozen-protocol.json` must carry `validation_threshold` per run.
- Specification and contracts: `specs/003-reference-protocol-revision/`.

## Notes

- Author: Matheus Burin (decisions) with implementation assistance
- Version: 1.0
- Changelog:
  - 1.0: Initial decision (feature 003).
