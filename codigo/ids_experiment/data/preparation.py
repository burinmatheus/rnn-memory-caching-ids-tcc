"""Admit and partition first; fit only Train; defer all transformed Test arrays."""

import json
import os
import shutil
import sqlite3
import sys
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np

from ids_experiment.config import sequence_options
from ids_experiment.data.acquisition import SourceError, flow_id, iter_csv
from ids_experiment.data.audit import audit, relative_artifact, source_context
from ids_experiment.data.bulk import default_workers, parallel_map
from ids_experiment.data.context import write_context_store
from ids_experiment.data.inventory import excluded_row_mask, excluded_row_ranges
from ids_experiment.data.preprocessing import Preprocessor
from ids_experiment.data.schema import (
    ATTEMPTED_COLUMN,
    auxiliary_label_columns,
    encode_attempted,
    encode_families,
    encode_labels,
    family_registry,
    feature_names,
    numeric_features,
)
from ids_experiment.data.split import create_split, iter_partition, load_split, open_index
from ids_experiment.data.temporal import (
    METHOD_ID as START_TIMESTAMP_METHOD,
)
from ids_experiment.data.temporal import (
    METHOD_VERSION as START_TIMESTAMP_VERSION,
)
from ids_experiment.data.temporal import (
    UTC_START_TIMESTAMP_METHOD,
    availability_rank,
    availability_rank_micro,
    capture_day,
    capture_site_clock,
    parse_local_start,
    parse_utc_start,
    units_per_second,
)
from ids_experiment.experiments.records import (
    file_hash,
    hash_files,
    hash_json,
    read_json,
    write_json,
)


def _flow_metadata(data, inventory, *, phase=None, workers=1):
    evidence_path = Path(data["source"]["temporal_evidence"])
    evidence = read_json(evidence_path)
    if hash_json({k: v for k, v in evidence.items() if k != "evidence_hash"}) != evidence.get(
        "evidence_hash"
    ):
        raise SourceError("Temporal evidence changed after admission")
    if evidence["availability_kind"] == "field":
        yield from _field_flow_metadata(data, inventory, evidence, workers=workers)
        if phase is not None:
            phase.mark("flow_metadata")
        return
    if evidence["availability_kind"] != "verified_order":
        raise SourceError("Unknown availability evidence kind")
    manifest_path = relative_artifact(evidence_path.parent, evidence["order_evidence_ref"])
    if file_hash(manifest_path) != evidence["order_evidence_hash"]:
        raise SourceError("Temporal manifest changed after admission")
    manifest = read_json(manifest_path)
    order_path = relative_artifact(manifest_path.parent, manifest["order_path"])
    with TemporaryDirectory(prefix="ids-availability-") as temporary:
        with sqlite3.connect(Path(temporary) / "ranks.sqlite") as ranks:
            ranks.execute("CREATE TABLE ranks(id TEXT PRIMARY KEY, rank INTEGER)")
            with order_path.open(encoding="utf-8") as stream:

                def pairs():
                    for line in stream:
                        row = json.loads(line)
                        yield row["flow_id"], row["availability_rank"]

                ranks.executemany("INSERT INTO ranks VALUES (?,?)", pairs())
            names = [item["path"] for item in inventory["selected_files"]]
            subset = "source_selection" in inventory
            with source_context(data["source"]["root"], names, allow_extra_files=subset) as (
                base,
                _,
            ):
                for record in inventory["selected_files"]:
                    path = relative_artifact(base, record["path"])
                    # Rows the admission declared and proved excludable never become flows.
                    ranges = excluded_row_ranges(record)
                    for chunk in iter_csv(
                        path,
                        chunk_rows=data["preprocessing"]["chunk_rows"],
                        encoding=record["encoding"],
                        schema=data["preprocessing"]["schema"],
                    ):
                        if ranges:
                            chunk = chunk[~excluded_row_mask(chunk.index, ranges)]
                        # Metadata only: no statistics, feature conversion, or class counts.
                        for original in chunk.index:
                            identity = flow_id(record["sha256"], int(original))
                            rank = ranks.execute(
                                "SELECT rank FROM ranks WHERE id=?", (identity,)
                            ).fetchone()
                            if rank is None:
                                raise SourceError("Admitted order no longer covers a source row")
                            capture = (
                                str(chunk.at[original, "capture_id"])
                                if "capture_id" in chunk
                                else record["capture_id"]
                            )
                            boundary = (
                                str(chunk.at[original, record["boundary_id"]])
                                if record["boundary_id"] in chunk
                                else record["boundary_id"]
                            )
                            yield {
                                "flow_id": identity,
                                "source_hash": record["sha256"],
                                "original_row": int(original),
                                "capture_id": capture,
                                "boundary_id": boundary,
                                "availability_rank": rank[0],
                            }
                    if file_hash(path) != record["sha256"]:
                        raise SourceError("Source changed while constructing temporal identities")
            if file_hash(order_path) != manifest["order_sha256"]:
                raise SourceError("Admitted order changed during split construction")


