# ADR-011: Admission of the corrected CSE-CIC-IDS2018 (DistriNet "improved")

## Title

Admit the DistriNet-corrected CSE-CIC-IDS2018 release instead of the official AWS CSVs,
add a microsecond-resolution temporal method for it, treat `Attempted` as an attack of the
same family, map its labels to the existing family registry without reordering codes, and
acquire the archive from the Colab runtime with a versioned hash.

## Status

Accepted

## Date

2026-09-18

## Context

Feature 004 (ADR-009) established the entity-keyed grid with partition embargo on
CICIDS2017. That dataset carries a single external attacker IP and offers little support for
`bot`/`infiltration`, so an entity-keyed replication needs a second dataset. CSE-CIC-IDS2018
is the natural next real source, but two admission problems block it directly:

1. The **official** distribution
   (`s3://cse-cic-ids2018/Processed Traffic Data for ML Algorithms/`) drops `Src IP`/`Dst IP`
   from most days' CSVs. Without an IP there is no entity key (FR-406), so the official CSVs
   cannot feed `sequence.key = destination_host`.
2. CICIDS2017's admitted method (ADR-006) parses a 12 h clock without AM/PM under a declared
   `-03:00` timezone and ranks flows in whole seconds — the intra-minute tie limitation
   documented there. A second real dataset is an opportunity to test the temporal admission
   protocol against a source with a materially different clock.

Liu, Engelen, Lynar, Essam and Joosen, "Error Prevalence in NIDS Datasets: A Case Study on
CIC-IDS-2017 and CSE-CIC-IDS-2018" (IEEE Conference on Communications and Network Security,
CNS 2022), re-extracted CSE-CIC-IDS2018 from the original pcaps with a corrected
CICFlowMeter fork (mutual-FIN/RST and ICMP flow termination, bulk and TCP segmentation
offset fixes) and re-labelled it by time window × IP × filter, publishing the corrected
release as `CSECICIDS2018_improved.zip` at
`https://intrusion-detection.distrinet-research.be/CNS2022/Datasets/`. It keeps `Src
IP`/`Dst IP`, reports `Timestamp` in UTC with microsecond resolution, and adds an explicit
`Attempted Category` column that the official release has no equivalent of.

Alternatives considered and rejected (research R-01 … R-06):

- **Official AWS CSVs** — no IP column on most days; rejected outright (no entity key).
- **Re-extracting the pcaps ourselves** — ≈500 GB of raw pcap, far outside this project's
  storage and compute budget, and it would not be independently reproducible by a third
  party without the same pcaps. Rejected.
- **The same group's corrected CICIDS2017** — does not resolve the `bot`/`infiltration`
  support problem this feature exists to address. Rejected.
- **Reusing `cicids2017_numeric_v2` with column aliases** — would mix two schema identities
  and hide the new/renamed columns (`Attempted Category`, TCP retransmission counters) behind
  a schema that predates them. Rejected in favour of a dedicated
  `cicids2018_improved_v1` schema.
- **New family codes for the `infiltration` sub-labels** (`infiltration_c2`,
  `infiltration_dropbox`, ...) — would reorder or lengthen `FAMILY_CODES`, breaking the
  positional decoding older `families.npy` arrays rely on. Rejected: the finer breakdown is
  available through `attempted.npy` plus the original label in the admission report, not
  through the family registry.
- **Treating `Attempted` as benign or dropping it** — the labelling notebook documents it as
  an attack that did not complete (RST teardown or no payload), not as normal traffic;
  dropping it would silently shrink the attack class. Kept as an attack of the same family
  by default (Clarifications Q1), with recall reported both with and without it so its
  effect is visible rather than assumed.
- **Mounting the Drive as the source of the extracted CSVs** — FUSE has no fsync and is slow
  for tens of thousands of small reads; ADR-008 already forbids memmaps/SQLite on the Drive
  for the same reason. Rejected: the archive and the extracted CSVs live on the runtime's
  local disk; only the verified zip and the tar of a finished preparation are persisted to
  Drive.

## Decision

- **Source and schema.** `source.kind = cicids2018_improved` (single variant,
  `DistriNet_CNS2022_improved`) with a mandatory `source.label_map`. A new schema
  `cicids2018_improved_v1` is header-driven: identity columns are `flow id`, `src ip`, `src
  port`, `dst ip`, `dst port`, `timestamp`, `label` and `attempted category` (an auxiliary
  label column, never a feature); every other declared header column is a feature candidate.
  A header that does not match the pinned exporter header refuses admission with
  `INVALID_SCHEMA` rather than silently accepting a drifted export.
- **Temporal method: microseconds, not seconds.** A second real method,
  `cicids2018_utc_start_timestamp_v1`, parses `Timestamp` as a 24 h UTC clock
  (`hour_rule = null`, no AM/PM ambiguity, no declared offset to reason about) and ranks
  flows by `availability_rank_micro = seconds_since_epoch * 10**6 + microsecond`, computed in
  integers. Because the exporter's own resolution is one microsecond, this ends the
  intra-minute tie limitation ADR-006 documents for CICIDS2017 **for this dataset only**; the
  2017 method and its ties are untouched. `split.json` records `rank_unit_seconds` only when
  it differs from 1, so every 2017 preparation stays byte-identical (proven by golden tests
  at each layer that changed: split, sequences, protocol, reconstruction identity).
