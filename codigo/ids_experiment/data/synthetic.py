"""Constructed probes with a known distant dependency. They certify no real traffic source.

Two variants exist (configuration `source.variant`):

- ``delayed_bit_v1``: one window per block; the target bit sits in ``x0`` of the first flow
  and is the label of the last flow, every other label is an independent coin (feature 001).
- ``delayed_copy_v1``: long blocks in which ``x0`` is a stream of ``+-2`` bits and every flow
  ``t >= D`` is labelled by the bit ``D = L - 1`` positions earlier, so every flow is a target
  and a block of ``n`` flows yields ``n - L + 1`` windows (feature 003). Flows before ``D``
  are labelled benign and never become window targets.
- ``entity_interleaved_v1``: ``K`` entities interleaved round-robin inside each block; every
  entity carries its own ``+-2`` bit stream in ``x0`` and flow ``t`` of entity ``e`` is
  labelled by the bit ``D = L - 1`` flows earlier *of the same entity* (feature 004). The
  cue sits ``K * D`` rows back in the global order (outside a window of ``L``) but exactly at
  the first position of the entity-keyed window. Synthetic ``destination ip`` / ``source ip``
  columns (``10.0.0.<e>`` / ``10.1.0.<e>``) identify the entity and are never features.
"""

import csv
import hashlib
import math
import os
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from ids_experiment.config import ConfigurationError, ExperimentConfig
from ids_experiment.data.acquisition import flow_id
from ids_experiment.data.schema import normalize_headers
from ids_experiment.experiments.records import canonical_json, file_hash, hash_json, write_json

METHOD_ID = "synthetic_delayed_bit_v1"
METHOD_VERSION = "1"
METHODS = {
    "delayed_bit_v1": "synthetic_delayed_bit_v1",
    "delayed_copy_v1": "synthetic_delayed_copy_v1",
    "entity_interleaved_v1": "synthetic_entity_interleaved_v1",
}
METHOD_IDS = frozenset(METHODS.values())
COPY_AMPLITUDE = 2.0
ENTITY_VARIANT = "entity_interleaved_v1"


def has_entity_columns(config):
    data = config.to_dict() if isinstance(config, ExperimentConfig) else config
    return data["source"]["variant"] == ENTITY_VARIANT


def method_id(config):
    data = config.to_dict() if isinstance(config, ExperimentConfig) else config
    return METHODS[data["source"]["variant"]]


def generation_parameters(config):
    data = config.to_dict() if isinstance(config, ExperimentConfig) else config
    if data["experiment_kind"] != "development" or data["source"]["kind"] != "synthetic":
        raise ConfigurationError("Synthetic generation is restricted to development")
    params = {
        "generation_seed": data["source"]["generation_seed"],
        "num_blocks": data["source"]["num_blocks"],
        "num_features": data["source"]["num_features"],
        "sequence_length": data["sequence"]["length"],
        "split_fractions": data["split"].get("fractions"),
    }
    if data["source"]["variant"] == "delayed_copy_v1":
        # Declared explicitly so a regenerated inventory can only match the same task.
        params.update(
            {
                "variant": "delayed_copy_v1",
                "block_length": data["source"]["block_length"],
                "delay": data["sequence"]["length"] - 1,
                "amplitude": COPY_AMPLITUDE,
            }
        )
    elif data["source"]["variant"] == ENTITY_VARIANT:
        params.update(
            {
                "variant": ENTITY_VARIANT,
                "block_length": data["source"]["block_length"],
                "num_entities": data["source"]["num_entities"],
                "shortcut_by_source": data["source"].get("shortcut_by_source", False),
                "delay": data["sequence"]["length"] - 1,
                "amplitude": COPY_AMPLITUDE,
            }
        )
    return params