def _field_flow_metadata(data, inventory, evidence, *, workers=1):
    """Ranks for the admitted start-timestamp method, from the same functions the audit ran.

    Metadata only: timestamps are parsed, never exported; no statistics, no labels. Each
    source file is parsed by its own worker (`_file_ranks`); the records are then yielded
    here in inventory order, exactly as the serial loop produced them.
    """
    _rank_method(evidence)  # refuse an unadmitted method before any file is read
    schema = data["preprocessing"]["schema"]
    names = [item["path"] for item in inventory["selected_files"]]
    subset = "source_selection" in inventory
    with source_context(data["source"]["root"], names, allow_extra_files=subset) as (base, _):
        tasks = [
            {
                "record": record,
                "path": str(relative_artifact(base, record["path"])),
                "evidence": evidence,
                "schema": schema,
                "chunk_rows": data["preprocessing"]["chunk_rows"],
            }
            for record in inventory["selected_files"]
        ]
        results = parallel_map(_file_ranks, tasks, workers)
        for index, (record, (originals, ranks)) in enumerate(
            zip(inventory["selected_files"], results, strict=True), start=1
        ):
            print(
                f"flow metadata: {index}/{len(tasks)} {record['path']} {len(originals):,} flows",
                file=sys.stderr,
                flush=True,
            )
            source = record["sha256"]
            for original, rank in zip(originals.tolist(), ranks.tolist(), strict=True):
                yield {
                    "flow_id": flow_id(source, original),
                    "source_hash": source,
                    "original_row": original,
                    "capture_id": record["capture_id"],
                    "boundary_id": record["boundary_id"],
                    "availability_rank": rank,
                }


def _rank_method(evidence):
    """`(parse, rank_of)` of the admitted start-timestamp method."""
    method = evidence.get("method_id")
    if evidence.get("method_version") != START_TIMESTAMP_VERSION or method not in (
        START_TIMESTAMP_METHOD,
        UTC_START_TIMESTAMP_METHOD,
    ):
        raise SourceError("Preparation requires an admitted start-timestamp method")
    if method == UTC_START_TIMESTAMP_METHOD:
        # Feature 005: 24-hour UTC clock with microseconds; ranks in microseconds.
        def parse(raw, formats):
            return parse_utc_start(raw, formats)

        return parse, availability_rank_micro
    offset, rule = evidence["timezone"], evidence["hour_rule"]

    def parse(raw, formats):
        return parse_local_start(raw, formats, rule)

    def rank_of(local):
        return availability_rank(local, offset)

    return parse, rank_of


def _file_ranks(task):
    """Original rows and availability ranks of one source file (a worker process).

    Returns two int64 arrays instead of one record per flow: the parent derives the flow
    ids itself, so only 16 bytes per flow cross the process boundary.
    """
    record, path, evidence = task["record"], Path(task["path"]), task["evidence"]
    parse, rank_of = _rank_method(evidence)
    site_clock = capture_site_clock(evidence)
    formats = evidence["timestamp_formats"][record["path"]]
    # Rows the admission declared and proved excludable never become flows.
    ranges = excluded_row_ranges(record)
    originals, ranks = [], []
    for chunk in iter_csv(
        path,
        chunk_rows=task["chunk_rows"],
        encoding=record["encoding"],
        schema=task["schema"],
        columns=("timestamp",),
    ):
        if ranges:
            chunk = chunk[~excluded_row_mask(chunk.index, ranges)]
        # Per chunk: microsecond timestamps rarely repeat, and a cache for the whole file
        # grew to one entry per flow (~1 GB per worker on a CSE-CIC-IDS2018 day).
        # Only a timestamp that passed the capture-day check is ever cached.
        cache = {}
        for raw in chunk["timestamp"]:
            rank = cache.get(raw)
            if rank is None:
                local = parse(raw, formats)
                if capture_day(site_clock(local)) != record["capture_id"]:
                    raise SourceError("A flow contradicts its file's admitted capture day")
                rank = rank_of(local)
                cache[raw] = rank
            ranks.append(rank)
        originals.append(np.asarray(chunk.index, dtype=np.int64))
    if file_hash(path) != record["sha256"]:
        raise SourceError("Source changed while constructing temporal identities")
    originals = np.concatenate(originals) if originals else np.empty(0, dtype=np.int64)
    return originals, np.array(ranks, dtype=np.int64)


