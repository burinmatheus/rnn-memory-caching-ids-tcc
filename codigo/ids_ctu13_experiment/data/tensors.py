"""Host-history windows for the feature 008 batch classes (research.md R-01).

`TrainBatches`, `ValidationSample` and `GateEvaluation` of feature 008 are imported unchanged:
they read a tensors object through `device`, `positions`, `targets`, `gate`, `stages` and
`windows()`. This is that object for the CTU-13 admission:
- only the rows that some eligible Train or Validation window can reach are encoded (one-hot
  with the Train vocabulary) and transformed with the Train-fitted `Preprocessor`, never
  refitted (its hash is checked against `targets.json`);
- `stages` holds each target's scenario, so the gate metrics report Recall per scenario;
- the identity carries `split_hash` = `partition_hash` (the partition by scenario is this
  feature's split), the key the imported trainer records.
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch

from ids_ctu13_experiment.config import Ctu13Error
from ids_ctu13_experiment.data.admission import load_array, read_admission
from ids_ctu13_experiment.data.hosts import (
    PREPROCESSOR,
    TARGETS,
    encode,
    gate_service,
    load_targets,
    read_targets,
)
from ids_ctu13_experiment.data.labels import load_labels, read_labels
from ids_ctu13_experiment.data.partition import read_partition
from ids_experiment.data.preprocessing import Preprocessor
from ids_unraveled_experiment.data.loader import _fits_on_device

LABELLED = ("train", "validation")
TRANSFORM_ROWS = 200_000


def reachable_rows(history, target_index, positions, max_length):
    """Admitted positions inside the window of any target (largest L), sorted."""
    marks = np.zeros(len(history) + 1, dtype=np.int64)
    index = target_index[positions]
    np.add.at(marks, index - max_length + 1, 1)
    np.add.at(marks, index + 1, -1)
    used = np.cumsum(marks[:-1]) > 0
    return np.unique(history[used])


@dataclass
class HostTensors:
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
    def place(cls, admitted, *, device, placement="auto", test_classes=None):
        """`test_classes` (stage-2 evaluation only): the Test labels read by the evaluator; the
        Test targets are then the eligible Test flows of class 0, 1 or 2."""
        if placement not in ("auto", "device", "memory"):
            raise ValueError("placement must be auto, device or memory")
        admitted = Path(admitted)
        record = read_admission(admitted)
        partition = read_partition(admitted, record)
        labels = read_labels(admitted, record, partition)
        targets = read_targets(admitted, record, labels)
        preprocessor = Preprocessor.load(admitted / TARGETS / PREPROCESSOR)
        classes = load_labels(admitted, labels)
        arrays = load_targets(admitted, targets)
        scenario = load_array(admitted, record, "scenario", mmap=False)
        numeric = load_array(admitted, record, "numeric")
        categorical = load_array(admitted, record, "categorical")
        names = targets["preprocessor"]["input_names"]
        partitions = LABELLED
        if test_classes is not None:
            classes = np.where(test_classes >= -2, np.maximum(classes, test_classes), classes)
            candidates = arrays["test"]
            arrays["test"] = candidates[np.isin(test_classes[candidates], (0, 1, 2))]
            partitions = (*LABELLED, "test")
        positions = np.concatenate([arrays[name] for name in partitions])
        rows = reachable_rows(
            arrays["history"], arrays["target_index"], positions, targets["max_length"]
        )
        compact = np.full(len(scenario), -1, dtype=np.int64)
        compact[rows] = np.arange(len(rows))
        features = np.empty((len(rows), len(preprocessor.feature_names)), dtype=np.float32)
        for start in range(0, len(rows), TRANSFORM_ROWS):
            chunk = rows[start : start + TRANSFORM_ROWS]
            raw = encode(
                numeric[chunk], categorical[chunk], record["dictionaries"], targets["vocabulary"]
            )
            features[start : start + len(chunk)] = preprocessor.transform(raw, names)
        history = compact[arrays["history"]]
        nbytes = features.nbytes + history.nbytes + arrays["target_index"].nbytes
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

        return cls(
            device=str(device),
            placement=resolved,
            features=tensor(features),
            history=tensor(history),
            target_index=tensor(arrays["target_index"]),
            positions={name: torch.from_numpy(arrays[name]) for name in partitions},
            targets={
                name: torch.from_numpy(np.isin(classes[arrays[name]], (1, 2)).astype(np.float32))
                for name in partitions
            },
            gate={
                name: torch.from_numpy(arrays[f"{name}-gate"])
                if name in LABELLED
                else torch.from_numpy(
                    gate_service(
                        numeric[arrays[name]],
                        categorical[arrays[name]],
                        record["dictionaries"],
                        targets["gate"]["services"],
                    )
                    & np.isin(classes[arrays[name]], (0, 1))
                )
                for name in partitions
            },
            stages={name: scenario[arrays[name]].astype(np.int64) for name in partitions},
            signatures={name: classes[arrays[name]] for name in partitions},
            max_length=targets["max_length"],
            feature_names=preprocessor.feature_names,
            identity={
                "admission_hash": record["admission_hash"],
                "partition_hash": partition["partition_hash"],
                "split_hash": partition["partition_hash"],
                "labels_hash": labels["labels_hash"],
                "targets_hash": targets["targets_hash"],
                "preprocessor_hash": targets["preprocessor_hash"],
            },
        )

    def windows(self, positions, length):
        """Features `[B, L, F]` of the targets at `positions` (an int64 CPU tensor)."""
        if not 1 <= length <= self.max_length:
            raise Ctu13Error("INSUFFICIENT_TARGETS", f"L={length} exceeds the eligibility")
        storage = self.features.device
        index = self.target_index[positions.to(self.target_index.device)].to(storage)
        offsets = torch.arange(1 - length, 1, dtype=torch.int64, device=storage)
        rows = self.history[(index[:, None] + offsets[None, :]).to(self.history.device)]
        return self.features[rows.to(storage)].to(torch.device(self.device))