def iter_blocks(config):
    params = generation_parameters(config)
    if params.get("variant") == "delayed_copy_v1":
        yield from _iter_copy_blocks(params)
        return
    if params.get("variant") == ENTITY_VARIANT:
        yield from _iter_entity_blocks(params)
        return
    length, blocks, features = (
        params[key] for key in ("sequence_length", "num_blocks", "num_features")
    )
    if params["split_fractions"] is None:
        raise ConfigurationError("delayed_bit_v1 balances its targets per global split fraction")
    cuts = [math.floor(blocks * length * sum(params["split_fractions"][:i])) for i in (1, 2)]
    bounds = [0, *cuts, blocks * length]
    children = np.random.SeedSequence(params["generation_seed"]).spawn(3)
    generators = [np.random.default_rng(child) for child in children]
    targets = {}
    for partition in range(3):
        whole = [
            i
            for i in range(blocks)
            if i * length >= bounds[partition] and (i + 1) * length <= bounds[partition + 1]
        ]
        if len(whole) < 2:
            raise ConfigurationError(
                "The synthetic protocol needs two complete blocks per partition"
            )
        labels = (np.arange(len(whole)) % 2).astype(np.int8)
        generators[partition].shuffle(labels)
        targets.update(zip(whole, labels.tolist(), strict=True))
    for index in range(blocks):
        endpoint = (index + 1) * length - 1
        partition = 0 if endpoint < cuts[0] else 1 if endpoint < cuts[1] else 2
        rng = generators[partition]
        target = targets[index] if index in targets else int(rng.integers(0, 2))
        x = rng.normal(size=(length, features)).astype(np.float64)
        labels = rng.integers(0, 2, size=length, dtype=np.int8)
        x[0, 0], labels[-1] = target, target
        yield {
            "block_id": f"block-{index:06d}",
            "features": x,
            "labels": labels,
            "target": target,
            "generation_partition": partition,
        }


def _iter_copy_blocks(params):
    """Delayed copy: label[t] = 1 iff x0[t - D] > 0, with D = L - 1 (feature 003)."""
    blocks, features = params["num_blocks"], params["num_features"]
    length, delay, amplitude = params["block_length"], params["delay"], params["amplitude"]
    if length <= delay:
        raise ConfigurationError("delayed_copy_v1 blocks must be longer than the delay")
    rng = np.random.default_rng(np.random.SeedSequence(params["generation_seed"]))
    for index in range(blocks):
        x = rng.normal(size=(length, features)).astype(np.float64)
        bits = rng.integers(0, 2, size=length, dtype=np.int8)
        x[:, 0] = np.where(bits == 1, amplitude, -amplitude)
        labels = np.zeros(length, dtype=np.int8)
        labels[delay:] = bits[: length - delay]
        yield {
            "block_id": f"block-{index:06d}",
            "features": x,
            "labels": labels,
            "target": None,
            "generation_partition": None,
        }


def _iter_entity_blocks(params):
    """Entity-interleaved delayed copy: label[e, t] = 1 iff x0[e, t - D] > 0, per entity.

    Rows are emitted round-robin over the K entities (row r belongs to entity r % K), so the
    global order mixes hosts exactly like a shared capture does; only the per-entity window
    keeps the cue at a fixed offset.
    """
    blocks, features, entities = (
        params[key] for key in ("num_blocks", "num_features", "num_entities")
    )
    length, delay, amplitude = params["block_length"], params["delay"], params["amplitude"]
    if length <= delay:
        raise ConfigurationError("entity_interleaved_v1 blocks must be longer than the delay")
    rng = np.random.default_rng(np.random.SeedSequence(params["generation_seed"]))
    for index in range(blocks):
        x = rng.normal(size=(length * entities, features)).astype(np.float64)
        labels = np.zeros(length * entities, dtype=np.int8)
        # The entity whose identity is *not* the key of the main construction is drawn at
        # random per row so that grouping by it carries no delayed-copy signal.
        decoy = rng.integers(0, entities, size=length * entities)
        for entity in range(entities):
            rows = np.arange(entity, length * entities, entities)
            bits = rng.integers(0, 2, size=length, dtype=np.int8)
            x[rows, 0] = np.where(bits == 1, amplitude, -amplitude)
            labels[rows[delay:]] = bits[: length - delay]
        entity_of_row = np.arange(length * entities) % entities
        if params["shortcut_by_source"]:
            destinations, sources = decoy, entity_of_row
        else:
            destinations, sources = entity_of_row, decoy
        yield {
            "block_id": f"block-{index:06d}",
            "features": x,
            "labels": labels,
            "target": None,
            "generation_partition": None,
            "destination_ip": [f"10.0.0.{int(e)}" for e in destinations],
            "source_ip": [f"10.1.0.{int(e)}" for e in sources],
        }


def csv_header(params):
    header = ["capture_id", "availability_rank", *[f"x{i}" for i in range(params["num_features"])]]
    if params.get("variant") == ENTITY_VARIANT:
        header.extend(["Destination IP", "Source IP"])
    return [*header, "Label"]