class _Phases:
    """Seconds spent in each phase, printed to stderr when the preparation ends.

    Never written inside the prepared directory: `artifacts` hashes every file there and
    `preparation_hash` covers the whole manifest, so a timing would make the identity of a
    preparation depend on how fast the machine was that day.
    """

    def __init__(self, output=None):
        self.started = perf_counter()
        self.marks = {}
        self.disk = {}
        self.output = None if output is None else Path(output)

    def _gigabytes(self):
        """Bytes the preparation occupies so far, and what is left on its filesystem.

        Estimating this from flow counts was wrong by tens of gigabytes twice (2026-09-23 and
        2026-09-26, both ending in SQLite "database or disk is full"), so every phase now
        reports what it actually consumed: even a run that dies leaves the numbers behind.
        """
        if self.output is None or not self.output.exists():
            return None
        used = sum(f.stat().st_size for f in self.output.rglob("*") if f.is_file())
        free = shutil.disk_usage(self.output).free
        return {"used_gb": round(used / (1 << 30), 1), "free_gb": round(free / (1 << 30), 1)}

    def mark(self, name):
        # Accumulated, not assigned: `_flow_metadata` is consumed twice (the split and the
        # context store), and both stretches belong to the same phase.
        now = perf_counter()
        elapsed = now - self.started
        self.marks[name] = round(self.marks.get(name, 0.0) + elapsed, 1)
        self.started = now
        measured = self._gigabytes()
        if measured is not None:
            self.disk[name] = measured
        # As it happens, not only at the end: a run that takes hours (or dies) must show
        # where it is and where the time went.
        print(f"phase {name}: {elapsed:.1f} s, disk {measured}", file=sys.stderr, flush=True)

    def report(self):
        print(f"phase seconds: {json.dumps(self.marks)}", file=sys.stderr)
        print(f"phase disk GB: {json.dumps(self.disk)}", file=sys.stderr)


RAW_BUFFERS = ".raw"


def _array(path, shape, dtype):
    path = Path(path)
    if path.exists():
        raise FileExistsError(path)
    return np.lib.format.open_memmap(path, mode="w+", dtype=dtype, shape=shape)


def _flush(array, path):
    array.flush()
    with Path(path).open("rb") as stream:
        os.fsync(stream.fileno())


