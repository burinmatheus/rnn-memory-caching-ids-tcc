"""Causal window indexes and memmap slices; no global window tensor.

TrainingInputs exposes only Train/Validation. TestInputs is separate and requires Test to
have already been materialized by an authorized evaluation (see data/preparation.py and
experiments/protocol.py) -- it is never constructed as a side effect of importing this module.
"""

import bisect
import copy
import hashlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader, Dataset

from ids_experiment.config import SEQUENCE_HISTORIES, SEQUENCE_KEYS
from ids_experiment.data.context import PARTITION_CODES, load_context_store
from ids_experiment.data.preparation import SourceError, verify_prepared
from ids_experiment.data.split import POSITIONS, iter_partition, load_split, rank_unit_seconds
from ids_experiment.errors import ExitCode, ExperimentError
from ids_experiment.experiments.records import hash_json, read_json, write_json


class SequenceError(ExperimentError):
    def __init__(self, message):
        super().__init__("INVALID_SEQUENCES", message, ExitCode.DATA)


ENTITY_ALGORITHM = "entity_history_v1"
BLOCK_ALGORITHM = "block_offsets_v1"


def _span_seconds(percentiles, maximum, rank_unit_seconds):
    """Span statistics scaled to seconds for ranks that are not whole seconds."""
    return {
        "rank_unit_seconds": rank_unit_seconds,
        "p50_seconds": float(percentiles[0]) * rank_unit_seconds,
        "p95_seconds": float(percentiles[1]) * rank_unit_seconds,
        "max_seconds": float(maximum) * rank_unit_seconds,
    }


