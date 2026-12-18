"""Matched pairs of real benign destination histories with a planted trigger (R-02 to R-06).

Only real Train rows are ever used, as background or trigger. The real Validation and Test
partition files are never opened, and the context store's diagnostic labels are never read
as values (contracts/probe-data.md). For each distance L the probe stores indices only:
`starts` into a partition's background array and `trigger_rows` into its trigger array.
"""

import hashlib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from ids_experiment.data.context import PARTITION_CODES, load_context_store, open_context_index
from ids_experiment.errors import ExitCode, ExperimentError
from ids_experiment.experiments.records import (
    _read_sealed,
    _sealed,
    file_hash,
    read_json,
    write_json,
)
from ids_probe_experiment.config import PROBE_PARTITIONS

TRAIN = PARTITION_CODES["train"]
NOT_ATTEMPTED = -1
FEASIBILITY_LENGTHS = (64, 256, 1024, 4096)


class ProbeError(ExperimentError):
    def __init__(self, code, message):
        super().__init__(code, message, ExitCode.DATA)


@dataclass
class ProbeSource:
    """Everything the generator reads, so tests can build one in memory."""

    features: np.ndarray  # [num_flows, F] float32, possibly a memory map
    partition: np.ndarray  # int8 codes over (train, validation, test, gap)
    partition_position: np.ndarray  # int64 row in the partition's arrays, -1 for gap
    origin: np.ndarray  # int64 origin block (one capture file) per flow
    capture_ids: list  # capture id (YYYY-MM-DD) of each origin block
    destination: tuple  # `ContextStore.key_lists("destination_host")`: (order, starts, values)
    train_labels: np.ndarray  # int8 binary label per real Train row
    train_families: np.ndarray  # int8 family code per real Train row
    train_attempted: np.ndarray  # int8 Attempted category per real Train row, -1 if not
    family_names: list  # family name of each code
    flow_ids: object  # callable(positions) -> list of flow_id strings
    preparation: dict = field(default_factory=dict)

    @classmethod
    def from_prepared(cls, prepared):
        prepared = Path(prepared)
        record = read_json(prepared / "prepared.json")
        store = load_context_store(prepared, record)
        starts = np.flatnonzero(np.diff(store.origin)) + 1
        firsts = np.concatenate([[0], starts]).astype(np.int64)
        with open_context_index(prepared) as connection:
            capture_ids = [
                connection.execute(
                    "SELECT capture_id FROM context WHERE position = ?", (int(position),)
                ).fetchone()[0]
                for position in firsts
            ]

        def flow_ids(positions):
            result = []
            with open_context_index(prepared) as connection:
                for chunk in np.array_split(positions, max(1, len(positions) // 900 + 1)):
                    if not len(chunk):
                        continue
                    marks = ",".join("?" * len(chunk))
                    rows = dict(
                        connection.execute(
                            f"SELECT position, flow_id FROM context WHERE position IN ({marks})",
                            [int(value) for value in chunk],
                        ).fetchall()
                    )
                    result.extend(rows[int(value)] for value in chunk)
            return result

        train = prepared / "train"
        attempted_path = train / "attempted.npy"
        return cls(
            features=store.features,
            partition=store.partition,
            partition_position=store.partition_position,
            origin=store.origin,
            capture_ids=capture_ids,
            destination=store.key_lists("destination_host"),
            train_labels=np.load(train / "labels.npy", mmap_mode="r", allow_pickle=False),
            train_families=np.load(train / "families.npy", mmap_mode="r", allow_pickle=False),
            train_attempted=(
                np.load(attempted_path, mmap_mode="r", allow_pickle=False)
                if attempted_path.exists()
                else np.full(int(record["counts"]["train"]), NOT_ATTEMPTED, dtype=np.int8)
            ),
            family_names=list(read_json(train / "families.json")["codes"]),
            flow_ids=flow_ids,
            preparation={
                "preparation_hash": record["preparation_hash"],
                "preparation_id": record["preparation_id"],
                "feature_names": record["feature_names"],
            },
        )

    def train_rows(self, positions):
        """Real Train row of each position; refuses any position outside real Train."""
        positions = np.asarray(positions, dtype=np.int64)
        if (self.partition[positions] != TRAIN).any():
            raise ProbeError("FORBIDDEN_PARTITION", "Only real Train rows can enter the probe")
        return self.partition_position[positions]


# --- Partition rules ------------------------------------------------------------------------


def _bucket(text, modulus):
    return int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest()[:8], "big") % modulus


LIST_SPLIT = (0.6, 0.8)  # development rule: contiguous 60/20/20 pieces of every list


def probe_partition(rule, capture_id, capture_order):
    """Probe partition of every list of one capture file under the final rule (R-02)."""
    if rule == "capture_day_index_mod5_v1":
        index = capture_order[capture_id] % 5
        return "validation" if index == 3 else "test" if index == 4 else "train"
    raise ProbeError("INVALID_PROBE_RULE", f"{rule!r} does not assign whole capture files")


def _pieces(rule, capture_id, capture_order, size):
    """`(partition, begin, end)` pieces of one list; the development rule cuts it in time."""
    if rule == "list_split_v1":  # development only: the fixture has two days of traffic
        first, second = (int(size * share) for share in LIST_SPLIT)
        return [("train", 0, first), ("validation", first, second), ("test", second, size)]
    return [(probe_partition(rule, capture_id, capture_order), 0, size)]


# --- Background lists (R-03) ----------------------------------------------------------------


@dataclass
class BackgroundLists:
    """Per probe partition: real Train benign positions, list by list, in admitted order."""

    positions: dict  # partition -> int64 positions (concatenated lists)
    bounds: dict  # partition -> int64 list boundaries into `positions` (len = lists + 1)
    hosts: dict  # partition -> destination key of each list
    captures: dict  # partition -> capture id of each list


def background_lists(source, rule):
    order, starts, values = source.destination
    order = np.asarray(order, dtype=np.int64)
    starts = np.asarray(starts, dtype=np.int64)
    sizes = np.diff(starts)
    group = np.repeat(np.arange(len(sizes), dtype=np.int64), sizes)
    train = source.partition[order] == TRAIN
    benign = np.zeros(len(order), dtype=bool)
    benign[train] = source.train_labels[source.partition_position[order[train]]] == 0
    kept_positions, kept_groups = order[benign], group[benign]
    capture_order = {
        capture: index for index, capture in enumerate(sorted(set(source.capture_ids)))
    }
    origins = source.origin[order[starts[:-1]]] if len(sizes) else np.empty(0, dtype=np.int64)
    by_partition = {name: ([], [], [], []) for name in PROBE_PARTITIONS}
    changes = np.flatnonzero(np.diff(kept_groups)) + 1
    for begin, end in zip(
        np.concatenate([[0], changes]), np.concatenate([changes, [len(kept_groups)]]), strict=True
    ):
        if begin == end:
            continue
        group_id = int(kept_groups[begin])
        capture = source.capture_ids[int(origins[group_id])]
        for name, first, last in _pieces(rule, capture, capture_order, end - begin):
            if first == last:
                continue
            chunks, lengths, hosts, captures = by_partition[name]
            chunks.append(kept_positions[begin + first : begin + last])
            lengths.append(last - first)
            hosts.append(values[group_id])
            captures.append(capture)
    result = BackgroundLists({}, {}, {}, {})
    for name, (chunks, lengths, hosts, captures) in by_partition.items():
        result.positions[name] = (
            np.concatenate(chunks).astype(np.int64) if chunks else np.empty(0, dtype=np.int64)
        )
        result.bounds[name] = np.concatenate([[0], np.cumsum(lengths, dtype=np.int64)])
        result.hosts[name] = hosts
        result.captures[name] = captures
    return result


def candidate_counts(bounds, length):
    """Window ends with at least L - 1 earlier entries in their list, per list."""
    return np.maximum(np.diff(bounds) - length + 1, 0)


# --- Trigger pools (R-04) -------------------------------------------------------------------


@dataclass
class TriggerPools:
    positions: dict  # partition -> int64 positions, grouped by family then position
    families: dict  # partition -> family name of each pooled row
    offsets: dict  # partition -> {family: (begin, end)} into `positions`
    eligible: list  # families with at least `min_family_rows` non-Attempted Train rows


def trigger_pools(source, triggers):
    train_positions = np.flatnonzero(source.partition == TRAIN)
    rows = source.partition_position[train_positions]
    attack = (source.train_labels[rows] == 1) & (source.train_attempted[rows] == NOT_ATTEMPTED)
    candidates, codes = train_positions[attack], source.train_families[rows[attack]]
    counts = np.bincount(codes.astype(np.int64), minlength=len(source.family_names))
    eligible = sorted(
        source.family_names[code]
        for code in range(len(counts))
        if counts[code] >= triggers["min_family_rows"]
    )
    keep = np.isin(codes, [source.family_names.index(name) for name in eligible])
    candidates, codes = candidates[keep], codes[keep]
    identifiers = source.flow_ids(candidates)
    cumulative = np.cumsum(triggers["bucket_split"])
    shares = np.array(
        [_bucket(identifier, 2**32) / 2**32 for identifier in identifiers], dtype=np.float64
    )
    assigned = np.searchsorted(cumulative, shares, side="right")
    pools = TriggerPools({}, {}, {}, eligible)
    # Group the pool in `eligible` order, the order of the offsets below: the registry codes
    # are not alphabetical (`bot` is 6, `brute_force` 1), so grouping by code misaligns them.
    rank = np.full(len(source.family_names), -1, dtype=np.int64)
    for order, family in enumerate(eligible):
        rank[source.family_names.index(family)] = order
    for index, name in enumerate(PROBE_PARTITIONS):
        chosen, chosen_codes = candidates[assigned == index], codes[assigned == index]
        ordered = np.lexsort((chosen, rank[chosen_codes.astype(np.int64)]))
        chosen, chosen_codes = chosen[ordered], chosen_codes[ordered]
        pools.positions[name] = chosen.astype(np.int64)
        pools.families[name] = [source.family_names[code] for code in chosen_codes]
        offsets, begin = {}, 0
        for family in eligible:
            count = int((chosen_codes == source.family_names.index(family)).sum())
            offsets[family] = (begin, begin + count)
            begin += count
        pools.offsets[name] = offsets
    return pools


# --- Pairs (R-05) ---------------------------------------------------------------------------


def sample_pairs(lists, pools, probe, partition, length):
    """`(starts, trigger_rows)` of `probe.pairs[partition]` matched pairs, sorted by start."""
    wanted = probe["pairs"][partition]
    bounds = lists.bounds[partition]
    counts = candidate_counts(bounds, length)
    total = int(counts.sum())
    if total < wanted:
        raise ProbeError(
            "INSUFFICIENT_CANDIDATES",
            f"{partition}: {total} candidate windows for L={length}, {wanted} pairs requested",
        )
    rng = np.random.default_rng(
        [probe["generation_seed"], length, PROBE_PARTITIONS.index(partition)]
    )
    chosen = np.sort(rng.choice(total, size=wanted, replace=False))
    cumulative = np.cumsum(counts)
    list_index = np.searchsorted(cumulative, chosen, side="right")
    offset = chosen - np.concatenate([[0], cumulative])[list_index]
    starts = bounds[:-1][list_index] + offset
    families = [
        family for family in pools.eligible if np.diff(pools.offsets[partition][family])[0] > 0
    ]
    if not families:
        raise ProbeError("INSUFFICIENT_CANDIDATES", f"{partition}: no trigger rows")
    family_index = rng.integers(len(families), size=wanted)
    trigger_rows = np.empty(wanted, dtype=np.int64)
    for index, family in enumerate(families):
        begin, end = pools.offsets[partition][family]
        mask = family_index == index
        trigger_rows[mask] = begin + rng.integers(end - begin, size=int(mask.sum()))
    return starts.astype(np.int64), trigger_rows


# --- Persistence and identity ---------------------------------------------------------------


GATHER_ROWS = 1 << 20


def _gather(features, positions):
    """Rows of a (possibly memory-mapped) array, read in position order, chunk by chunk."""
    result = np.empty((len(positions), features.shape[1]), dtype=np.float32)
    order = np.argsort(positions, kind="stable")
    for begin in range(0, len(order), GATHER_ROWS):
        chunk = order[begin : begin + GATHER_ROWS]
        result[chunk] = np.asarray(features[positions[chunk]], dtype=np.float32)
    return result


def _save(path, array):
    path.parent.mkdir(parents=True, exist_ok=True)
    np.save(path, array, allow_pickle=False)
    return file_hash(path)


def _shared(directory, name, positions, features):
    """Index and rows of one shared array; reused when an earlier L wrote the same index."""
    index_path = directory / f"{name}-index.npy"
    rows_path = directory / f"{name}.npy"
    if index_path.exists() and rows_path.exists():
        existing = np.load(index_path, allow_pickle=False)
        if np.array_equal(existing, positions):
            return file_hash(index_path), file_hash(rows_path)
    return _save(index_path, positions), _save(rows_path, _gather(features, positions))


def _composition(lists, pools, partition, starts, trigger_rows, length):
    bounds = lists.bounds[partition]
    list_index = np.searchsorted(bounds, starts, side="right") - 1
    hosts = [lists.hosts[partition][index] for index in list_index]
    captures = [lists.captures[partition][index] for index in list_index]
    host_counts = np.unique(hosts, return_counts=True)[1] if hosts else np.array([0])
    families = [pools.families[partition][row] for row in trigger_rows]
    return {
        "pairs": len(starts),
        "candidates": int(candidate_counts(bounds, length).sum()),
        "lists": len(bounds) - 1,
        "distinct_hosts": len(set(hosts)),
        "top_host_share": float(host_counts.max() / max(1, len(hosts))),
        "captures": {capture: captures.count(capture) for capture in sorted(set(captures))},
        "trigger_families": {family: families.count(family) for family in sorted(set(families))},
    }


def build_probe(config, prepared, scratch, results_root=None, *, source=None):
    """Write the arrays of `config.length` under `scratch` and its sealed identity record."""
    data = config.to_dict()
    probe, length = data["probe"], data["probe"]["length"]
    source = ProbeSource.from_prepared(prepared) if source is None else source
    expected = data["preparation"]["preparation_hash"]
    if expected is not None and source.preparation.get("preparation_hash") != expected:
        raise ProbeError("PROBE_IDENTITY_MISMATCH", "The preparation is not the pinned one")
    scratch = Path(scratch)
    results_root = Path(results_root or data["runtime"]["results_root"])
    lists = background_lists(source, probe["partition_rule"])
    pools = trigger_pools(source, probe["triggers"])
    shared = scratch / "probe007-arrays"
    directory = scratch / f"probe-L{length}"
    partitions, arrays = {}, {}
    for name in PROBE_PARTITIONS:
        source.train_rows(lists.positions[name])
        source.train_rows(pools.positions[name])
        starts, trigger_rows = sample_pairs(lists, pools, probe, name, length)
        background_index, background = _shared(
            shared, f"background-{name}", lists.positions[name], source.features
        )
        trigger_index, triggers = _shared(
            shared, f"triggers-{name}", pools.positions[name], source.features
        )
        arrays[name] = {
            "background_index": background_index,
            "background": background,
            "trigger_index": trigger_index,
            "triggers": triggers,
            "starts": _save(directory / name / "starts.npy", starts),
            "trigger_rows": _save(directory / name / "trigger_rows.npy", trigger_rows),
        }
        partitions[name] = _composition(lists, pools, name, starts, trigger_rows, length)
    created = datetime.now(UTC)
    record = _sealed(
        {
            "schema_version": 1,
            "kind": "probe_identity",
            "length": length,
            "probe": probe,
            "preparation": {
                "preparation_hash": source.preparation.get("preparation_hash"),
                "preparation_id": source.preparation.get("preparation_id"),
                "portable_identity_expected": data["preparation"]["portable_identity_sha256"],
            },
            "feature_names": source.preparation.get("feature_names"),
            "eligible_trigger_families": pools.eligible,
            "partitions": partitions,
            "arrays": arrays,
            "created_at": created.isoformat(),
            "timestamp_ms": int(created.timestamp() * 1000),
        },
        "record_hash",
    )
    path = results_root / f"probe-identity-L{length}.json"
    write_json(path, record, overwrite=path.exists())
    return record


def feasibility(config, prepared, *, lengths=FEASIBILITY_LENGTHS, source=None):
    """Candidate windows per probe partition and L (development check, R-12)."""
    data = config.to_dict()
    source = ProbeSource.from_prepared(prepared) if source is None else source
    lists = background_lists(source, data["probe"]["partition_rule"])
    result = {
        "schema_version": 1,
        "kind": "probe_feasibility",
        "rule": data["probe"]["partition_rule"],
    }
    for name in PROBE_PARTITIONS:
        bounds = lists.bounds[name]
        sizes = np.diff(bounds)
        result[name] = {
            "background_rows": int(bounds[-1]),
            "lists": len(sizes),
            "longest_list": int(sizes.max()) if len(sizes) else 0,
            "candidates": {
                str(length): int(candidate_counts(bounds, length).sum()) for length in lengths
            },
            "pairs_requested": data["probe"]["pairs"][name],
        }
    return result


# --- Loading with identity checks -----------------------------------------------------------


@dataclass
class ProbeArrays:
    length: int
    identity: dict
    background: dict  # partition -> float32 [n, F]
    triggers: dict  # partition -> float32 [m, F]
    starts: dict  # partition -> int64 [pairs]
    trigger_rows: dict  # partition -> int64 [pairs]


def load_probe(config, scratch, results_root=None):
    data = config.to_dict()
    length = data["probe"]["length"]
    results_root = Path(results_root or data["runtime"]["results_root"])
    identity = _read_sealed(results_root / f"probe-identity-L{length}.json", "record_hash")
    if identity["probe"] != data["probe"] or identity["length"] != length:
        raise ProbeError(
            "PROBE_IDENTITY_MISMATCH", "The probe on disk was built from another profile"
        )
    scratch = Path(scratch)
    paths = {
        "background": "probe007-arrays/background-{p}.npy",
        "triggers": "probe007-arrays/triggers-{p}.npy",
        "starts": f"probe-L{length}/{{p}}/starts.npy",
        "trigger_rows": f"probe-L{length}/{{p}}/trigger_rows.npy",
    }
    loaded = {name: {} for name in paths}
    for partition in PROBE_PARTITIONS:
        for name, pattern in paths.items():
            path = scratch / pattern.format(p=partition)
            if file_hash(path) != identity["arrays"][partition][name]:
                raise ProbeError(
                    "PROBE_IDENTITY_MISMATCH", f"{path.name} differs from its identity"
                )
            loaded[name][partition] = np.load(path, allow_pickle=False)
        starts = loaded["starts"][partition]
        if starts.size and starts.max() + length > len(loaded["background"][partition]):
            raise ProbeError("PROBE_IDENTITY_MISMATCH", "A window exceeds its background array")
    return ProbeArrays(length, identity, **loaded)