def _collect_training_arrays(
    data,
    inventory,
    split,
    output,
    temporary,
    input_names,
    *,
    splits=("train", "validation"),
    workers=1,
):
    """Write labels/identities/blocks and return raw (unfit-transformed) float64 features.

    `splits` is `("train", "validation")` for `prepare()`, or `("test",)` for the separate,
    protocol-authorized materialization at evaluation time; either way, no fit happens here.
    The arrays are created here and filled by one worker per source file (`_collect_file`).
    """
    raw = {}
    labels = {}
    families = {}
    attempted = {}
    schema = data["preprocessing"]["schema"]
    # Feature 005: schemas with an `Attempted Category` column persist it beside the family
    # codes (diagnostic only, never a feature, never read by training or selection).
    with_attempted = ATTEMPTED_COLUMN in auxiliary_label_columns(schema)
    written = dict.fromkeys(splits, 0)
    for name in written:
        root = output / name
        root.mkdir(exist_ok=True)  # "test" already holds recipe.json from prepare().
        raw[name] = _array(
            temporary / f"{name}-raw.npy", (split["counts"][name], len(input_names)), np.float64
        )
        labels[name] = _array(root / "labels.npy", (split["counts"][name],), np.int8)
        # Diagnostic family codes travel beside the binary target; they are never features.
        families[name] = _array(root / "families.npy", (split["counts"][name],), np.int8)
        if with_attempted:
            attempted[name] = _array(root / "attempted.npy", (split["counts"][name],), np.int8)
        write_json(
            root / "families.json",
            {"schema_version": 1, "split": name, "codes": family_registry()},
        )
        identities = _array(root / "flow_ids.npy", (split["counts"][name],), "S64")
        for item in iter_partition(output, name):
            identities[item["position"]] = item["flow_id"]
        _flush(identities, root / "flow_ids.npy")
        del identities
        write_json(
            root / "blocks.json",
            {
                "schema_version": 1,
                "split": name,
                "flow_ids_hash": split["partition_hashes"][name],
                "blocks": split["blocks"][name],
            },
        )
    arrays = {f"raw/{name}": temporary / f"{name}-raw.npy" for name in written}
    for name in written:
        arrays[f"labels/{name}"] = output / name / "labels.npy"
        arrays[f"families/{name}"] = output / name / "families.npy"
        if with_attempted:
            arrays[f"attempted/{name}"] = output / name / "attempted.npy"
    names = [item["path"] for item in inventory["selected_files"]]
    subset = "source_selection" in inventory
    with source_context(data["source"]["root"], names, allow_extra_files=subset) as (base, _):
        tasks = [
            {
                "record": record,
                "path": str(relative_artifact(base, record["path"])),
                "output": str(output),
                "arrays": {key: str(path) for key, path in arrays.items()},
                "splits": tuple(written),
                "schema": schema,
                "input_names": input_names,
                "chunk_rows": data["preprocessing"]["chunk_rows"],
            }
            for record in inventory["selected_files"]
        ]
        results = parallel_map(_collect_file, tasks, workers)
        for index, (record, counted) in enumerate(
            zip(inventory["selected_files"], results, strict=True), start=1
        ):
            for name in written:
                written[name] += counted[name]
            print(
                f"collect {'/'.join(splits)}: {index}/{len(tasks)} {record['path']} "
                f"{sum(counted.values()):,} flows",
                file=sys.stderr,
                flush=True,
            )
    for name in written:
        if written[name] != split["counts"][name]:
            raise SourceError("Prepared rows do not cover their fixed partition")
        _flush(raw[name], temporary / f"{name}-raw.npy")
        _flush(labels[name], output / name / "labels.npy")
        _flush(families[name], output / name / "families.npy")
        if with_attempted:
            _flush(attempted[name], output / name / "attempted.npy")
    return raw


def _collect_file(task):
    """Fill the partition arrays with one source file's flows (a worker process).

    Each flow's position in its partition comes from the split index, so files write
    disjoint rows of the same memory-mapped arrays and the result does not depend on which
    file finishes first. Runs in-process for a single worker.
    """
    record, path, schema = task["record"], Path(task["path"]), task["schema"]
    input_names, splits = task["input_names"], task["splits"]
    arrays = {key: np.load(value, mmap_mode="r+") for key, value in task["arrays"].items()}
    with_attempted = any(key.startswith("attempted/") for key in arrays)
    written = dict.fromkeys(splits, 0)
    placeholders = ",".join("?" * len(splits))
    with open_index(task["output"]) as connection:
        for chunk in iter_csv(
            path, chunk_rows=task["chunk_rows"], encoding=record["encoding"], schema=schema
        ):
            if feature_names(list(chunk.columns), schema=schema) != input_names:
                raise SourceError("Source feature order changed after admission")
            start, end = int(chunk.index[0]), int(chunk.index[-1]) + 1
            rows = connection.execute(
                "SELECT split,position,original_row FROM flows WHERE source_hash=? "
                f"AND original_row>=? AND original_row<? AND split IN ({placeholders})",
                (record["sha256"], start, end, *splits),
            ).fetchall()
            for name in splits:
                selected = [row for row in rows if row["split"] == name]
                if not selected:
                    continue
                positions = np.array([row["position"] for row in selected], dtype=np.int64)
                subset = chunk.loc[[row["original_row"] for row in selected]]
                values, _ = numeric_features(subset, input_names)
                arrays[f"raw/{name}"][positions] = values
                arrays[f"labels/{name}"][positions] = encode_labels(subset["label"], schema=schema)
                arrays[f"families/{name}"][positions] = encode_families(
                    subset["label"], schema=schema
                )
                if with_attempted:
                    arrays[f"attempted/{name}"][positions] = encode_attempted(
                        subset["label"], subset[ATTEMPTED_COLUMN], schema=schema
                    )
                written[name] += len(selected)
    if file_hash(path) != record["sha256"]:
        raise SourceError("Source changed while preparing " + "/".join(splits))
    for array in arrays.values():
        array.flush()
    return written


def _default_workers(inventory):
    return default_workers(record.get("size_bytes") for record in inventory["selected_files"])