class SequenceIndex:
    def __init__(
        self,
        flow_ids,
        blocks,
        *,
        metadata,
        length,
        stride,
        split,
        preparation_id=None,
        rank_unit_seconds=1,
    ):
        if type(length) is not int or length <= 0 or type(stride) is not int or stride <= 0:
            raise SequenceError("Sequence length and stride must be positive integers")
        if split not in ("train", "validation", "test") or flow_ids.ndim != 1:
            raise SequenceError("Invalid split or identity array")
        self.flow_ids = flow_ids
        self.blocks = copy.deepcopy(blocks)
        self.length, self.stride, self.split = length, stride, split
        self.preparation_id = preparation_id
        # Seconds per rank unit (1 for 2017 ranks; 1e-6 for the microsecond ranks of feature
        # 005): a diagnostic scale for spans, never part of the index identity.
        self.rank_unit_seconds = float(rank_unit_seconds)
        cursor, seen_blocks = 0, set()
        self.fragments, self._window_blocks, self._cumulative = [], [], []
        total = 0
        for block in self.blocks:
            if (
                block["block_id"] in seen_blocks
                or block["split"] != split
                or (
                    type(block["start"]) is not int
                    or type(block["end"]) is not int
                    or block["start"] != cursor
                    or not cursor < block["end"] <= len(flow_ids)
                    or block["num_flows"] != block["end"] - block["start"]
                )
            ):
                raise SequenceError("Blocks must uniquely and contiguously cover the partition")
            seen_blocks.add(block["block_id"])
            cursor = block["end"]
            count = max(0, (block["num_flows"] - length) // stride + 1)
            if count:
                total += count
                self._window_blocks.append(block)
                self._cumulative.append(total)
            else:
                self.fragments.append(
                    {
                        **block,
                        "reason": "short_block_after_split"
                        if block["fragmented_by_split"]
                        else "short_block",
                    }
                )
        if cursor != len(flow_ids):
            raise SequenceError("Blocks do not cover all partition flows")
        digest = hashlib.sha256()
        current_block, members = 0, 0
        ranks = np.zeros(len(flow_ids), dtype=np.int64)
        ranks_known = True
        for row in metadata:
            position = members
            if position >= len(flow_ids) or row["position"] != position:
                raise SequenceError("Metadata positions do not exactly cover identities")
            while position >= self.blocks[current_block]["end"]:
                current_block += 1
            block = self.blocks[current_block]
            identity = flow_ids[position].decode("ascii")
            if row["flow_id"] != identity or any(
                row[key] != block[key]
                for key in ("block_id", "source_hash", "capture_id", "boundary_id", "split")
            ):
                raise SequenceError(
                    "An interior flow crosses identity, capture, file, or split boundaries"
                )
            rank = row.get("availability_rank") if isinstance(row, dict) else None
            if rank is None:
                ranks_known = False
            else:
                ranks[position] = rank
            digest.update(identity.encode("ascii") + b"\n")
            members += 1
        if members != len(flow_ids):
            raise SequenceError("Metadata is missing partition flows")
        if total == 0:
            raise SequenceError("Required partition contains no complete sequences")
        self.flow_ids_hash = digest.hexdigest()
        self._size = total
        self.index_hash = hash_json(self._metadata())
        self.availability_span = self._availability_span(ranks if ranks_known else None)

    def _availability_span(self, ranks):
        """How much admitted availability (rank units) each window covers: a diagnostic.

        Reported, never hashed: it describes the data the fixed index already defines. With a
        minute-resolution source a span of zero means the whole window lies inside one
        simultaneity group, where the order of flows carries no temporal information.
        """
        if ranks is None:
            return {"available": False, "reason": "availability_rank_not_in_metadata"}
        spans = []
        for block in self._window_blocks:
            count = (block["num_flows"] - self.length) // self.stride + 1
            first = block["start"] + np.arange(count) * self.stride
            spans.append(ranks[first + self.length - 1] - ranks[first])
        spans = np.concatenate(spans)
        percentiles = np.percentile(spans, [50, 95])
        result = {
            "available": True,
            "unit": "availability_rank_units",
            "num_windows": int(spans.size),
            "p50": float(percentiles[0]),
            "p95": float(percentiles[1]),
            "max": int(spans.max()),
            "share_within_one_simultaneity_group": float((spans == 0).mean()),
        }
        if self.rank_unit_seconds != 1:
            # Only non-second ranks add the scale, so 2017 reports keep their exact shape.
            result.update(_span_seconds(percentiles, spans.max(), self.rank_unit_seconds))
        return result

    def _metadata(self):
        return {
            "schema_version": 1,
            "algorithm": "block_offsets_v1",
            "preparation_id": self.preparation_id,
            "split": self.split,
            "length": self.length,
            "stride": self.stride,
            "num_sequences": self._size,
            "flow_ids_hash": self.flow_ids_hash,
            "blocks": self.blocks,
            "fragments": self.fragments,
        }

    def to_dict(self):
        return {
            **self._metadata(),
            "sequence_index_hash": self.index_hash,
            "availability_span": self.availability_span,
        }

    def save(self, path):
        write_json(path, self.to_dict())

    def __len__(self):
        return self._size

    def entry(self, index):
        if type(index) is not int or not 0 <= index < len(self):
            raise IndexError(index)
        block_index = bisect.bisect_right(self._cumulative, index)
        prior = self._cumulative[block_index - 1] if block_index else 0
        block = self._window_blocks[block_index]
        start = block["start"] + (index - prior) * self.stride
        end = start + self.length  # Exclusive end; target is exactly the final included flow.
        return {
            "block_id": block["block_id"],
            "start": start,
            "end": end,
            "target_flow_id": self.flow_ids[end - 1].decode("ascii"),
        }


class SequenceDataset(Dataset):
    def __init__(self, features, labels, index):
        if (
            features.ndim != 2
            or labels.ndim != 1
            or len(features) != len(index.flow_ids)
            or (len(labels) != len(features) or features.dtype != np.float32)
        ):
            raise SequenceError("Feature/target shapes do not match the sequence identities")
        for start in range(0, len(features), 100000):
            if (
                not np.isfinite(features[start : start + 100000]).all()
                or not np.isin(labels[start : start + 100000], [0, 1]).all()
            ):
                raise SequenceError("Nonfinite features or nonbinary targets")
        self.features, self.labels, self.index = features, labels, index

    def __len__(self):
        return len(self.index)

    def __getitem__(self, position):
        entry = self.index.entry(position)
        # Copy only this requested [L,F] slice: PyTorch must not mutate a read-only mmap.
        x = torch.from_numpy(np.array(self.features[entry["start"] : entry["end"]], copy=True))
        y = torch.tensor(float(self.labels[entry["end"] - 1]), dtype=torch.float32)
        return x, y

    def target_counts(self):
        positives = sum(int(self.labels[self.index.entry(i)["end"] - 1]) for i in range(len(self)))
        return {"positive": positives, "negative": len(self) - positives}


class EntitySequenceIndex:
    """Windows of the L previous flows of the same entity inside one origin block.

    `entity_history_v1` (feature 004). For each (origin block, key value) list of context
    positions in admitted order, a flow of partition `split` at list index `j` is an
    eligible target iff `j >= length - 1`; its window is `list[j - length + 1 .. j]`, which
    ends at the target, never contains a later flow and never leaves the origin block. The
    stride is applied per key over the eligible targets in position order. Targets are
    persisted in ascending context position. Coverage and availability span are reported
    beside the hash, never inside it (FR-306).
    """

    def __init__(
        self,
        store,
        *,
        key,
        length,
        stride,
        split,
        flow_ids,
        blocks,
        preparation_id=None,
        families=None,
        family_registry=(),
        rank_unit_seconds=1,
    ):
        if type(length) is not int or length <= 0 or type(stride) is not int or stride <= 0:
            raise SequenceError("Sequence length and stride must be positive integers")
        if split not in ("train", "validation", "test") or key not in SEQUENCE_KEYS:
            raise SequenceError("Invalid split or sequence key")
        self.store = store
        self.rank_unit_seconds = float(rank_unit_seconds)
        self._family_registry = tuple(family_registry)
        self.key, self.history = key, "file"
        self.length, self.stride, self.split = length, stride, split
        self.preparation_id = preparation_id
        self.flow_ids = flow_ids
        self.blocks = copy.deepcopy(blocks)
        self._block_starts = [block["start"] for block in self.blocks]
        order, starts, values = store.key_lists(key)
        self._order, self._starts, self._values = order, starts, values
        code = PARTITION_CODES[split]
        in_split = store.partition[order] == code
        # `j` of each sorted slot inside its own list; a slot is eligible when j >= L - 1.
        group_of = np.repeat(np.arange(len(starts) - 1), np.diff(starts))
        j = np.arange(len(order)) - starts[group_of]
        complete = j >= length - 1
        eligible = in_split & complete
        # Stride per key: rank the eligible targets of each group in position order.
        cumulative = np.cumsum(eligible)
        before_group = np.concatenate(([0], cumulative))[starts[:-1]]
        within = cumulative - before_group[group_of] - 1
        selected = eligible & (within % stride == 0)
        self._target_k = np.flatnonzero(selected)
        # Persist in ascending context position (the admitted order across all lists).
        self._target_k = self._target_k[np.argsort(order[self._target_k], kind="stable")]
        self._target_positions = order[self._target_k]
        self._group_of = group_of
        self._size = int(len(self._target_k))
        if self._size == 0:
            raise SequenceError("Required partition contains no complete sequences")
        partition_positions = store.partition_position[self._target_positions]
        if (partition_positions < 0).any() or partition_positions.max() >= len(flow_ids):
            raise SequenceError("A target lacks a position in its own partition")
        self._partition_positions = partition_positions
        digest = hashlib.sha256()
        for position in partition_positions:
            digest.update(flow_ids[position] + b"\n")
        self.targets_flow_ids_hash = digest.hexdigest()
        self.index_hash = hash_json(self._metadata())
        self.coverage = self._coverage(in_split, complete, families)
        self.availability_span = self._availability_span()

    def _coverage(self, in_split, complete, families):
        positions = self._order[in_split]
        complete_split = complete[in_split]
        total = {
            "num_flows": int(in_split.sum()),
            "eligible": int(complete_split.sum()),
            "discarded_incomplete": int((~complete_split).sum()),
            "num_sequences": self._size,
        }
        result = {"unit": "targets", "total": total, "by_family": None}
        if families is None:
            result["by_family_unavailable_reason"] = "families_not_available_for_this_partition"
            return result
        codes = np.asarray(families)[self.store.partition_position[positions]]
        registry = self._family_registry
        by_family = {}
        for code in np.unique(codes):
            mask = codes == code
            by_family[registry[int(code)]] = {
                "eligible": int((mask & complete_split).sum()),
                "discarded_incomplete": int((mask & ~complete_split).sum()),
            }
        result["by_family"] = by_family
        return result

    def _availability_span(self):
        first = self._order[self._target_k - self.length + 1]
        spans = self.store.rank[self._target_positions] - self.store.rank[first]
        percentiles = np.percentile(spans, [50, 95])
        result = {
            "available": True,
            "unit": "availability_rank_units",
            "rank_unit_seconds": 1,
            "num_windows": int(spans.size),
            "p50": float(percentiles[0]),
            "p95": float(percentiles[1]),
            "max": int(spans.max()),
            "p50_seconds": float(percentiles[0]),
            "p95_seconds": float(percentiles[1]),
            "max_seconds": int(spans.max()),
            "share_within_one_simultaneity_group": float((spans == 0).mean()),
        }
        if self.rank_unit_seconds != 1:
            result.update(_span_seconds(percentiles, spans.max(), self.rank_unit_seconds))
        return result

    def _metadata(self):
        return {
            "schema_version": 1,
            "algorithm": ENTITY_ALGORITHM,
            "key": self.key,
            "history": self.history,
            "preparation_id": self.preparation_id,
            "split": self.split,
            "length": self.length,
            "stride": self.stride,
            "num_sequences": self._size,
            "targets_flow_ids_hash": self.targets_flow_ids_hash,
            "context_index_sha256": self.store.index_sha256,
        }

    def to_dict(self):
        return {
            **self._metadata(),
            "sequence_index_hash": self.index_hash,
            "num_lists": int(len(self._starts) - 1),
            "coverage": self.coverage,
            "availability_span": self.availability_span,
        }

    def save(self, path):
        write_json(path, self.to_dict())

    def __len__(self):
        return self._size

    def partition_positions(self):
        """Position of every target inside `<split>/*.npy`, in index order (read-only)."""
        view = self._partition_positions.view()
        view.setflags(write=False)
        return view

    def context_positions(self, index):
        k = self._target_k[index]
        return self._order[k - self.length + 1 : k + 1]

    def context_positions_batch(self, indices):
        """`context_positions` of many windows at once: row `i` holds window `indices[i]`."""
        indices = np.asarray(indices, dtype=np.int64)
        if indices.size and (indices.min() < 0 or indices.max() >= len(self)):
            raise IndexError("Window index out of range")
        k = self._target_k[indices]
        return self._order[k[:, None] + np.arange(1 - self.length, 1, dtype=np.int64)]

    def _block_of(self, partition_position):
        return self.blocks[bisect.bisect_right(self._block_starts, partition_position) - 1]

    def entry(self, index):
        if type(index) is not int or not 0 <= index < len(self):
            raise IndexError(index)
        positions = self.context_positions(index)
        partition_position = int(self._partition_positions[index])
        target = int(positions[-1])
        counts = np.bincount(self.store.partition[positions], minlength=len(POSITIONS))
        first = int(positions[0])
        span = int(self.store.rank[target] - self.store.rank[first])
        return {
            "target_flow_id": self.flow_ids[partition_position].decode("ascii"),
            "partition_position": partition_position,
            "block_id": self._block_of(partition_position)["block_id"],
            "entity_key": self._values[int(self._group_of[self._target_k[index]])],
            "context_positions": positions.tolist(),
            "availability_span_ranks": span,
            "availability_span_seconds": span * self.rank_unit_seconds,
            "context_partitions": {name: int(counts[PARTITION_CODES[name]]) for name in POSITIONS},
        }


class EntitySequenceDataset(Dataset):
    """`x = features[context_positions] -> [L, F]`; `y = <split>/labels.npy[target]`.

    `features` starts as the context store's read-only map; `place_context` may swap it for a
    copy in RAM or a tensor on the model's device. Those are the same float32 rows, so every
    window is the same. `__getitems__` gathers a whole batch in one indexing call: the same
    windows, in the same order, that `__getitem__` returns one position at a time.
    """

    def __init__(self, features, labels, index):
        if (
            features.ndim != 2
            or labels.ndim != 1
            or features.dtype != np.float32
            or len(features) != index.store.num_flows
            or len(labels) != len(index.flow_ids)
        ):
            raise SequenceError("Feature/target shapes do not match the sequence identities")
        targets = labels[index.partition_positions()]
        if not np.isin(targets, [0, 1]).all():
            raise SequenceError("Nonfinite features or nonbinary targets")
        self.features, self.labels, self.index = features, labels, index
        self.mapped_features, self.placement = features, "mmap"

    def __len__(self):
        return len(self.index)

    def __getitem__(self, position):
        x = self._gather(self.index.context_positions(position))
        y = torch.tensor(
            float(self.labels[self.index.partition_positions()[position]]), dtype=torch.float32
        )
        return x, y

    def __getitems__(self, positions):
        """One batch `([B, L, F], [B])` from one gather, instead of B separate `__getitem__`.

        Per-window gathers cost more than the model itself: 8 ms of the 32 ms of a training
        step on an L4, with the rows already in RAM (2026-09-29). Loaders built here pass
        the pair through untouched (`_whole_batch`).
        """
        x = self._gather(self.index.context_positions_batch(positions))
        targets = self.labels[self.index.partition_positions()[np.asarray(positions)]]
        return x, torch.from_numpy(np.asarray(targets, dtype=np.float32))

    def _gather(self, positions):
        if isinstance(self.features, torch.Tensor):
            where = torch.from_numpy(np.ascontiguousarray(positions)).to(self.features.device)
            return self.features[where]
        # Gather copies the rows out of the read-only mmap; PyTorch never sees the map.
        return torch.from_numpy(np.array(self.features[positions], copy=True))

    def target_counts(self):
        targets = np.asarray(self.labels[self.index.partition_positions()])
        positives = int((targets == 1).sum())
        return {"positive": positives, "negative": len(self) - positives}


def _check_finite(features):
    for start in range(0, len(features), 100000):
        if not np.isfinite(features[start : start + 100000]).all():
            raise SequenceError("Nonfinite features or nonbinary targets")


def _load_entity_dataset(root, name, *, key, length, stride, prepared, split_manifest, store):
    directory = root / name
    identities = np.load(directory / "flow_ids.npy", mmap_mode="r", allow_pickle=False)
    block_record = read_json(directory / "blocks.json")
    if block_record["blocks"] != split_manifest["blocks"][name]:
        raise SequenceError("Partition blocks disagree with the fixed split")
    families = None
    registry = ()
    if (directory / "families.npy").exists():
        families = np.load(directory / "families.npy", mmap_mode="r", allow_pickle=False)
        registry = tuple(read_json(directory / "families.json")["codes"])
    index = EntitySequenceIndex(
        store,
        key=key,
        length=length,
        stride=stride,
        split=name,
        flow_ids=identities,
        blocks=block_record["blocks"],
        preparation_id=prepared["preparation_id"],
        families=families,
        family_registry=registry,
        rank_unit_seconds=rank_unit_seconds(split_manifest),
    )
    return EntitySequenceDataset(
        store.features,
        np.load(directory / "labels.npy", mmap_mode="r", allow_pickle=False),
        index,
    )


def _resolve_construction(key, history):
    if key not in SEQUENCE_KEYS or history not in SEQUENCE_HISTORIES:
        raise SequenceError("Unknown sequence key or history")
    if history == "block" and key != "global":
        raise SequenceError("history = block only exists for the global construction")
    return history == "file"


CONTEXT_PLACEMENTS = ("mmap", "memory", "device", "auto")
# Room kept beside the placed rows: the model, its activations and the allocator's slack on
# the device; the indexes, the loaders and the interpreter in RAM.
DEVICE_HEADROOM = 2 << 30
MEMORY_HEADROOM = 4 << 30
# Rows placed in this process, per context store file: Train, Validation and Test of one
# preparation share a single copy, however many times their inputs are loaded.
_PLACED = {}


def place_context(datasets, placement, *, device):
    """Where the context rows live while windows are gathered (research R-09, feature 004).

    `mmap` reads the store's map, as every construction always has; `memory` gathers from one
    copy in RAM, with no page fault per row; `device` keeps the rows on the model's device and
    gathers there. All three hold the same float32 rows, so every window, batch and logit is
    the same. `auto` takes `device`, then `memory`, whichever fits with room to spare, and
    `mmap` otherwise. Random windows gathered from the map cost 5.2 s per batch of 128 on
    the 19 GiB CSE-CIC-IDS2018 store, against 8 ms from RAM (L4 runtime, 2026-09-29).
    Returns the placement used; datasets of the global block construction stay on `mmap`.
    """
    if placement not in CONTEXT_PLACEMENTS:
        raise SequenceError(f"Unknown context placement {placement!r}")
    entity = [dataset for dataset in datasets if isinstance(dataset, EntitySequenceDataset)]
    if not entity:
        return "mmap"
    mapped = entity[0].mapped_features
    if placement == "mmap":
        return _assign(entity, mapped, "mmap")
    current = {dataset.placement for dataset in entity}
    if len(current) == 1 and (
        placement in current or (placement == "auto" and current != {"mmap"})
    ):
        return current.pop()
    name = str(getattr(mapped, "filename", "") or "") or None
    cached = _PLACED.get(name) if name else None
    if cached is not None and placement in ("auto", cached[0]) and _usable(cached, device):
        resolved, placed = cached
    else:
        resolved = _resolve_placement(placement, mapped.nbytes, device)
        if resolved == "mmap":
            return _assign(entity, mapped, "mmap")
        placed = _on_device(mapped, device) if resolved == "device" else np.array(mapped)
        if name:
            _PLACED[name] = (resolved, placed)
    return _assign(entity, placed, resolved)


def _assign(entity, features, placement):
    for dataset in entity:
        dataset.features, dataset.placement = features, placement
    return placement


def _usable(cached, device):
    """Whether a copy placed earlier serves `device`; a bare `cuda` is the current CUDA device.

    `torch.device("cuda") != torch.device("cuda:0")`: compared as is, the copy on `cuda:0`
    would be refused and the next dataset of the store copied again, into RAM once the device
    is full.
    """
    resolved, placed = cached
    if resolved != "device":
        return True
    wanted = torch.device(device)
    return placed.device.type == wanted.type and wanted.index in (None, placed.device.index)


def _resolve_placement(placement, nbytes, device):
    if placement != "auto":
        return placement
    target = torch.device(device)
    if target.type == "cuda":
        free, _ = torch.cuda.mem_get_info(target)
        if nbytes + DEVICE_HEADROOM <= free:
            return "device"
    available = _available_memory()
    if available is not None and nbytes + MEMORY_HEADROOM <= available:
        return "memory"
    return "mmap"


def _available_memory():
    """`MemAvailable` on Linux (the Colab runtimes); None where the kernel does not say."""
    try:
        with open("/proc/meminfo") as stream:
            for line in stream:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024
    except OSError:
        return None
    return None


def _on_device(mapped, device, rows=1 << 20):
    """Copy the map to `device` a slice at a time: never a second full copy in RAM."""
    placed = torch.empty(tuple(mapped.shape), dtype=torch.float32, device=device)
    for start in range(0, len(mapped), rows):
        placed[start : start + rows].copy_(torch.from_numpy(np.array(mapped[start : start + rows])))
    return placed


def _whole_batch(batch):
    """`__getitems__` already returns the collated `(x, y)` pair."""
    return batch


def _loader(dataset, *, batch_size, shuffle, generator=None):
    batched = {"collate_fn": _whole_batch} if hasattr(dataset, "__getitems__") else {}
    return DataLoader(
        dataset,
        batch_size=batch_size,
        shuffle=shuffle,
        drop_last=False,
        num_workers=0,
        generator=generator,
        **batched,
    )


# The inputs this process loaded last, per kind. `train` creates the run and then trains it,
# and `evaluate` visits every run of one construction: each asked for the same windows again,
# and every load of the 63 M-flow CSE-CIC-IDS2018 preparation cost ~15 min on the L4 runtime
# (2026-09-29). The first load of a request verifies the preparation's hashes; a later one is
# served only while no file of the preparation has changed size or mtime since.
_LOADED = {}


def _loaded(kind, root, request, build):
    key = (str(root.resolve()), request)
    stamp = _preparation_stamp(root)
    cached = _LOADED.get(kind)
    if cached is not None and cached[0] == key and cached[1] == stamp:
        return cached[2]
    _LOADED.pop(kind, None)  # release the previous inputs before building the next ones
    inputs = build()
    _LOADED[kind] = (key, stamp, inputs)
    return inputs


def _preparation_stamp(root):
    """Name, size and mtime of every file: a write anywhere in the preparation renews it."""
    return tuple(
        sorted(
            (path.relative_to(root).as_posix(), stat.st_size, stat.st_mtime_ns)
            for path in root.rglob("*")
            if path.is_file()
            for stat in (path.stat(),)
        )
    )


def forget_loaded_inputs():
    """Drop the inputs and placed context rows this process keeps (tests, long sessions)."""
    _LOADED.clear()
    _PLACED.clear()


def _load_dataset(root, name, *, length, stride, prepared, split_manifest):
    directory = root / name
    identities = np.load(directory / "flow_ids.npy", mmap_mode="r", allow_pickle=False)
    block_record = read_json(directory / "blocks.json")
    if block_record["blocks"] != split_manifest["blocks"][name]:
        raise SequenceError("Partition blocks disagree with the fixed split")
    index = SequenceIndex(
        identities,
        block_record["blocks"],
        metadata=iter_partition(root, name),
        length=length,
        stride=stride,
        split=name,
        preparation_id=prepared["preparation_id"],
        rank_unit_seconds=rank_unit_seconds(split_manifest),
    )
    if index.flow_ids_hash != split_manifest["partition_hashes"][name]:
        raise SequenceError("Partition identity hash mismatch")
    return SequenceDataset(
        np.load(directory / "features.npy", mmap_mode="r", allow_pickle=False),
        np.load(directory / "labels.npy", mmap_mode="r", allow_pickle=False),
        index,
    )


@dataclass(frozen=True)
class TrainingInputs:
    train: SequenceDataset
    validation: SequenceDataset
    preparation: dict

    @classmethod
    def load(cls, root, *, length, stride, train_stride=None, key="global", history="block"):
        """Train may use a coarser stride than Validation/Test (feature 003).

        Every Validation and Test flow is still classified with `stride`; a coarser
        `train_stride` only thins the (heavily overlapping) training windows. `key` and
        `history` (feature 004) pick the construction: `global` + `block` is the feature
        003 index, unchanged; `history = file` builds `entity_history_v1` over the
        preparation's context store. A repeated request in one process reuses the inputs
        (`_loaded`).
        """
        root = Path(root)
        request = (length, stride, train_stride, key, history)
        return _loaded(
            "training",
            root,
            request,
            lambda: cls._build(
                root,
                length=length,
                stride=stride,
                train_stride=train_stride,
                key=key,
                history=history,
            ),
        )

    @classmethod
    def _build(cls, root, *, length, stride, train_stride, key, history):
        prepared = verify_prepared(root)
        split_manifest = load_split(root)
        strides = {"train": stride if train_stride is None else train_stride, "validation": stride}
        if _resolve_construction(key, history):
            store = load_context_store(root, prepared, artifacts_verified=True)
            _check_finite(store.features)
            datasets = {
                name: _load_entity_dataset(
                    root,
                    name,
                    key=key,
                    length=length,
                    stride=strides[name],
                    prepared=prepared,
                    split_manifest=split_manifest,
                    store=store,
                )
                for name in ("train", "validation")
            }
            return cls(datasets["train"], datasets["validation"], prepared)
        datasets = {
            name: _load_dataset(
                root,
                name,
                length=length,
                stride=strides[name],
                prepared=prepared,
                split_manifest=split_manifest,
            )
            for name in ("train", "validation")
        }
        return cls(datasets["train"], datasets["validation"], prepared)

    def place_context(self, placement, *, device):
        return place_context((self.train, self.validation), placement, device=device)

    def loaders(self, *, batch_size, seed=None, generator=None, validation_batch_size=None):
        """Train is shuffled with `batch_size`; Validation is read in order.

        `validation_batch_size` (default: `batch_size`) never changes what is trained:
        Validation only scores a fixed model, window by window, and larger batches let the
        device score them in far fewer steps.
        """
        if validation_batch_size is None:
            validation_batch_size = batch_size
        for size in (batch_size, validation_batch_size):
            if type(size) is not int or size < 1:
                raise SequenceError("Batch size must be a positive integer")
        if generator is not None and seed is not None:
            raise SequenceError("Supply either an explicit sampler generator or its seed")
        if generator is None:
            if type(seed) is not int or not 0 <= seed < 2**32:
                raise SequenceError("A reproducible sampler seed is required")
            generator = torch.Generator(device="cpu").manual_seed(seed)
        # Separate Validation generator prevents evaluation from advancing model/Train RNG.
        validation_generator = torch.Generator(device="cpu").manual_seed(0)
        return (
            _loader(self.train, batch_size=batch_size, shuffle=True, generator=generator),
            _loader(
                self.validation,
                batch_size=validation_batch_size,
                shuffle=False,
                generator=validation_generator,
            ),
        )


@dataclass(frozen=True)
class TestInputs:
    """Test-only windows; callers must have already authorized and materialized Test."""

    test: SequenceDataset
    preparation: dict

    @classmethod
    def load(cls, root, *, length, stride, key="global", history="block"):
        root = Path(root)
        request = (length, stride, key, history)
        return _loaded(
            "test",
            root,
            request,
            lambda: cls._build(root, length=length, stride=stride, key=key, history=history),
        )

    @classmethod
    def _build(cls, root, *, length, stride, key, history):
        prepared = verify_prepared(root)
        split_manifest = load_split(root)
        if not (root / "test/labels.npy").exists():
            raise SourceError("Test has not been materialized by an authorized evaluation")
        if _resolve_construction(key, history):
            store = load_context_store(root, prepared, artifacts_verified=True)
            _check_finite(store.features)
            dataset = _load_entity_dataset(
                root,
                "test",
                key=key,
                length=length,
                stride=stride,
                prepared=prepared,
                split_manifest=split_manifest,
                store=store,
            )
            return cls(dataset, prepared)
        if not (root / "test/features.npy").exists():
            raise SourceError("Test has not been materialized by an authorized evaluation")
        dataset = _load_dataset(
            root,
            "test",
            length=length,
            stride=stride,
            prepared=prepared,
            split_manifest=split_manifest,
        )
        return cls(dataset, prepared)

    def place_context(self, placement, *, device):
        return place_context((self.test,), placement, device=device)

    def loader(self, *, batch_size):
        if type(batch_size) is not int or batch_size < 1:
            raise SequenceError("Batch size must be a positive integer")
        return _loader(self.test, batch_size=batch_size, shuffle=False)