- **`Attempted` = an attack of the same family, reported both ways.** `encode_attempted`
  persists an int8 array per partition (`attempted.npy`, beside `families.npy`): −1 where the
  dataset has no such column (2017, or benign flows), 0–6 for the DistriNet `Attempted
  Category` on rows whose label ends in ` - attempted`. The evaluator adds
  `recall_by_family_excluding_attempted` and `attempted_fraction_by_family` to `metrics.json`
  wherever the array is available, and `compare` aggregates both across seeds; a schema
  without the array reports the same fields as `null` with an explicit
  `attempted_not_available_for_this_schema` reason instead of omitting them silently.
- **Families mapped onto the existing registry, codes never reordered.** `ATTACKS` gains the
  DistriNet label vocabulary (lower-cased, each with an ` - attempted` variant); `FAMILIES`
  maps `infiltration - nmap portscan` to `portscan` and every other `infiltration - *` to
  `infiltration`, `botnet ares` to `bot`, `ftp-bruteforce`/`ssh-bruteforce` to `brute_force`,
  `dos slowloris` to `dos_slow`, `dos hulk`/`dos goldeneye` to `dos_fast`, `ddos-*` to `ddos`,
  `web attack - *` to `web_attack`. `FAMILY_CODES` is unchanged, so `families.npy` from
  feature 004 keeps decoding correctly. `family_groups(schema)` is schema-aware:
  `cicids2018_improved_v1` adds `infiltration` to `sequential_structure_expected` (it has
  real duration and structure on the corrected source), every other schema keeps the
  feature 004 grouping.
- **Acquisition from the Colab runtime, with a versioned hash.** A CLI `acquire` command
  reads `source.download_url` and the archive's expected SHA-256/size from the versioned
  inventory, downloads with HTTP `Range` resumption to the runtime's local disk, verifies the
  hash **before** extracting, and extracts with the existing safe extractor (`extract_zip`:
  no symlinks, no path escape, no overwrite). The archive's SHA-256 is measured on the first
  download (the server does not publish one) and pinned in `source-inventory.json`; every
  later download must reproduce it. `download_archive`/`persist_archive` never accept a URL
  carrying a credential. Feature 002 forbade commands that downloaded data because
  acquisition there was a manual researcher act outside the pipeline's scope; here the
  acquisition is explicit, its URL and resulting hash are versioned, and the original bytes
  are never mutated — that earlier prohibition was scoped to feature 002, not constitutional.
- **Citation terms.** Every versioned artifact that names the dataset (inventory preset,
  `dataset/README.md`, this ADR) cites both the original CSE-CIC-IDS2018 (Canadian Institute
  for Cybersecurity / Communications Security Establishment) and the correcting paper: Liu,
  Engelen, Lynar, Essam, Joosen, "Error Prevalence in NIDS Datasets: A Case Study on
  CIC-IDS-2017 and CSE-CIC-IDS-2018", IEEE CNS 2022, plus the labelling code repository
  (`GintsEngelen/CNS2022_Code`) and exporter fork (`GintsEngelen/CICFlowMeter`) the
  correction depends on.

## Consequences

- Two temporal methods now coexist in `data/temporal.py`; `_field_flow_metadata` dispatches
  on the preparation's declared `method_id`, and every module that changed to support the
  second method (`split`, `sequences`, `preparation`, `protocol`, `identity`, `evaluator`,
  `compare`) carries a golden test proving its 2017 output is byte-identical to before this
  feature (constitution II, XI, XV; R-13 in `tasks.md`).
- `metrics.json`, `comparison.json` and `frozen-protocol.json` grow new, always-additive
  fields (`attempted_available`, `recall_by_family_excluding_attempted`,
  `attempted_fraction_by_family`, `label_map_hash`, `attempted_policy`, `inventory_hash`,
  `rank_unit_seconds`) that are `null` for every 2017 record instead of changing its existing
  shape.
- The corrected archive (≈10.4 GB) and its extracted CSVs never enter git; only the
  researcher-declared provenance (`source-inventory.json`, `temporal-evidence.json`,
  `label-map.json`), a pseudonymised, stratified CSV sample
  (`tests/fixtures/data/cicids2018_improved_sample.csv`, produced by
  `scripts/export_fixture_sample.py`, every `Src IP`/`Dst IP` replaced by `entity_key(value)`
  before the write and the write refused if any cell still matches an IPv4/IPv6 pattern) and
  the results are committed.
- `freeze` now requires every seed of the profile to have a selected run (previously it
  accepted whichever subset existed); a protocol frozen on fewer than the pre-registered five
  seeds would silently narrow the grid feature 005 pre-registers.

## Compliance

- Constitution I, II, III, IV, XI, XV, XVII; spec FR-401 … FR-413, Required Verification;
  research R-01 … R-13. Tests: `test_configuration.py`, `test_source_schema.py`,
  `test_temporal_method.py`, `test_temporal_split.py`, `test_inventory_builder.py`,
  `test_acquisition.py`, `test_temporal_admission.py`, `test_source_cli.py`,
  `test_record_reconstruction_identity.py`, `test_test_protocol.py`,
  `test_evaluator_diagnostics.py`, `test_comparison.py`, `test_fixture_factories.py`, and the
  golden assertions inside each (2017 preparations, split manifests, sequence indexes and
  reconstruction identities stay byte-identical).

## Notes

- The schema version stays `v1` because no preparation of this dataset existed before this
  feature; if the first real session's header or timestamp format differs from what is
  declared here (T450), the schema and evidence are corrected before any training, not
  versioned to `v2`.
- Entity-keyed sequences and the partition embargo themselves are unchanged by this ADR — see
  ADR-009; this ADR only concerns what it takes to admit a second real source into that grid.