def _write_features(state, raw, name, output, chunk_rows, input_names):
    path = output / name / "features.npy"
    transformed = _array(path, (raw.shape[0], len(state.feature_names)), np.float32)
    for start in range(0, raw.shape[0], chunk_rows):
        end = start + chunk_rows
        transformed[start:end] = state.transform(raw[start:end], input_names)
    _flush(transformed, path)
    del transformed


class _Resume:
    """Phase-level restart of an interrupted preparation, gated on artifact hashes.

    Building the ten-day CSE-CIC-IDS2018 takes hours on a runtime that can vanish at any
    moment, and nothing reaches Drive until the tar at the very end: a disconnect at hour
    five used to cost all five hours. Each finished phase records the SHA-256 of every file
    it produced, so a restart re-verifies those bytes and skips only the phases that are
    provably intact -- a file truncated by the disconnect fails its hash and its phase runs
    again. The state file is bound to the inputs (inventory, evidence, configuration) and is
    deleted before `artifacts` is computed, so `preparation_hash` is the same value a
    single-session build would have produced.
    """

    STATE = ".phase-state.json"

    def __init__(self, output, key, mirror=None, write_mirror=True):
        self.output = Path(output)
        self.path = self.output / self.STATE
        self.key = key
        self.phases = {}
        # Persistent storage (Drive) that outlives the runtime. The phase state on the
        # runtime disk only survives a lost *kernel*; a reclaimed VM takes it with it, which
        # cost four attempts at the ten-day preparation. Mirroring each finished phase costs
        # about the bytes the final tar costs anyway -- every file is copied exactly once,
        # because phases add files and never rewrite them.
        self.mirror = None if mirror is None else Path(mirror)
        # Restoring from persistent storage is a one-off read that can save hours; mirroring
        # *into* it writes every artifact through the same slow mount while the preparation
        # is running, which tripled a 7.8 h build (2026-09-27). They are separate decisions.
        self.write_mirror = write_mirror

    def restore(self):
        """Bring a mirrored partial preparation back to a fresh runtime, if there is one."""
        if self.mirror is None or not (self.mirror / self.STATE).is_file():
            return False
        state = read_json(self.mirror / self.STATE)
        if state.get("inputs_key") != self.key:
            return False
        # Only the files of phases the state actually claims. A run interrupted *while*
        # mirroring leaves the artifacts of the unfinished phase behind (the state file is
        # copied last, so it never claims them): reading those back would cost the transfer
        # of tens of gigabytes that the hash check is going to reject anyway.
        claimed = [self.STATE]
        for phase in state["phases"].values():
            claimed.extend(phase["artifacts"])
        self.output.mkdir(parents=True, exist_ok=True)
        for name in claimed:
            source = self.mirror / name
            if source.is_file():
                target = self.output / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
        return True

    def _mirror_files(self, names):
        if self.mirror is None or not self.write_mirror:
            return
        # `.raw` is excluded: tens of gigabytes of float64 scratch that only the preprocessor
        # and the features consume, and both finish inside the same phase window.
        for name in [n for n in names if not n.startswith(f"{RAW_BUFFERS}/")] + [self.STATE]:
            source = self.output / name
            if source.is_file():
                target = self.mirror / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)

    def adopt(self):
        """Load the state of a partial output, or refuse a directory we cannot account for."""
        if not self.path.is_file():
            raise FileExistsError(self.output)
        state = read_json(self.path)
        if state.get("schema_version") != 1 or state.get("inputs_key") != self.key:
            raise SourceError(
                "The partial preparation in this directory was built from different inputs; "
                "remove it before preparing again"
            )
        self.phases = state["phases"]
        return self

    def completed(self, phase):
        recorded = self.phases.get(phase)
        if recorded is None:
            return False
        paths = [self.output / name for name in recorded["artifacts"]]
        if not all(path.is_file() for path in paths):
            return False
        measured = hash_files(paths)
        return all(
            digest == recorded["artifacts"][name]
            for name, digest in zip(recorded["artifacts"], measured, strict=True)
        )

    def record(self, phase, names, result=None):
        paths = [self.output / name for name in names]
        self.phases[phase] = {
            "artifacts": dict(zip(names, hash_files(paths), strict=True)),
            "result": result,
        }
        write_json(
            self.path,
            {"schema_version": 1, "inputs_key": self.key, "phases": self.phases},
            overwrite=self.path.exists(),
        )
        self._mirror_files(list(self.phases[phase]["artifacts"]))

    def result(self, phase):
        return self.phases[phase]["result"]

    def clear(self, *phases):
        """Drop phases whose inputs are about to be rebuilt, and their files with them."""
        for phase in phases:
            for name in self.phases.pop(phase, {}).get("artifacts", {}):
                path = self.output / name
                if path.is_file():
                    path.unlink()

    def discard(self):
        if self.path.is_file():
            self.path.unlink()


