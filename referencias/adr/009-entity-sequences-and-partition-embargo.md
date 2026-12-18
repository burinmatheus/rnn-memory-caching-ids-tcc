# ADR-009: Entity-keyed sequences and partition embargo

## Title

Build windows from the L previous flows of the same destination host inside one capture
file, separate partitions by a discarded `gap` segment, keep a transform-only context store
that exposes Test feature rows only as unlabelled context, and compare constructions over
the common target set.

## Status

Accepted

## Date

2026-09-15

## Context

Feature 003 answered the project's question for windows in the global availability order:
Memory Caching did not change detection (MC256 − GRU256 inside the seed dispersion), reduced
variance and cost 6–11 % of throughput; the gate put 61 % of its weight on the most recent
segment. Two diagnostics motivated a new experiment, both obtained *after* the Test of 003
had been opened (constitution I: methodological changes after observing Test are a new
experiment with its own preparation, identifiers and pre-registration):

1. In the global order the 256 flows preceding a brute-force flow are mostly traffic of
   other hosts, so there is no distant cue for the mechanism to retrieve.
2. Validation segments are adjacent to Train segments (MR-202 of 003), which lets a long
   context learn temporal neighbourhood and explains the growing Validation/Test gap with L.

Feature 004 (`specs/004-entity-sequences/`) therefore changes *how sequences are built*
and *how partitions are separated*, and nothing about the model, gate, loss, optimiser,
seeds, hidden size, L = 256, segment size or epoch budget.

Alternatives considered and rejected (research R-01 … R-04):

- **`gap` as a fourth partition in the split index** — changes the index and `split_hash`
  of every existing preparation; `PARTITIONS` is a contract in dozens of places. Rejected:
  gap flows are simply absent from the split index and counted in a manifest section that
  only exists when the pattern declares gaps, so no-gap patterns reproduce the 003 bytes.
- **Embargo as a filter of the sequence index** — the assignment must be a property of
  the split, label-blind and auditable without building windows (MR-303). Rejected.
- **Excluding Test flows from the context** — leaves holes in Train windows that follow a
  Test segment while Test windows would see the most recent flows; the construction would
  differ across partitions and confound the comparison between constructions. Rejected.
- **Completing Test context at evaluation time** — the Train index would change after
  evaluation, breaking determinism and `sequence_index_hash`. Rejected.
- **`history = block` for the entity construction** — Validation and Test blocks are one
  300 s segment; complete windows of 256 per destination would survive almost only for DoS
  victims. Rejected (kept as the 003 rule, `global` + `block`).
- **Entity key column in `split-index.sqlite`** — would change the hash of every
  preparation (FR-301). Rejected: the key lives in `context/index.sqlite`.
- **Grouping by source host as the main result** — the CICIDS2017 attacker is one external
  IP; a source-keyed context is almost all attack and would measure an identity shortcut.
  Kept only as a development ablation that never freezes, evaluates or compares on Test.
- **Padding/masking incomplete windows** — changes the model and the MC caches. Rejected;
  incomplete targets are discarded and their loss reported as coverage.

## Decision

- `split.pattern` accepts the `gap` position (blocked strategy only). Gap flows are never a
  target of any partition and are absent from `split-index.sqlite`; the manifest gains an
  `embargo` section (`gap_segments`, `gap_flows`, per origin block) and
  `segments_per_partition.gap` only when the pattern contains `gap`. Because the pattern is
  applied cyclically inside each file, a pattern with gaps must not leave a Train segment
  adjacent to Validation/Test, including between its last and first positions; the reference
  pattern is `[train ×5, gap, validation, gap, test, gap]` (nominal 50/10/10, 30 % discarded).
  A no-gap pattern reproduces the feature 003 manifest and hash (golden test).
- `sequence.key ∈ {global, destination_host, source_host}` and
  `sequence.history ∈ {block, file}` are optional with the 003 defaults (`global`, `block`).
  `history = block` exists only for `global`; `source_host` requires
  `experiment_kind = development` and `freeze` refuses it (`INVALID_PROTOCOL`).
- With `history = file` the preparation writes a **context store** `context/`:
  `features.npy` (float32, transform-only with the Train-fitted preprocessor, all flows of
  every origin block in admitted order), `index.sqlite` (position, origin block, rank,
  partition ∈ {train, validation, test, gap}, position inside the partition, salted entity
  keys), `labels.npy` (0/1 for train/validation/gap, **−1 for Test permanently**; read only by
  `sequence-report`) and `keys.json` (function, salt, width, fields — never a value).
