"""The tensors object of the sparse view, for the reused feature 008/009 loaders and trainer.

The interface is that of `ids_ctu13_experiment.data.tensors.HostTensors` (`device`,
`positions`, `targets`, `gate`, `stages`, `signatures`, `windows()`, `identity`), so the feature
008 batch classes and trainer, and the feature 009 gate metrics and evaluator, run unchanged.
Only the eligible gate-set targets of the view exist (every target is a gate-set flow), and the
window of a target is the `L − 1` kept entries of its host before it, then the target. In a masked
view (design 2) every entry is kept and those without real features point to one placeholder row;
the features of a masked view have one more column, `placeholder`, which is 1 only there.

The identity carries `targets_hash` = the view hash (view, rule, maximum length and target
positions), so the sparse and the ablation experiments have different scientific controls.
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
    load_targets,
    read_targets,
)
from ids_ctu13_experiment.data.labels import load_labels, read_labels
from ids_ctu13_experiment.data.partition import read_partition
from ids_ctu13_sparse_experiment.data.sparse import MASKED, build_view
from ids_experiment.data.preprocessing import Preprocessor
from ids_unraveled_experiment.data.loader import _fits_on_device

LABELLED = ("train", "validation")
TRANSFORM_ROWS = 200_000
PLACEHOLDER = "placeholder"


def load_view(admitted, *, view, test_classes=None):
    """The view of `admitted` (and, with `test_classes`, of the Test targets too)."""
    admitted = Path(admitted)
    record = read_admission(admitted)
    partition = read_partition(admitted, record)
    labels = read_labels(admitted, record, partition)
    targets = read_targets(admitted, record, labels)
    classes = load_labels(admitted, labels)
    partitions = LABELLED
    if test_classes is not None:
        classes = np.where(test_classes >= -2, np.maximum(classes, test_classes), classes)
        partitions = (*LABELLED, "test")
    arrays = load_targets(admitted, targets)
    src_host = load_array(admitted, record, "src_host", mmap=False).astype(np.int64)
    numeric = load_array(admitted, record, "numeric")
    categorical = load_array(admitted, record, "categorical", mmap=False)
    built = build_view(
        arrays,
        classes,
        src_host,
        numeric,
        categorical,
        record["dictionaries"],
        targets["gate"]["services"],
        view=view,
        max_length=targets["max_length"],
        partitions=partitions,
    )
    return {
        "record": record,
        "partition": partition,
        "labels": labels,
        "targets": targets,
        "classes": classes,
        "arrays": arrays,
        "numeric": numeric,
        "categorical": categorical,
        "view": built,
        "partitions": partitions,
    }


@dataclass
class SparseTensors:
    device: str
    placement: str
    view: str
    features: torch.Tensor
    kept_rows: torch.Tensor
    lookup: dict
    positions: dict
    targets: dict
    gate: dict
    stages: dict
    signatures: dict
    max_length: int
    feature_names: list
    identity: dict
    coverage: dict

    @classmethod
    def place(cls, admitted, *, device, view, placement="auto", test_classes=None):
        if placement not in ("auto", "device", "memory"):
            raise ValueError("placement must be auto, device or memory")
        loaded = load_view(admitted, view=view, test_classes=test_classes)
        built, arrays, targets = loaded["view"], loaded["arrays"], loaded["targets"]
        history, running, kept = arrays["history"], built["running"], built["kept"]
        max_length = targets["max_length"]
        partitions = loaded["partitions"]
        scenario = load_array(Path(admitted), loaded["record"], "scenario", mmap=False)
        # Rows a window can reach: the kept entries before each target (largest L), and targets.
        marks = np.zeros(len(kept) + 1, dtype=np.int64)
        counts = {}
        for name in partitions:
            positions = built["positions"][name]
            count = running[arrays["target_index"][positions]]
            counts[name] = count
            np.add.at(marks, count - max_length + 1, 1)
            np.add.at(marks, count, -1)
        used = np.cumsum(marks[:-1]) > 0
        real = built["real"]
        # Placeholders of a masked view never need their own row (design 2).
        rows = np.unique(
            np.concatenate(
                [history[kept[used & real]]] + [built["positions"][name] for name in partitions]
            )
        )
        compact = np.full(len(scenario), -1, dtype=np.int64)
        compact[rows] = np.arange(len(rows))
        preprocessor = Preprocessor.load(Path(admitted) / TARGETS / PREPROCESSOR)
        names = targets["preprocessor"]["input_names"]
        features = np.empty((len(rows), len(preprocessor.feature_names)), dtype=np.float32)
        record = loaded["record"]
        for start in range(0, len(rows), TRANSFORM_ROWS):
            chunk = rows[start : start + TRANSFORM_ROWS]
            raw = encode(
                loaded["numeric"][chunk],
                loaded["categorical"][chunk],
                record["dictionaries"],
                targets["vocabulary"],
            )
            features[start : start + len(chunk)] = preprocessor.transform(raw, names)
        kept_rows = compact[history[kept]]
        feature_names = list(preprocessor.feature_names)
        if view in MASKED:
            # One more column, 1 only on the placeholder row appended after the real rows.
            placeholder = np.zeros((1, features.shape[1] + 1), dtype=np.float32)
            placeholder[0, -1] = 1.0
            features = np.concatenate([np.pad(features, ((0, 0), (0, 1))), placeholder], axis=0)
            kept_rows[~real] = len(rows)
            feature_names.append(PLACEHOLDER)
        nbytes = features.nbytes + kept_rows.nbytes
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

        classes = loaded["classes"]
        positions = {name: built["positions"][name] for name in partitions}
        # Sorted (position, running count, compact row) of every target, for `_locate`.
        every = np.concatenate([positions[name] for name in partitions])
        order = np.argsort(every, kind="stable")
        lookup = {
            "positions": torch.from_numpy(every[order]),
            "counts": torch.from_numpy(np.concatenate([counts[n] for n in partitions])[order]),
            "rows": torch.from_numpy(
                np.concatenate([compact[positions[n]] for n in partitions])[order]
            ),
        }
        return cls(
            device=str(device),
            placement=resolved,
            view=view,
            features=tensor(features),
            kept_rows=tensor(kept_rows),
            lookup=lookup,
            positions={name: torch.from_numpy(positions[name]) for name in partitions},
            targets={
                name: torch.from_numpy((classes[positions[name]] == 1).astype(np.float32))
                for name in partitions
            },
            gate={name: torch.ones(len(positions[name]), dtype=torch.bool) for name in partitions},
            stages={name: scenario[positions[name]].astype(np.int64) for name in partitions},
            signatures={name: classes[positions[name]] for name in partitions},
            max_length=max_length,
            feature_names=feature_names,
            identity={
                "admission_hash": record["admission_hash"],
                "partition_hash": loaded["partition"]["partition_hash"],
                "split_hash": loaded["partition"]["partition_hash"],
                "labels_hash": loaded["labels"]["labels_hash"],
                "targets_hash": built["view_hash"],
                "preprocessor_hash": targets["preprocessor_hash"],
            },
            coverage=built["coverage"],
        )

    def _locate(self, positions):
        """(sparse running count, compact target row) of each target position."""
        positions = positions.to("cpu", torch.int64)
        table = self.lookup["positions"]
        found = torch.searchsorted(table, positions).clamp(max=len(table) - 1)
        if len(positions) and not bool((table[found] == positions).all()):
            raise Ctu13Error("INSUFFICIENT_TARGETS", "A position is not a target of the view")
        return self.lookup["counts"][found], self.lookup["rows"][found]

    def windows(self, positions, length):
        """Features `[B, L, F]`: the `L − 1` kept entries before each target, then the target."""
        if not 1 <= length <= self.max_length:
            raise Ctu13Error("INSUFFICIENT_TARGETS", f"L={length} exceeds the eligibility")
        storage = self.features.device
        counts, rows = self._locate(positions)
        target = self.features[rows.to(storage)].unsqueeze(1)
        if length > 1:
            offsets = torch.arange(1 - length, 0, dtype=torch.int64)
            index = (counts[:, None] + offsets[None, :]).to(self.kept_rows.device)
            context = self.features[self.kept_rows[index].to(storage)]
            target = torch.cat([context, target], dim=1)
        return target.to(torch.device(self.device))