def _admitted(config, data, report_path):
    """A verified admission, either produced now or reused from a report of the same bytes.

    Re-auditing inside `prepare` reads and re-proves the whole source a second time -- three
    hours on the ten-day CSE-CIC-IDS2018 for a verdict the session already has. Reusing one
    is only sound if the report provably describes *these* files, so every source file is
    re-hashed against the inventory the report was issued for; `prepare` then checks the
    inventory and evidence hashes against the report exactly as it does for a fresh audit.
    """
    if report_path is None:
        return audit(config)
    report = read_json(report_path)
    if report.get("schema_version") != 1 or report.get("status") not in (
        "verified",
        "verified_partial",
    ):
        raise SourceError("A reused admission must be a verified audit report")
    inventory = read_json(data["source"]["inventory"])
    label_map = data["source"].get("label_map")
    if label_map and report.get("label_map_hash") != read_json(label_map).get("label_map_hash"):
        raise SourceError("The label map changed after the reused admission")
    expected = {item["path"]: item["sha256"] for item in inventory["selected_files"]}
    names = list(expected)
    with source_context(
        data["source"]["root"], names, allow_extra_files="source_selection" in inventory
    ) as (base, _):
        measured = hash_files([relative_artifact(base, name) for name in names])
    for name, digest in zip(names, measured, strict=True):
        if digest != expected[name]:
            raise SourceError("A source file changed after the reused admission")
    return report