def write_flows(stream, config):
    params = generation_parameters(config)
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(csv_header(params))
    rank = 0
    entity_columns = params.get("variant") == ENTITY_VARIANT
    for block in iter_blocks(config):
        for offset, (features, label) in enumerate(
            zip(block["features"], block["labels"], strict=True)
        ):
            row = [block["block_id"], rank, *[format(float(v), ".17g") for v in features]]
            if entity_columns:
                row.extend([block["destination_ip"][offset], block["source_ip"][offset]])
            row.append("BENIGN" if label == 0 else "ATTACK")
            writer.writerow(row)
            rank += 1
    return rank


def expected_source_hash(config):
    class HashWriter:
        def __init__(self):
            self.digest = hashlib.sha256()

        def write(self, text):
            self.digest.update(text.encode("utf-8"))
            return len(text)

    stream = HashWriter()
    write_flows(stream, config)
    return stream.digest.hexdigest()


def generate(config):
    params = generation_parameters(config)
    data = config.to_dict()
    root = Path(data["source"]["root"])
    inventory_path = Path(data["source"]["inventory"])
    evidence_path = Path(data["source"]["temporal_evidence"])
    if not inventory_path.resolve().is_relative_to(root.resolve()) or not (
        evidence_path.resolve().is_relative_to(root.resolve())
    ):
        raise ConfigurationError("Generated metadata must remain inside its own source root")
    root.mkdir(parents=True, exist_ok=False)
    raw = root / "flows.csv"
    with raw.open("x", encoding="utf-8", newline="") as stream:
        rows = write_flows(stream, config)
        stream.flush()
        os.fsync(stream.fileno())
    raw_hash = file_hash(raw)
    selected = [
        {
            "path": "flows.csv",
            "sha256": raw_hash,
            "size_bytes": raw.stat().st_size,
            "rows": rows,
            "rows_blank_trailing": 0,
            "encoding": "utf-8",
            "capture_id": "constructed-in-rows",
            "boundary_id": "capture_id",
            "completeness_evidence": "all configured blocks generated",
            "schema": normalize_headers(csv_header(params)),
        }
    ]
    inventory = {
        "schema_version": 1,
        "dataset_name": "synthetic_temporal_probe",
        "dataset_variant": data["source"]["variant"],
        "institution": "Project-owned constructed fixture",
        "official_page": "project:ids_experiment.data.synthetic",
        "source_version": "1",
        "obtained_at": datetime.now(UTC).isoformat(),
        "selection_kind": "full",
        "selected_files": selected,
        "generation": params,
        "generation_seeds": [
            {"entropy": params["generation_seed"], "spawn_key": [i]} for i in range(3)
        ],
    }
    inventory["inventory_hash"] = hash_json(inventory)
    write_json(inventory_path, inventory)
    order_path = root / "temporal-order.jsonl"
    with order_path.open("xb") as stream:
        for index in range(rows):
            stream.write(
                canonical_json({"flow_id": flow_id(raw_hash, index), "availability_rank": index})
                + b"\n"
            )
        stream.flush()
        os.fsync(stream.fileno())
    order_manifest_path = root / "temporal-order.json"
    method = method_id(data)
    order_manifest = {
        "schema_version": 1,
        "source_file_hashes": [raw_hash],
        "order_path": order_path.name,
        "order_sha256": file_hash(order_path),
        "method_id": method,
        "method_version": METHOD_VERSION,
        "evidence_refs": [f"project:ids_experiment.data.synthetic:{data['source']['variant']}"],
    }
    write_json(order_manifest_path, order_manifest)
    evidence = {
        "schema_version": 1,
        "source_file_hashes": [raw_hash],
        "availability_kind": "verified_order",
        "availability_field": None,
        "order_evidence_ref": order_manifest_path.name,
        "order_evidence_hash": file_hash(order_manifest_path),
        "exporter_identity": method,
        "exporter_version": METHOD_VERSION,
        "timestamp_format": None,
        "unit": "flow",
        "resolution": "exact_integer_rank",
        "timezone": None,
        "timezone_reason": "constructed relative availability, not wall-clock time",
        "tie_policy": "no_ties_by_construction",
        "boundary_rules": ["file", "capture_id"],
        "evidence_refs": order_manifest["evidence_refs"],
    }
    evidence["evidence_hash"] = hash_json(evidence)
    write_json(evidence_path, evidence)
    return {
        "status": "generated",
        "source_root": str(root),
        "rows": rows,
        "num_blocks": params["num_blocks"],
        "inventory": str(inventory_path),
        "temporal_evidence": str(evidence_path),
    }
