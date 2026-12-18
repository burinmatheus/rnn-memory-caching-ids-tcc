"""Interleaved windows assembled on the device, batch by batch (plan R-04).

Window `w` of a partition is pair `w // 2`, the negative when `w` is even and the positive when odd,
as in feature 007. Stream 0 of a window is the pair's own window (positive or negative with the
window), stream j its distractor j (positive or negative as drawn). At every position, the stream
comes from `streams`; the offset inside the stream is the running count of that stream; the row is
`starts[source pair] + offset`; the first row of a positive stream is its source pair's trigger; and
a last column marks stream 0. The iterable yields `(features [B, K * D, F + 1], targets [B])`, the
contract of the imported `run_epoch`.
"""

import math
from dataclasses import dataclass

import numpy as np
import torch

from ids_probe_experiment.config import PROBE_PARTITIONS
from ids_probe_experiment.data.loader import DEVICE_HEADROOM_BYTES


def _fits_on_device(arrays, device):
    if torch.device(device).type != "cuda":
        return False
    free, _ = torch.cuda.mem_get_info(torch.device(device))
    groups = (arrays.background, arrays.triggers, arrays.streams, arrays.distractors)
    needed = sum(array.nbytes for group in groups for array in group.values())
    return needed + DEVICE_HEADROOM_BYTES <= free


@dataclass
class InterleavedTensors:
    """The base and interleaved arrays as tensors, placed once per process."""

    length: int
    k: int
    device: str
    placement: str
    background: dict
    triggers: dict
    starts: dict
    trigger_rows: dict
    distractors: dict
    distractor_positive: dict
    streams: dict

    @classmethod
    def place(cls, arrays, *, device, placement="auto"):
        if placement not in ("auto", "device", "memory"):
            raise ValueError("placement must be auto, device or memory")
        resolved = (
            ("device" if _fits_on_device(arrays, device) else "memory")
            if placement == "auto"
            else placement
        )
        target = torch.device(device) if resolved == "device" else torch.device("cpu")

        def tensors(group):
            return {
                name: torch.from_numpy(np.ascontiguousarray(group[name])).to(target)
                for name in PROBE_PARTITIONS
            }

        return cls(
            length=arrays.length,
            k=arrays.k,
            device=device,
            placement=resolved,
            background=tensors(arrays.background),
            triggers=tensors(arrays.triggers),
            starts=tensors(arrays.starts),
            trigger_rows=tensors(arrays.trigger_rows),
            distractors=tensors(arrays.distractors),
            distractor_positive=tensors(arrays.distractor_positive),
            streams=tensors(arrays.streams),
        )


def assemble(tensors, partition, windows):
    """Features `[B, K * D, F + 1]` and the stream of every position `[B, K * D]`."""
    background = tensors.background[partition]
    triggers = tensors.triggers[partition]
    starts = tensors.starts[partition]
    rows_of_triggers = tensors.trigger_rows[partition]
    pair = windows // 2
    positive = (windows % 2) == 1
    streams = tensors.streams[partition][pair].long()
    sources = torch.cat([pair[:, None], tensors.distractors[partition][pair]], dim=1)
    positives = torch.cat([positive[:, None], tensors.distractor_positive[partition][pair]], dim=1)
    one_hot = torch.nn.functional.one_hot(streams, tensors.k)
    offsets = (one_hot.cumsum(dim=1) - 1).gather(2, streams[..., None]).squeeze(2)
    source = sources.gather(1, streams)
    features = background[starts[source] + offsets]
    trigger = (offsets == 0) & positives.gather(1, streams)
    features[trigger] = triggers[rows_of_triggers[source[trigger]]]
    marker = (streams == 0).to(features.dtype)[..., None]
    return torch.cat([features, marker], dim=2), streams


class InterleavedBatches:
    """Shuffled when given a generator (one permutation per pass), else in index order."""

    def __init__(self, tensors, partition, *, batch_size, generator=None, max_batches=None):
        if type(batch_size) is not int or batch_size < 1:
            raise ValueError("batch_size must be a positive integer")
        self.tensors = tensors
        self.partition = partition
        self.batch_size = batch_size
        self.generator = generator
        self.max_batches = max_batches
        self.pairs = len(tensors.starts[partition])

    def __len__(self):
        batches = math.ceil(2 * self.pairs / self.batch_size)
        return batches if self.max_batches is None else min(batches, self.max_batches)

    def target_counts(self):
        return {"negative": self.pairs, "positive": self.pairs}

    def window_order(self):
        if self.generator is None:
            return torch.arange(2 * self.pairs, dtype=torch.int64)
        return torch.randperm(2 * self.pairs, generator=self.generator)

    def batches(self):
        """`(windows, features, streams, targets)` per batch, on the storage device."""
        storage = self.tensors.background[self.partition].device
        for count, windows in enumerate(self.window_order().split(self.batch_size)):
            if self.max_batches is not None and count >= self.max_batches:
                return
            windows = windows.to(storage)
            features, streams = assemble(self.tensors, self.partition, windows)
            yield windows, features, streams, ((windows % 2) == 1).to(torch.float32)

    def __iter__(self):
        device = torch.device(self.tensors.device)
        for _, features, _, targets in self.batches():
            yield features.to(device), targets.to(device)
