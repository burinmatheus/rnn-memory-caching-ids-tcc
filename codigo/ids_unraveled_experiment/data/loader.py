"""Host-history windows assembled where the features live (research.md R-11).

`HostTensors.place` transforms the admitted features once with the Train-fitted
`Preprocessor` (never refitted; its hash is checked against `targets.json`) and keeps them,
with the history index, on the device when they fit, else in host memory. The window of a
target `p` with length L is `history[target_index[p] - L + 1 : target_index[p] + 1]`, which
eligibility keeps inside the host and the block.

Loaders yield `(features [B, L, F] float32, targets [B] float32)`, the contract of the imported
`run_epoch`:
- `TrainBatches`: balanced sampling with replacement, half attack and half benign, from a
  generator seeded by (run seed, epoch), so an epoch never depends on the ones before it;
- `ValidationSample`: every eligible Validation attack plus a fixed benign sample (selection);
- `GateEvaluation`: the whole eligible Validation gate set, in order (the gate metric).
"""

import hashlib
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch

from ids_experiment.data.preprocessing import Preprocessor
from ids_unraveled_experiment.config import RETAINED_COLUMNS, UnraveledError
from ids_unraveled_experiment.data.admission import load_array, read_admission
from ids_unraveled_experiment.data.hosts import PREPROCESSOR, TARGETS, load_targets, read_targets
from ids_unraveled_experiment.data.labels import load_labels, read_labels
from ids_unraveled_experiment.data.splitting import read_assignment

# Room for activations, the optimizer and the cuDNN workspace on the device.
DEVICE_HEADROOM_BYTES = 6 * (1 << 30)
LABELLED = ("train", "validation")
TRANSFORM_ROWS = 200_000


def epoch_seed(seed, epoch):
    """The sampling seed of one epoch: distinct for every (run seed, epoch) pair."""
    digest = hashlib.sha256(f"unraveled008-sampling:{seed}:{epoch}".encode()).digest()
    return int.from_bytes(digest[:8], "big") % (2**63)


def _fits_on_device(nbytes, device):
    if torch.device(device).type != "cuda":
        return False
    free, _ = torch.cuda.mem_get_info(torch.device(device))
    return nbytes + DEVICE_HEADROOM_BYTES <= free


@dataclass
class HostTensors:
    """The transformed features and the history index, placed once per process."""

    device: str
    placement: str
    features: torch.Tensor
    history: torch.Tensor
    target_index: torch.Tensor
    positions: dict
    targets: dict
    gate: dict
    stages: dict
    signatures: dict
    max_length: int
    feature_names: list
    identity: dict

    @classmethod
    def place(cls, admitted, *, device, placement="auto"):
        if placement not in ("auto", "device", "memory"):
            raise ValueError("placement must be auto, device or memory")
        admitted = Path(admitted)
        record = read_admission(admitted)
        assignment = read_assignment(admitted, record)
        labels = read_labels(admitted, record, assignment)
        targets = read_targets(admitted, record, labels)
        preprocessor = Preprocessor.load(admitted / TARGETS / PREPROCESSOR)
        if preprocessor.state_hash != targets["preprocessor_hash"]:
            raise UnraveledError("ADMISSION_IDENTITY_MISMATCH", "The preprocessor changed")
        raw = load_array(admitted, record, "features")
        names = list(RETAINED_COLUMNS)
        features = np.empty((len(raw), len(preprocessor.feature_names)), dtype=np.float32)
        for start in range(0, len(raw), TRANSFORM_ROWS):
            features[start : start + TRANSFORM_ROWS] = preprocessor.transform(
                np.asarray(raw[start : start + TRANSFORM_ROWS]), names
            )
        arrays = load_targets(
            admitted,
            targets,
            names={"history", "target_index", *LABELLED, *(f"{p}-gate" for p in LABELLED)},
        )
        values = load_labels(admitted, labels)
        nbytes = features.nbytes + arrays["history"].nbytes + arrays["target_index"].nbytes
        resolved = (
            ("device" if _fits_on_device(nbytes, device) else "memory")
            if placement == "auto"
            else placement
        )
        storage = torch.device(device) if resolved == "device" else torch.device("cpu")
        pin = resolved == "memory" and torch.device(device).type == "cuda"

        def tensor(array):
            value = torch.from_numpy(np.ascontiguousarray(array))
            return value.pin_memory() if pin else value.to(storage)

        positions = {name: arrays[name] for name in LABELLED}
        return cls(
            device=str(device),
            placement=resolved,
            features=tensor(features),
            history=tensor(arrays["history"]),
            target_index=tensor(arrays["target_index"]),
            positions={name: torch.from_numpy(value) for name, value in positions.items()},
            targets={
                name: torch.from_numpy(values["binary"][value].astype(np.float32))
                for name, value in positions.items()
            },
            gate={name: torch.from_numpy(arrays[f"{name}-gate"]) for name in LABELLED},
            stages={name: values["stage"][value] for name, value in positions.items()},
            signatures={name: values["signature"][value] for name, value in positions.items()},
            max_length=targets["max_length"],
            feature_names=preprocessor.feature_names,
            identity={
                "admission_hash": record["admission_hash"],
                "split_hash": assignment["split_hash"],
                "labels_hash": labels["labels_hash"],
                "targets_hash": targets["targets_hash"],
                "preprocessor_hash": targets["preprocessor_hash"],
            },
        )

    def windows(self, positions, length):
        """Features `[B, L, F]` of the targets at `positions` (an int64 CPU tensor)."""
        if not 1 <= length <= self.max_length:
            raise UnraveledError("INSUFFICIENT_TARGETS", f"L={length} exceeds the eligibility")
        storage = self.features.device
        index = self.target_index[positions.to(self.target_index.device)].to(storage)
        offsets = torch.arange(1 - length, 1, dtype=torch.int64, device=storage)
        rows = self.history[(index[:, None] + offsets[None, :]).to(self.history.device)]
        return self.features[rows.to(storage)].to(torch.device(self.device))