- The entity key is `sha256("ids-experiment-entity-v1:" + value.strip())[:32]`. It is
  pseudonymisation with a public salt, not anonymisation; its purpose is that no clear-text
  IP reaches any artifact, record, tracking payload or log (constitution XVII). The key
  never enters the feature vector, the preprocessing, the class weight or the selection
  (MR-304); it only decides which previous flows form a window.
- `entity_history_v1`: for each (origin block, key value) list in admitted order, a flow of
  the target partition at list index `j` is eligible iff `j ≥ L − 1`; its window is the L
  positions ending at the target; the stride is applied per key over eligible targets;
  Validation and Test use stride 1. Windows never cross file, capture or day; with
  `history = file` they cross partition segments and gaps **only as unlabelled context** —
  the target's partition decides where the window is used. Coverage per family and the
  availability span are reported beside the index hash, never inside it.
- **Test feature rows as context.** Under constitution 1.1.0 (principle I) the transform-only
  feature rows of Test flows may serve as unlabelled causal context of non-Test targets when
  (a) the construction requires the continuous history of the same entity/file, (b) the
  transform was fitted on Train only, (c) no Test target, label or statistic is read or
  recorded, and (d) the condition is declared in the spec, the plan, the frozen protocol and
  the results, with an automated test that Test labels do not influence the index, the
  training, the class weight or the selection. This feature meets all four: the store keeps
  −1 for Test labels, `test/labels.npy` and `test/families.npy` are written only by an
  authorized `materialize_test`, `freeze` copies `sequence`, `split.embargo` and `coverage`
  into `frozen-protocol.json`, and `tests/integration/test_label_independence.py` proves
  MR-302 (i) and (ii) on cloned preparations with flipped gap/Test and Validation labels.
- Every evaluation persists `predictions.npy` (one logit per Test window, index order) and
  its sealed descriptor, so `compare-constructions` can intersect the targets of two
  constructions by `flow_id` and recompute the metrics on the common set without reopening
  Test; every later read of Test labels (comparison between constructions, `sequence-report
  --split test`, inspection) goes through `require_test_opened` and is logged with its
  purpose in `test-access.jsonl` (MR-307).
- Families `dos_slow` (slowloris, slowhttptest) and `dos_fast` (hulk, goldeneye) are appended
  to the registry; `dos` stays so older `families.json` decode by position. The
  pre-registered groups are `sequential_structure_expected = {brute_force, bot, dos_slow,
  portscan}` and `controls_no_structure_expected = {ddos, dos_fast, web_attack}`.

## Consequences

- The embargo isolates **targets**, not context: with `history = file` a Validation/Test
  window contains Train flows of the same host and vice versa. No label is read, but
  GRU_glob256 − GRU1 under embargo still partly reflects context overlap between
  partitions; `sequence-report` reports the share of context per partition of origin
  (including the `test` share of Train/Validation windows, condition (d)) and the analysis
  discusses it.
- Train differs between constructions (coverage, stride per key, class weight, windows per
  epoch); `compare-constructions` reports `train_sets` beside the differences as a declared
  confound (MR-306).
- The 004 preparation redistributes the same days of 003 in cycles of ten segments; the
  overlap between 003 and 004 partitions is measured label-blind from the two split indexes
  and declared, because the 003 Test aggregates were known when this feature was designed.
- The inherited intra-minute limitation of the admitted availability method (ADR-006)
  remains: ties inside one minute keep file order and carry no temporal information.
- Disk: about 780 MB more per real preparation (`context/features.npy`); the Colab
  preparation already lives in `/content/scratch`.

## Compliance

- Constitution I (amendment 1.1.0), II, III, IV, XI, XV, XVII; spec FR-301 … FR-312,
  MR-301 … MR-307; tests `test_temporal_split.py` (golden), `test_entity_keys.py`,
  `test_context_store.py`, `test_entity_sequences.py`, `test_entity_protocol.py`,
  `test_label_independence.py`, `test_scientific_integrity.py`.

## Notes

- `global` + `block` is the feature 003 index, byte for byte; the 003 results stay as the
  historical negative control with the "no embargo" caveat declared in the analysis.
- Entity-keyed sequences are a NIDS domain decision of this project, not a mechanism of the
  reference Memory Caching paper (see `docs/methodology/memory-caching-adaptation.md`).
