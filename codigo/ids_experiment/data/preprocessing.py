"""Train-only column-wise imputation and scaling with portable numerical state."""

import io
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path

import numpy as np
from sklearn.preprocessing import StandardScaler

from ids_experiment.data.bulk import GIB, physical_memory
from ids_experiment.errors import ExitCode, ExperimentError
from ids_experiment.experiments.records import (
    file_hash,
    hash_json,
    read_json,
    write_bytes,
    write_json,
)


def _fit_block_bytes():
    """Memory for the columns copied at once while fitting: an eighth of RAM, 4 GiB at most."""
    return min(4 * GIB, physical_memory() // 8)


class PreprocessingError(ExperimentError):
    def __init__(self, message):
        super().__init__("INVALID_PREPROCESSING", message, ExitCode.DATA)


@dataclass(frozen=True)
class Preprocessor:
    input_names: tuple[str, ...]
    medians: np.ndarray
    all_missing_mask: np.ndarray
    constant_mask: np.ndarray
    scaler_mean: np.ndarray
    scaler_scale: np.ndarray
    train_flow_ids_hash: str | None = None

    def __post_init__(self):
        count = len(self.input_names)
        for name in ("medians", "all_missing_mask", "constant_mask", "scaler_mean", "scaler_scale"):
            value = getattr(self, name)
            if not isinstance(value, np.ndarray) or value.ndim != 1:
                raise PreprocessingError("Malformed preprocessing arrays")
            value.setflags(write=False)
        if any(
            len(getattr(self, key)) != count
            for key in ("medians", "all_missing_mask", "constant_mask")
        ):
            raise PreprocessingError("Preprocessing mask/input dimensions disagree")
        if (
            self.all_missing_mask.dtype != bool
            or self.constant_mask.dtype != bool
            or ((self.all_missing_mask & self.constant_mask).any())
        ):
            raise PreprocessingError("Invalid or overlapping exclusion masks")
        keep_count = int(self.keep.sum())
        if (
            not keep_count
            or len(self.scaler_mean) != keep_count
            or len(self.scaler_scale) != keep_count
        ):
            raise PreprocessingError("Empty or mismatched surviving feature schema")
        if any(
            not np.isfinite(getattr(self, key)).all()
            for key in ("medians", "scaler_mean", "scaler_scale")
        ) or ((self.scaler_scale <= 0).any()):
            raise PreprocessingError("Nonfinite statistics or invalid scaling divisor")

    @property
    def keep(self):
        return ~(self.all_missing_mask | self.constant_mask)

    @property
    def feature_names(self):
        return [name for name, keep in zip(self.input_names, self.keep, strict=True) if keep]

    def _metadata(self):
        return {
            "schema_version": 1,
            "input_names": list(self.input_names),
            "feature_names": self.feature_names,
            "medians": self.medians.tolist(),
            "all_missing_mask": self.all_missing_mask.tolist(),
            "constant_mask": self.constant_mask.tolist(),
            "scaler_mean": self.scaler_mean.tolist(),
            "scaler_scale": self.scaler_scale.tolist(),
            "train_flow_ids_hash": self.train_flow_ids_hash,
            "output_dtype": "float32",
            "invalid_policy": "nonfinite_to_missing",
            "fit_population": "unique_train_flows",
            "excluded_columns": {
                name: "all_missing_train" if absent else "constant_train"
                for name, absent, constant in zip(
                    self.input_names, self.all_missing_mask, self.constant_mask, strict=True
                )
                if absent or constant
            },
            "versions": {"numpy": version("numpy"), "scikit-learn": version("scikit-learn")},
        }

    @property
    def state_hash(self):
        return hash_json(self._metadata())

    @classmethod
    def fit(cls, train, names, *, train_flow_ids_hash=None, chunk_rows=100000):
        if (
            not isinstance(train, np.ndarray)
            or train.ndim != 2
            or train.shape[0] == 0
            or (train.shape[1] != len(names) or not names or len(set(names)) != len(names))
            or type(chunk_rows) is not int
            or chunk_rows < 1
        ):
            raise PreprocessingError("Fit requires unique named numerical Train flows [N,F]")
        count = len(names)
        medians = np.zeros(count, dtype=np.float64)
        absent = np.zeros(count, dtype=bool)
        constant = np.zeros(count, dtype=bool)
        # Exact medians need whole columns, but one column of a row-major memmap is a
        # strided read of the entire buffer: ~77 of them re-read the ~19 GB Train buffer of
        # CSE-CIC-IDS2018 once each. Columns are copied a block at a time instead, in one
        # sequential read per block; each median sees the same values in the same order.
        rows = len(train)
        width = max(1, min(count, _fit_block_bytes() // (8 * rows)))
        for first in range(0, count, width):
            last = min(count, first + width)
            block = np.empty((last - first, rows), dtype=np.float64)
            for start in range(0, rows, chunk_rows):
                end = min(rows, start + chunk_rows)
                block[:, start:end] = np.asarray(train[start:end, first:last], dtype=np.float64).T
            for index, column in enumerate(block, start=first):
                finite = column[np.isfinite(column)]
                if not finite.size:
                    absent[index] = True
                    continue
                medians[index] = np.median(finite)
                constant[index] = finite.min() == finite.max()
            del block
        keep = ~(absent | constant)
        if not keep.any():
            raise PreprocessingError("No features survive train-only exclusions")
        scaler = StandardScaler()
        for start in range(0, len(train), chunk_rows):
            values = np.array(train[start : start + chunk_rows, keep], dtype=np.float64, copy=True)
            values = np.where(np.isfinite(values), values, medians[keep])
            scaler.partial_fit(values)
        return cls(
            tuple(names),
            medians,
            absent,
            constant,
            np.array(scaler.mean_, dtype=np.float64),
            np.array(scaler.scale_, dtype=np.float64),
            train_flow_ids_hash,
        )

    def transform(self, values, names):
        if (
            tuple(names) != self.input_names
            or not isinstance(values, np.ndarray)
            or (values.ndim != 2 or values.shape[1] != len(self.input_names))
        ):
            raise PreprocessingError("Transform requires the identical ordered input schema")
        result = np.array(values[:, self.keep], dtype=np.float64, copy=True)
        result = np.where(np.isfinite(result), result, self.medians[self.keep])
        with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
            result = ((result - self.scaler_mean) / self.scaler_scale).astype(np.float32)
        if not np.isfinite(result).all():
            raise PreprocessingError("Transformed values cannot be represented as finite float32")
        return result

    def save(self, directory):
        directory = Path(directory)
        arrays = {
            key: getattr(self, key)
            for key in (
                "medians",
                "all_missing_mask",
                "constant_mask",
                "scaler_mean",
                "scaler_scale",
            )
        }
        buffer = io.BytesIO()
        np.savez(buffer, **arrays)
        path = directory / "preprocessor.npz"
        write_bytes(path, buffer.getvalue())
        record = self._metadata()
        record.update(
            {
                "preprocessing_hash": self.state_hash,
                "arrays_path": path.name,
                "arrays_sha256": file_hash(path),
            }
        )
        write_json(directory / "preprocessor.json", record)

    @classmethod
    def load(cls, directory):
        directory = Path(directory)
        try:
            record = read_json(directory / "preprocessor.json")
            if record.get("arrays_path") != "preprocessor.npz" or (
                file_hash(directory / "preprocessor.npz") != record["arrays_sha256"]
            ):
                raise PreprocessingError("Preprocessing array hash mismatch")
            metadata = {
                key: value
                for key, value in record.items()
                if key not in ("preprocessing_hash", "arrays_path", "arrays_sha256")
            }
            if (
                record.get("schema_version") != 1
                or hash_json(metadata) != record["preprocessing_hash"]
            ):
                raise PreprocessingError("Preprocessing metadata hash mismatch")
            with np.load(directory / "preprocessor.npz", allow_pickle=False) as arrays:
                state = cls(
                    tuple(record["input_names"]),
                    *[
                        arrays[key].copy()
                        for key in (
                            "medians",
                            "all_missing_mask",
                            "constant_mask",
                            "scaler_mean",
                            "scaler_scale",
                        )
                    ],
                    record["train_flow_ids_hash"],
                )
            # Validate payload consistency without fitting or accepting environment drift silently.
            if state._metadata() != metadata:
                raise PreprocessingError(
                    "Preprocessing arrays, metadata, or library versions disagree"
                )
            return state
        except (OSError, ValueError, KeyError, TypeError) as exc:
            if isinstance(exc, PreprocessingError):
                raise
            raise PreprocessingError("Missing or invalid preprocessing state") from exc
