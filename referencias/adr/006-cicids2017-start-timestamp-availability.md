# ADR-006: Availability of real CICIDS2017 flows by declared start timestamp

## Title

Admit the CICIDS2017 GeneratedLabelledFlows variant through a declared, verified
start-timestamp availability method (`cicids2017_start_timestamp_v1`), with a versioned
schema for the duplicated `Fwd Header Length` column and explicit per-file encoding and
trailing-blank-row handling.

## Status

Accepted

## Date

2026-09-12

## Context

The pipeline (feature 001) requires a proven, globally comparable availability order
before any real flow can enter a causal window, and its audit approved no method for real
data: `availability_kind=field` always ended `unverified`, and `verified_order` certified
only the constructed generator. The MachineLearningCSV variant the project initially named
has no timestamp, Flow ID or IP columns at all, so it cannot carry an availability signal.

The researcher obtained both public archives on 2026-09-12 (MachineLearningCSV.zip,
SHA-256 `c3f26274…7928`; GeneratedLabelledFlows.zip, SHA-256 `7bdbef28…a27a`, MD5 equal to
the one published alongside the download). Measured facts on the GeneratedLabelledFlows
bytes (`results/validation/cicids2017-generatedlabelledflows-diagnostics.json`):

- 85 columns per file: identity (`Flow ID`, IPs, ports, `Protocol`), `Timestamp`, 78
  features and `Label`; `Fwd Header Length` occurs twice (columns 40 and 61) and the two
  columns are equal in every one of the 2 830 743 data rows.
- `Timestamp` is a 12-hour clock without AM/PM (raw hours are only 1..12), at minute
  resolution in seven files and second resolution on Monday; no timezone in the bytes.
- Half-day files (Thursday/Friday) are sorted by start; full-day files (Monday–Wednesday)
  are interleaved row by row (60–76 % non-decreasing, tens of thousands of >1 h backward
  jumps), so physical order carries no availability information.
- Same-day files overlap by exactly one minute (13:00 Thursday; 13:00 and 15:30 Friday).
- The WebAttacks file is cp1252 (byte 0x96 in the web-attack labels) and ends with
  288 602 completely blank rows; the MachineLearningCSV copy of the same file re-encoded the
  separator as U+FFFD.

Alternatives considered:

- **Flow end (`start + Flow Duration`) as availability** — closer to "when the flow record
  became complete", but adds a second field whose unit and semantics would also need
  certification; rejected by the researcher in favour of the simpler, declared start.
- **Physical row position** — contradicted by the interleaving in the full-day files.
- **UTC or no timezone** — the files carry none; a fixed offset keeps the plausibility
  check readable (08:00–18:00 local) and avoids DST rules for a single week in one site.
- **Generic automatic renaming of duplicated headers** — forbidden by the dataset
  documentation because it hides exporter artefacts; a versioned registration is explicit.
- **Imputing or silently dropping blank rows / decoding with `errors="replace"`** —
  rejected: both alter what the bytes say.

## Decision

1. Availability of a real flow is its `Timestamp`, interpreted as the flow **start**, under
   declared and verified rules: fixed offset `-03:00` (ADT, Fredericton, July 2017 — an
   assumption, not a fact of the bytes), 12-hour rule "raw hours 1..7 gain 12 h; 8..12 stay",
   per-file declared formats and resolution, a plausible local range the audit checks for
   100 % of flows, exact ties forming indivisible simultaneity groups, and boundaries at
   file and capture day. The rank is `int(epoch_seconds(local_start))`.
2. `audit` implements a validator for `cicids2017_start_timestamp_v1` that parses every
   timestamp, checks the raw clock, one capture day per file equal to the inventory,
   resolution against the bytes, the plausible range, same-day file overlap bounded by the
   resolution, equality of registered duplicate columns and the declared trailing blank
   rows. Contradictions of the bytes are `rejected`; unsupported declarations are
   `unverified`. The synthetic method and this method never certify each other's sources.
3. Schema `cicids2017_numeric_v2` registers the duplicated `fwd header length` (first
   occurrence kept, second excluded, row equality verified); all other collisions remain
   errors; `v1` is unchanged. The U+FFFD web-attack labels of MachineLearningCSV are
   registered aliases (attack), never normalised away.
4. Inventories declare `encoding` per file (strict decoding) and `rows_blank_trailing`;
   blank rows are tolerated only after the last data row and are counted, never imputed.
5. MachineLearningCSV stays inventoriable and always `unverified` (`NO_AVAILABILITY_FIELD`).
6. Provenance records the observed arrival on the researcher's machine (`obtained_at`
   with offset), the declared channel and a `researcher_confirmed` flag that is reported,
   not enforced.

## Consequences

Positive:

- Every assumption is written down, hashed and checked against all flows; a wrong
  assumption surfaces as a documented verdict instead of a silent split.
- `create_split` needs no change: ranks, ties and blocks already behave as required.
- The real files are read without modification; the archives remain the reproduction root.

Negative:

- Minute resolution creates simultaneity groups of thousands of flows; their internal order
  (canonical by `flow_id`) carries no temporal information, so many 256-flow windows lie
  inside one or two groups. This is a property of the dataset, documented as a limitation
  of any sequence claim built on it.
- The start timestamp precedes the moment the flow's aggregated features existed; no
  "real-time" claim follows from these experiments (constitution X).
- **Amendment (2026-09-13, feature 003, ADR-007).** Inside a simultaneity group the
  canonical order is the flow_id hash, so a window ending at target `t` may include flows
  of the same minute that actually started after `t`, by up to 59 s. Causality therefore
  holds at the resolution of the minute, not of the flow. Measured on the admitted
  preparation: 57 % of Train windows and 75 % of Validation windows of 256 flows lie
  entirely inside one group; the median availability span of a window is 0 s and the 95th
  percentile is 60 s. Every sequence index now reports this span
  (`availability_span` in `sequence-<split>.json`), and any claim about "long-term"
  context must be read against it.
- The timezone and the "flow start" semantics remain declared assumptions supported by the
  exporter's public source, not proven by the CSV bytes.

Neutral:

- Split manifests gain `order_key`, `simultaneity_groups`, `largest_group`,
  `groups_at_cuts` and `same_day_boundaries`; manifests created before this ADR keep their
  stored hashes.
- Same-day boundary minutes fragment into short blocks that the sequence index excludes
  with the existing `short_block_after_split` reason.

## Compliance

- `uv run --locked pytest -q tests/unit/test_temporal_method.py tests/unit/test_temporal_admission.py tests/unit/test_source_schema.py tests/unit/test_acquisition.py tests/unit/test_temporal_split.py`
- `uv run --locked python -m ids_experiment audit --config configs/final/reference.json --report data/processed/cicids2017-audit.json` must report `declared` and `checked` and end `verified` only with all checks passed.
- `docs/datasets/cicids2017.md` separates measured facts from declared assumptions.
- Specification and contracts: `specs/002-cicids2017-temporal-admission/`.

## Notes

- Author: Matheus Burin (decisions) with implementation assistance
- Version: 1.1
- Changelog:
  - 1.0: Initial decision (feature 002).
  - 1.1: Amendment declaring the intra-minute causality limitation and the measured
    availability span of windows (feature 003, ADR-007). Decisions 1–6 unchanged.