def prepare(config, output, *, admission=None, checkpoint_to=None, resume_from=None, workers=None):
    data = config.to_dict()
    output = Path(output)
    if workers is not None and (type(workers) is not int or workers < 1):
        raise SourceError("The number of preparation workers must be a positive integer")
    phase = _Phases(output)
    admission = _admitted(config, data, admission)
    phase.mark("admission")
    # A development subset (`source.selected_files`) is admitted as `verified_partial` and
    # may be prepared for measurements and smokes; a final preparation needs the full source.
    partial = admission["status"] == "verified_partial" and data["experiment_kind"] == "development"
    if admission["status"] != "verified" and not partial:
        raise SourceError("Preparation requires independently verified source availability")
    inventory = read_json(data["source"]["inventory"])
    if (
        hash_json({k: v for k, v in inventory.items() if k != "inventory_hash"})
        != admission["inventory_hash"]
    ):
        raise SourceError("Inventory changed after admission")
    evidence = read_json(data["source"]["temporal_evidence"])
    if (
        hash_json({k: v for k, v in evidence.items() if k != "evidence_hash"})
        != admission["evidence_hash"]
    ):
        raise SourceError("Temporal evidence changed after admission")
    if partial:
        selected = set(admission["selected_files"])
        inventory = {
            **inventory,
            "selected_files": [f for f in inventory["selected_files"] if f["path"] in selected],
            "source_selection": {"kind": "development_subset", "files": sorted(selected)},
        }
    units = 1 if evidence.get("availability_kind") != "field" else units_per_second(evidence)
    # A runtime choice, never part of the configuration (whose hash binds these inputs):
    # the preparation is the same bytes for any value.
    if workers is None:
        workers = _default_workers(inventory)
    print(f"prepare: {workers} worker process(es)", file=sys.stderr, flush=True)
    # A partial output is only ever adopted when it was built from these same inputs.
    resume = _Resume(
        output,
        key=hash_json(
            {
                "inventory_hash": inventory["inventory_hash"],
                "evidence_hash": admission["evidence_hash"],
                "source_config": data,
            }
        ),
        mirror=checkpoint_to or resume_from,
        write_mirror=checkpoint_to is not None,
    )
    if not output.exists():
        resume.restore()
    if output.exists():
        resume.adopt()
    else:
        output.mkdir(parents=True, exist_ok=False)
    for name, record in (
        ("inventory.json", inventory),
        ("admission.json", admission),
        ("source-config.json", data),
    ):
        write_json(output / name, record, overwrite=(output / name).exists())
    input_names = feature_names(
        inventory["selected_files"][0]["schema"], schema=data["preprocessing"]["schema"]
    )
    raw_dir = output / RAW_BUFFERS
    if resume.completed("split"):
        split = load_split(output)
    else:
        resume.clear("split", "collect_arrays", "preprocessor", "features", "context")
        shutil.rmtree(raw_dir, ignore_errors=True)
        split = create_split(
            _flow_metadata(data, inventory, phase=phase, workers=workers),
            output,
            strategy=data["split"]["strategy"],
            fractions=data["split"].get("fractions") or (0.7, 0.15, 0.15),
            segment_seconds=data["split"].get("segment_seconds"),
            pattern=data["split"].get("pattern"),
            inventory_hash=inventory["inventory_hash"],
            evidence_hash=admission["evidence_hash"],
            units_per_second=units,
        )
        resume.record("split", ["split.json", "split-index.sqlite"])
    phase.mark("split")
    partition_files = [
        f"{part}/{name}"
        for part in ("train", "validation")
        # `attempted.npy` only exists for a schema that declares the Attempted column, so a
        # phase records what it actually wrote and clears whatever is there before rebuilding.
        for name in (
            "labels.npy",
            "families.npy",
            "attempted.npy",
            "flow_ids.npy",
            "blocks.json",
            "families.json",
        )
    ]
    if resume.completed("features"):
        # The float64 buffers only feed the preprocessor and the features; once those exist
        # and hash correctly they are never needed again, so a restart never rebuilds them.
        raw = {}
        shutil.rmtree(raw_dir, ignore_errors=True)
    elif resume.completed("collect_arrays"):
        raw = {
            name: np.load(raw_dir / f"{name}-raw.npy", mmap_mode="r")
            for name in ("train", "validation")
        }
    else:
        resume.clear("collect_arrays", "preprocessor", "features", "context")
        shutil.rmtree(raw_dir, ignore_errors=True)
        for name in partition_files:
            (output / name).unlink(missing_ok=True)
        raw_dir.mkdir(parents=True)
        raw = _collect_training_arrays(
            data, inventory, split, output, raw_dir, input_names, workers=workers
        )
        resume.record(
            "collect_arrays",
            [f"{RAW_BUFFERS}/{name}-raw.npy" for name in ("train", "validation")]
            + [name for name in partition_files if (output / name).is_file()],
        )
    phase.mark("collect_arrays")
    if resume.completed("preprocessor"):
        state = Preprocessor.load(output)
    else:
        resume.clear("preprocessor", "features", "context")
        state = Preprocessor.fit(
            raw["train"],
            input_names,
            train_flow_ids_hash=split["partition_hashes"]["train"],
            chunk_rows=data["preprocessing"]["chunk_rows"],
        )
        state.save(output)
        resume.record("preprocessor", ["preprocessor.json", "preprocessor.npz"])
    if not resume.completed("features"):
        resume.clear("features", "context")
        for name in ("train", "validation"):
            (output / name / "features.npy").unlink(missing_ok=True)
            _write_features(
                state, raw[name], name, output, data["preprocessing"]["chunk_rows"], input_names
            )
        resume.record("features", ["train/features.npy", "validation/features.npy"])
    raw.clear()
    shutil.rmtree(raw_dir, ignore_errors=True)
    phase.mark("preprocess_and_features")
    context_store = {"available": False}
    if sequence_options(data["sequence"])["history"] == "file":
        # Feature 004: transform-only features of every admitted flow (Test rows included,
        # labels of Test never) so entity histories can cross partition segments as context.
        if resume.completed("context"):
            context_store = resume.result("context")
        else:
            resume.clear("context")
            shutil.rmtree(output / "context", ignore_errors=True)
            context_store = write_context_store(
                output,
                flow_records=_flow_metadata(data, inventory, phase=phase, workers=workers),
                data=data,
                inventory=inventory,
                state=state,
                input_names=input_names,
                workers=workers,
            )
            resume.record(
                "context",
                [
                    f"context/{name}"
                    for name in ("features.npy", "labels.npy", "index.sqlite", "keys.json")
                ],
                result=context_store,
            )
    recipe = {
        "schema_version": 1,
        "split": "test",
        "materialized": False,
        "source_config_ref": "../source-config.json",
        "inventory_ref": "../inventory.json",
        "split_ref": "../split.json",
        "index_ref": "../split-index.sqlite",
        "preprocessing_ref": "../preprocessor.json",
        "split_hash": split["split_hash"],
        "flow_ids_hash": split["partition_hashes"]["test"],
        "preprocessing_hash": state.state_hash,
        "access_rule": "frozen_protocol_authorized_evaluation_only",
    }
    write_json(output / "test/recipe.json", recipe)
    phase.mark("context_store")
    # The restart bookkeeping never becomes part of the preparation's identity.
    resume.discard()
    files = [path for path in sorted(output.rglob("*")) if path.is_file()]
    artifacts = dict(
        zip((path.relative_to(output).as_posix() for path in files), hash_files(files), strict=True)
    )
    prepared = {
        "schema_version": 1,
        "preparation_id": uuid.uuid4().hex,
        "experiment_kind": data["experiment_kind"],
        "inventory_hash": inventory["inventory_hash"],
        "split_hash": split["split_hash"],
        "preprocessing_hash": state.state_hash,
        "feature_names": state.feature_names,
        "counts": split["counts"],
        "context_store": context_store,
        "artifacts": artifacts,
    }
    # Feature 005 fields appear only when they apply, so every 2017 manifest keeps its shape.
    if admission.get("label_map_hash"):
        prepared["label_map_hash"] = admission["label_map_hash"]
        prepared["attempted_policy"] = admission["attempted_policy"]
    if units != 1:
        prepared["rank_unit_seconds"] = 1 / units
    if partial:
        prepared["source_selection"] = inventory["source_selection"]
    prepared["preparation_hash"] = hash_json(prepared)
    write_json(output / "prepared.json", prepared)
    verify_prepared(output)
    phase.mark("artifacts_and_verify")
    phase.report()
    return prepared