class _Batches:
    def __init__(self, tensors, *, length, batch_size):
        if type(batch_size) is not int or batch_size < 1:
            raise ValueError("batch_size must be a positive integer")
        self.tensors = tensors
        self.length = length
        self.batch_size = batch_size

    def _yield(self, positions, targets):
        device = torch.device(self.tensors.device)
        for chosen, labels in zip(
            positions.split(self.batch_size), targets.split(self.batch_size), strict=True
        ):
            yield self.tensors.windows(chosen, self.length), labels.to(device)


class TrainBatches(_Batches):
    """`batches` balanced batches per epoch, drawn with replacement (seed, epoch)."""

    def __init__(self, tensors, *, length, batch_size, batches, seed):
        super().__init__(tensors, length=length, batch_size=batch_size)
        if batch_size % 2:
            raise ValueError("A balanced batch needs an even size")
        targets = tensors.targets["train"]
        positions = tensors.positions["train"]
        self.positive = positions[targets == 1]
        self.negative = positions[targets == 0]
        if not len(self.positive) or not len(self.negative):
            raise UnraveledError("INSUFFICIENT_TARGETS", "Train needs attack and benign targets")
        self.batches = batches
        self.seed = seed
        self.epoch = 1

    def __len__(self):
        return self.batches

    def set_epoch(self, epoch):
        self.epoch = epoch

    def target_counts(self):
        return {"positive": int(len(self.positive)), "negative": int(len(self.negative))}

    def __iter__(self):
        generator = torch.Generator(device="cpu").manual_seed(epoch_seed(self.seed, self.epoch))
        half = self.batch_size // 2
        device = torch.device(self.tensors.device)
        labels = torch.cat([torch.ones(half), torch.zeros(half)]).to(device)
        for _ in range(self.batches):
            positive = torch.randint(len(self.positive), (half,), generator=generator)
            negative = torch.randint(len(self.negative), (half,), generator=generator)
            chosen = torch.cat([self.positive[positive], self.negative[negative]])
            yield self.tensors.windows(chosen, self.length), labels


class ValidationSample(_Batches):
    """Every eligible Validation attack and `benign` benign targets drawn once (`seed`)."""

    def __init__(self, tensors, *, length, batch_size, benign, seed):
        super().__init__(tensors, length=length, batch_size=batch_size)
        targets = tensors.targets["validation"]
        positions = tensors.positions["validation"]
        attacks = torch.nonzero(targets == 1).flatten()
        benign_index = torch.nonzero(targets == 0).flatten()
        if len(benign_index) > benign:
            generator = torch.Generator(device="cpu").manual_seed(seed)
            chosen = torch.randperm(len(benign_index), generator=generator)[:benign]
            benign_index = benign_index[chosen]
        order = torch.sort(torch.cat([attacks, benign_index])).values
        self.positions = positions[order]
        self.targets = targets[order]

    def __len__(self):
        return math.ceil(len(self.positions) / self.batch_size)

    def __iter__(self):
        return self._yield(self.positions, self.targets)


class GateEvaluation(_Batches):
    """The whole eligible Validation gate set, in admitted order (prevalence preserved)."""

    def __init__(self, tensors, *, length, batch_size):
        super().__init__(tensors, length=length, batch_size=batch_size)
        mask = tensors.gate["validation"]
        self.positions = tensors.positions["validation"][mask]
        self.targets = tensors.targets["validation"][mask]
        self.stages = tensors.stages["validation"][mask.numpy()]

    def __len__(self):
        return math.ceil(len(self.positions) / self.batch_size)

    def __iter__(self):
        return self._yield(self.positions, self.targets)
