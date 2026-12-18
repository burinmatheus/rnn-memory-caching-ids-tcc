# CSE-CIC-IDS2018 (corrected): origin, correction, schema and admission

See [ADR-011](../adr/011-csecicids2018-improved-admission.md) for the full decision record
and the alternatives it rejects. This document is the researcher-facing reference: origin,
citation terms, what is committed versus what stays out of git, and the facts the admission
protocol measures.

## Origin and correction

The original **CSE-CIC-IDS2018** is a joint release of the Communications Security
Establishment and the Canadian Institute for Cybersecurity, University of New Brunswick
([official page](https://www.unb.ca/cic/datasets/ids-2018.html)). Its official distribution
(`s3://cse-cic-ids2018/Processed Traffic Data for ML Algorithms/`) drops `Src IP`/`Dst IP`
from most days, which leaves no entity key for `sequence.key = destination_host` (FR-406) —
this project does **not** use that distribution.

This project instead admits the **DistriNet-corrected** release:

> Lisa Liu, Gints Engelen, Timothy Lynar, Daryl Essam, Wouter Joosen, "Error Prevalence in
> NIDS Datasets: A Case Study on CIC-IDS-2017 and CSE-CIC-IDS-2018", IEEE Conference on
> Communications and Network Security (CNS), 2022.

The paper's page: `https://intrusion-detection.distrinet-research.be/CNS2022/`. Labelling
code: `GintsEngelen/CNS2022_Code`
(`Labelling/CICIDS2018_labelling_fixed_CICFlowMeter.ipynb`). Exporter fork:
`GintsEngelen/CICFlowMeter`. The correction re-extracts the original pcaps with a corrected
CICFlowMeter (mutual-FIN/RST and ICMP flow termination, bulk statistics, TCP segmentation
offset), re-labels by time window × IP × filter, and reports `Timestamp` in UTC with
microsecond resolution. It keeps `Src IP`/`Dst IP`, which the official CSVs mostly lack, and
adds an explicit `Attempted Category` column.

Archive: `https://intrusion-detection.distrinet-research.be/CNS2022/Datasets/CSECICIDS2018_improved.zip`
(variant `DistriNet_CNS2022_improved`). Measured by HTTP header at spec time (2026-09-18):
`Content-Length 10 426 851 729` bytes, `Last-Modified 2023-04-03 14:53:27 GMT`,
`Accept-Ranges: bytes` (resumable). **SHA-256
`7f7b6f8065a88527bcb6e1579f088e1d0480a49903c5fd7e4e907ab238344f6e`**, measured on the
first real `acquire` session (T450, 2026-09-20, `10 426 851 729` bytes) and pinned in
`data/raw/CSECICIDS2018-improved/source-inventory.json`; the archive itself is never
committed. The ten CSVs total 63 195 145 flows (36.0 GB extracted).

Timestamps are UTC, but each file is named by the capture site's **local** day (Ottawa,
EST = UTC-05:00 for the whole collection): captures start 12:16–12:47 UTC and the 2 March
capture runs to 00:39 UTC on 3 March. `temporal-evidence.json` declares
`capture_site_offset: "-05:00"` so `audit`/`prepare` judge the capture day on the site
clock; the availability rank stays UTC microseconds.

**Known release artifact.** `csv/Friday-23-02-2018.csv` files a contiguous block of 2609
`BENIGN` flows (data rows 5970021–5972629) timestamped 21 Feb 12:33:55 – 22 Feb 12:21:47
UTC. None duplicates a flow of the 21 or 22 February files, but 1273 of them fall inside the
21 February file's own window, which would make two boundaries cover the same wall-clock
interval — the one thing the blocked embargo split forbids. The inventory declares them in
`excluded_rows` with the measured range, count and reason; `audit` re-reads the bytes and
refuses any exclusion covering a row that matches its file's capture day, so nothing
admissible can be dropped quietly. Admitted flows: 63 192 536 of 63 195 145 measured
(0.0041 % excluded, all `BENIGN`).

Ten expected capture files, one per weekday of the collection, each named
`<Weekday>-DD-MM-2018.csv`: `Wednesday-14-02-2018`, `Thursday-15-02-2018`,
`Friday-16-02-2018`, `Tuesday-20-02-2018`, `Wednesday-21-02-2018`, `Thursday-22-02-2018`,
`Friday-23-02-2018`, `Wednesday-28-02-2018`, `Thursday-01-03-2018`, `Friday-02-03-2018`.

## Known errors and relabelling the correction documents

Cited here for context only; none of the following is derived by this project — it is
carried over from the correcting paper's own labelling notebook:

- **DoS Slowhttptest does not exist** in the corrected release; the traffic the original
  release labelled that way is relabelled `FTP-BruteForce - Attempted` in the correction.
- **Heartbleed does not exist** in the corrected release.
- `Infiltration` is split into three sub-labels on the corrected source:
  `Infiltration - NMAP Portscan`, `Infiltration - Dropbox Download`,
  `Infiltration - Communication Victim Attacker`. Only `NMAP Portscan` maps to the
  `portscan` family here (FR-404); the other two map to `infiltration`.
- `Botnet Ares` teardown-by-RST rows are labelled `Botnet Ares - Attempted` (Attempted
  Category 2); no-payload rows are Attempted Category 0.

## What is admitted, what is committed

- **Admitted, never committed**: the archive (`.zip`) and every extracted CSV under
  `data/raw/CSECICIDS2018-improved/csv/` — both covered by `.gitignore`. Preparations
  (`data/processed/cicids2018-*`) are likewise local/Drive-only.
- **Committed**: `data/raw/CSECICIDS2018-improved/source-inventory.json` (measured hashes,
  row counts, `duplicate_flow_rows`, provenance), `temporal-evidence.json` (declared clock,
  format, resolution), `label-map.json` (every label, its family, `attempted`, the
  `attempted_policy`, the schema's `family_groups`), this document, ADR-011, the three final
  configs (`configs/final/cicids2018-*.json`) and the two development configs
  (`configs/development/cicids2018-*.json`), and a pseudonymised, stratified sample of real
  rows at `tests/fixtures/data/cicids2018_improved_sample.csv` (produced once, from the
  Colab runtime, by `scripts/export_fixture_sample.py`: every `Src IP`/`Dst IP` replaced by
  `entity_key(value)`, `Flow ID` dropped outright because it bakes both IPs into one string,
  and the write refused if any remaining cell still matches an IPv4/IPv6 pattern).
- Every other test in this repository runs against the fully synthetic fixture in
  `tests/fixtures/cicids2018.py`, which never touches a real byte.

## Schema `cicids2018_improved_v1`

Header-driven, pinned to the exporter's own column order (`FlowFeature.java` of the fork).
Identity columns (never features): `flow id`, `src ip`, `src port`, `dst ip`, `dst port`,
`timestamp`, `label`, and the auxiliary label column `attempted category`. Every other
declared header column is a feature candidate. A header that differs from the pinned one
refuses admission with `INVALID_SCHEMA` — deliberately, since the fork's `master` branch has
since added `Fwd/Bwd/Total TCP Retrans. Count` and `Total Connection Flow Time`, which the
2023-04 archive this project targets may or may not carry; the first real `inventory`/
`audit` session confirms which, and the schema is corrected before any preparation exists
(T450).

## Labels, families and the `Attempted` policy

`label-map.json` is the single source of truth: every observed label, its family, whether it
is an `- Attempted` variant, and the schema's family groups. Labels absent from it fail
admission with `INVALID_LABEL` rather than being silently ignored.

Family mapping (FR-404), same registry as feature 004 — no family code is reordered or
reused, so `families.npy` written by earlier preparations keeps decoding by position:

| DistriNet label(s) | Family |
| --- | --- |
| `Infiltration - NMAP Portscan` | `portscan` |
| `Infiltration - Dropbox Download`, `Infiltration - Communication Victim Attacker` | `infiltration` |
| `Botnet Ares` | `bot` |
| `FTP-BruteForce`, `SSH-Bruteforce` | `brute_force` |
| `DoS Slowloris` | `dos_slow` |
| `DoS Hulk`, `DoS GoldenEye` | `dos_fast` |
| `DDOS-LOIC-HTTP`, `DDOS-LOIC-UDP`, `DDOS-HOIC` | `ddos` |
| `Web Attack - *` | `web_attack` |

Every label above also has an `- Attempted` variant with the same family. Pre-registered
groups (`family_groups("cicids2018_improved_v1")`): `sequential_structure_expected` adds
`infiltration` to the feature 004 set (`brute_force`, `bot`, `dos_slow`, `portscan`) because
it has real duration and structure on the corrected source; `controls_no_structure_expected`
(`ddos`, `dos_fast`, `web_attack`) and `other` (`heartbleed`, `attack`) are unchanged. Every
other schema (2017 included) keeps the feature 004 grouping.

**`Attempted` = an attack of the same family** (Clarifications, 2026-09-18, option A): a
flow labelled `<attack> - Attempted` counts as an attack in the binary target; its DistriNet
`Attempted Category` (0–6) is persisted per flow (`attempted.npy`, int8, −1 where not
applicable) purely for diagnostics. `metrics.json` and `compare` report recall both with and
without `Attempted` flows (`recall_by_family_excluding_attempted`,
`attempted_fraction_by_family`) wherever the array exists; a schema without it (2017) reports
those same fields as `null` with an explicit reason instead of omitting them.

## Temporal method: `cicids2018_utc_start_timestamp_v1`

24 h UTC clock, no AM/PM ambiguity (`hour_rule = null`), rank in whole microseconds
(`availability_rank_micro = seconds_since_epoch * 10**6 + microsecond`, integer arithmetic).
This ends the intra-minute tie limitation the CICIDS2017 method has (ADR-006) — for this
dataset only; the 2017 method is untouched. Expected timestamp format
`%Y-%m-%d %H:%M:%S.%f` (with `%Y-%m-%d %H:%M:%S` as a second accepted format for rows whose
microsecond is exactly zero) — confirmed against the real bytes at the first admission
session (T450), since the corrected exporter's exact textual format is not otherwise public.

## Acquisition

`uv run --locked python -m ids_experiment acquire --config <profile> --destination <dir>`
downloads the archive from `source.download_url` with HTTP `Range` resumption, verifies its
SHA-256 against the versioned inventory **before** extracting, and extracts with the
project's existing safe ZIP extractor. No credential is ever accepted in the URL. See
`contracts/cli.md` in `specs/005-cicids2018-admission-grid/` for the full command contract
and ADR-011 for why this acquisition step is explicit and versioned rather than a manual,
undocumented download.