def verify_prepared(root):
    root = Path(root)
    try:
        record = read_json(root / "prepared.json")
        if (
            record.get("schema_version") != 1
            or hash_json({key: value for key, value in record.items() if key != "preparation_hash"})
            != record["preparation_hash"]
        ):
            raise SourceError("Prepared manifest hash mismatch")
        expected = record["artifacts"]
        paths = [relative_artifact(root, relative) for relative in expected]
        for relative, measured in zip(expected, hash_files(paths), strict=True):
            if measured != expected[relative]:
                raise SourceError("Prepared artifact hash mismatch")
        split = load_split(root)
        state = Preprocessor.load(root)
        if (
            split["split_hash"] != record["split_hash"]
            or state.state_hash != record["preprocessing_hash"]
        ):
            raise SourceError("Prepared components disagree")
        return record
    except (ValueError, OSError, KeyError, TypeError) as exc:
        if isinstance(exc, SourceError):
            raise
        raise SourceError("Prepared artifacts cannot be verified") from exc


def materialize_test(prepared_root):
    """Transform-only Test materialization, authorized solely by a caller past US-007's gate.

    Idempotent: a prior successful call already wrote immutable arrays, reused as-is.
    Never fits; recomputes and cross-checks every hash the frozen recipe pinned before
    touching a single Test byte.
    """
    prepared_root = Path(prepared_root)
    # Test is "materialized" once its labels exist: `labels.npy` (and `families.npy`) are
    # written only here, while `features.npy` also serves the `history = block` loader.
    if (prepared_root / "test/labels.npy").exists():
        return
    prepared = verify_prepared(prepared_root)
    recipe = read_json(prepared_root / "test/recipe.json")
    if (
        recipe.get("schema_version") != 1
        or recipe.get("split") != "test"
        or recipe.get("access_rule") != "frozen_protocol_authorized_evaluation_only"
    ):
        raise SourceError("Test recipe does not authorize materialization")
    data = read_json(prepared_root / "source-config.json")
    inventory = read_json(prepared_root / "inventory.json")
    split = load_split(prepared_root)
    if split["split_hash"] != recipe["split_hash"] or (
        split["partition_hashes"]["test"] != recipe["flow_ids_hash"]
    ):
        raise SourceError("Split changed since preparation; Test materialization refused")
    state = Preprocessor.load(prepared_root)
    if state.state_hash != recipe["preprocessing_hash"]:
        raise SourceError("Preprocessing state changed since preparation")
    input_names = feature_names(
        inventory["selected_files"][0]["schema"], schema=data["preprocessing"]["schema"]
    )
    with TemporaryDirectory(prefix="ids-raw-test-", dir=prepared_root) as temporary:
        raw = _collect_training_arrays(
            data,
            inventory,
            split,
            prepared_root,
            Path(temporary),
            input_names,
            splits=("test",),
            workers=_default_workers(inventory),
        )
        _write_features(
            state,
            raw["test"],
            "test",
            prepared_root,
            data["preprocessing"]["chunk_rows"],
            input_names,
        )
    return prepared
