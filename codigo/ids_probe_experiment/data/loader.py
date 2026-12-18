"""Batches of matched-pair windows assembled on the device (research.md R-06).

Window `w` of a partition is pair `w // 2`: the negative (`w` even) is the real background
window; the positive (`w` odd) is the same window with its first row replaced by the pair's
trigger. The iterable yields `(features [B, L, F] float32, targets [B] float32)`, the
contract of the imported `run_epoch`.
"""

import math
from dataclasses import dataclass

import numpy as np
import torch

from ids_probe_experiment.config import PROBE_PARTITIONS

# Leave room for activations, the optimizer and the cuDNN workspace on the device.
DEVICE_HEADROOM_BYTES = 6 * (1 << 30)


def _fits_on_device(arrays, device):
    if torch.device(device).type != "cuda":
        return False
    free, _ = torch.cuda.mem_get_info(torch.device(device))
    needed = sum(
        array.nbytes for group in (arrays.background, arrays.triggers) for array in group.values()
    )
    return needed + DEVICE_HEADROOM_BYTES <= free


@dataclass
class ProbeTensors:
    """The probe arrays as tensors, placed once per process and shared by every loader."""

    length: int
    device: str
    placement: str
    background: dict
    triggers: dict
    starts: dict
    trigger_rows: dict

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

        def tensor(array):
            value = torch.from_numpy(np.ascontiguousarray(array))
            return value.to(target)

        return cls(
            length=arrays.length,
            device=device,
            placement=resolved,
            background={name: tensor(arrays.background[name]) for name in PROBE_PARTITIONS},
            triggers={name: tensor(arrays.triggers[name]) for name in PROBE_PARTITIONS},
            starts={name: tensor(arrays.starts[name]) for name in PROBE_PARTITIONS},
            trigger_rows={name: tensor(arrays.trigger_rows[name]) for name in PROBE_PARTITIONS},
        )


class ProbeBatches:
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
        self.offsets = torch.arange(tensors.length, dtype=torch.int64)

    def __len__(self):
        batches = math.ceil(2 * self.pairs / self.batch_size)
        return batches if self.max_batches is None else min(batches, self.max_batches)

    def target_counts(self):
        return {"negative": self.pairs, "positive": self.pairs}

    def window_order(self):
        if self.generator is None:
            return torch.arange(2 * self.pairs, dtype=torch.int64)
        return torch.randperm(2 * self.pairs, generator=self.generator)

    def __iter__(self):
        tensors, device = self.tensors, torch.device(self.tensors.device)
        background = tensors.background[self.partition]
        triggers = tensors.triggers[self.partition]
        starts = tensors.starts[self.partition]
        rows = tensors.trigger_rows[self.partition]
        storage = background.device
        offsets = self.offsets.to(storage)
        for count, windows in enumerate(self.window_order().split(self.batch_size)):
            if self.max_batches is not None and count >= self.max_batches:
                return
            windows = windows.to(storage)
            pair = windows // 2
            positive = (windows % 2) == 1
            features = background[starts[pair][:, None] + offsets]
            first = torch.where(positive[:, None], triggers[rows[pair]], features[:, 0, :])
            features = torch.cat([first[:, None, :], features[:, 1:, :]], dim=1)
            yield features.to(device), positive.to(device=device, dtype=torch.float32)
