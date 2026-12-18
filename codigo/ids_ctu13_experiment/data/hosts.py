"""Host histories, eligible targets, the gate set and the Train-only preprocessing (R-07 to R-09).

- **History**: every (scenario, address) host owns the admitted positions where it is either
  endpoint, in admitted order; background, `To-Botnet` and `To-Normal` flows are context. The
  layout and the functions are those of feature 008, imported unchanged.
- **Target**: a `From-*` flow (classes 0, 1, 2), in the history of its source address, which
  is the labelled host. A `From-*` flow whose source is not internal is counted, never a target.
- **Eligibility**: at least `max_length - 1` earlier flows of the host in the block; the same
  targets for every L. Test candidates are the eligible flows with an internal source, with no
  label read.
- **Gate set** (R-08): non-C&C botnet flows (class 1) and normal flows (class 0) to DNS, HTTP
  or HTTPS (protocol and destination port); C&C flows are never in it.
- **Preprocessing**: one-hot `Proto`, `Dir` and `State` with a vocabulary counted on Train flows
  only, then the imported `Preprocessor`, fitted on (at most `preprocessor_fit_rows`, evenly
  spaced) Train flows only. `preprocessor_hash` covers both.
"""

import os
import shutil
import tempfile
from pathlib import Path

import numpy as np

from ids_ctu13_experiment.config import CATEGORICAL_COLUMNS, Ctu13Error
from ids_ctu13_experiment.data.admission import FEATURE_NAMES, load_array, read_admission
from ids_ctu13_experiment.data.labels import load_labels, read_labels
from ids_ctu13_experiment.data.partition import CODES, load_partition, read_partition
from ids_experiment.data.preprocessing import Preprocessor
from ids_experiment.experiments.records import (
    _read_sealed,
    _sealed,
    file_hash,
    hash_json,
    write_json,
)
from ids_unraveled_experiment.data.hosts import (
    host_histories,
    locate,
    prior_in_block,
    target_hosts,
)

TARGETS = "targets"
RECORD = "targets.json"
PREPROCESSOR = "preprocessor"
LABELLED = ("train", "validation")
OTHER = "<other>"


def fit_vocabulary(categorical, train, dictionaries, *, limits, min_count):
    """Per column: the values seen at least `min_count` times on Train, most frequent first."""
    vocabulary = {}
    for index, name in enumerate(CATEGORICAL_COLUMNS):
        codes = categorical[train, index]
        counts = np.bincount(codes, minlength=len(dictionaries[name]))
        frequent = [code for code in np.flatnonzero(counts >= min_count)]
        frequent.sort(key=lambda code: (-counts[code], dictionaries[name][code]))
        vocabulary[name] = [dictionaries[name][code] for code in frequent[: limits[name]]]
    return vocabulary


def input_names(vocabulary):
    names = list(FEATURE_NAMES)
    for name in CATEGORICAL_COLUMNS:
        names.extend(f"{name}={value}" for value in vocabulary[name])
        names.append(f"{name}={OTHER}")
    return names


def encode(numeric, categorical, dictionaries, vocabulary):
    """The raw model inputs `[n, F_in]`: numeric columns, then one one-hot block per column."""
    blocks = [np.asarray(numeric, dtype=np.float64)]
    for index, name in enumerate(CATEGORICAL_COLUMNS):
        size = len(vocabulary[name])
        lookup = np.full(len(dictionaries[name]), size, dtype=np.int64)
        for slot, value in enumerate(vocabulary[name]):
            lookup[dictionaries[name].index(value)] = slot
        hot = np.zeros((len(numeric), size + 1), dtype=np.float64)
        hot[np.arange(len(numeric)), lookup[np.asarray(categorical[:, index])]] = 1.0
        blocks.append(hot)
    return np.concatenate(blocks, axis=1)


def preprocessor_hash(preprocessor, vocabulary):
    return hash_json({"preprocessor": preprocessor.state_hash, "vocabulary": vocabulary})


def gate_service(numeric, categorical, dictionaries, services):
    """Flows whose (protocol, destination port) is one of the gate services."""
    proto = np.array([value.lower() for value in dictionaries["Proto"]], dtype=object)
    names = proto[np.asarray(categorical[:, CATEGORICAL_COLUMNS.index("Proto")])]
    port = np.asarray(numeric[:, FEATURE_NAMES.index("Dport")])
    result = np.zeros(len(port), dtype=bool)
    for protocol, number in services:
        result |= (names == protocol) & (port == number)
    return result


def _entry(mask, eligible):
    total = int(mask.sum())
    kept = int((mask & eligible).sum())
    return {
        "flows": total,
        "eligible": kept,
        "discarded_fraction": (total - kept) / total if total else None,
    }


def _coverage(inside, values, eligible, gate, target_host):
    positive = np.isin(values, (1, 2))
    return {
        "partition_flows": int(inside.sum()),
        **_entry(inside & np.isin(values, (0, 1, 2)), eligible),
        "positive": _entry(inside & positive, eligible),
        "botnet": _entry(inside & (values == 1), eligible),
        "botnet_cc": _entry(inside & (values == 2), eligible),
        "negative": _entry(inside & (values == 0), eligible),
        "gate": {
            "positive": _entry(inside & gate & (values == 1), eligible),
            "negative": _entry(inside & gate & (values == 0), eligible),
        },
        "hosts": {
            "positive": int(len(np.unique(target_host[inside & eligible & positive]))),
            "negative": int(len(np.unique(target_host[inside & eligible & (values == 0)]))),
        },
    }


def build_targets(config, admitted):
    """Histories, eligible targets, gate flags and the Train-only preprocessing; sealed."""
    admitted = Path(admitted)
    record = read_admission(admitted)
    partition = read_partition(admitted, record)
    labels = read_labels(admitted, record, partition)
    root = admitted / TARGETS
    settings, admission = config["targets"], config["admission"]
    if (root / RECORD).exists():
        existing = read_targets(admitted, record, labels)
        if existing["max_length"] != settings["max_length"]:
            raise Ctu13Error("ADMISSION_IDENTITY_MISMATCH", "Targets of another max_length")
        return {**_summary(existing), "status": "existing"}
    if root.exists():
        raise FileExistsError(root)
    codes = load_partition(admitted, partition)
    values = load_labels(admitted, labels)
    src_host = load_array(admitted, record, "src_host", mmap=False).astype(np.int64)
    dst_host = load_array(admitted, record, "dst_host", mmap=False).astype(np.int64)
    block = load_array(admitted, record, "block", mmap=False)
    scenario = load_array(admitted, record, "scenario", mmap=False)
    numeric = load_array(admitted, record, "numeric")
    categorical = load_array(admitted, record, "categorical", mmap=False)
    dictionaries = record["dictionaries"]
    hosts = len(load_array(admitted, record, "host_scenario", mmap=False))
    history, owner, offsets = host_histories(src_host, dst_host, hosts)
    index = locate(history, owner, target_hosts(src_host, dst_host))
    prior = prior_in_block(history, owner, block, index)
    max_length = settings["max_length"]
    labelled_target = np.isin(values, (0, 1, 2))
    without_source = labelled_target & (src_host < 0)
    target = (src_host >= 0) & (labelled_target | (codes == CODES["test"]))
    eligible = target & (prior >= max_length - 1)
    gate = gate_service(numeric, categorical, dictionaries, settings["gate_services"]) & np.isin(
        values, (0, 1)
    )
    coverage, by_scenario = {}, {}
    for name in LABELLED:
        coverage[name] = _coverage(codes == CODES[name], values, eligible, gate, src_host)
    coverage["test"] = {
        **_entry((codes == CODES["test"]) & target, eligible),
        "labels_read": False,
    }
    for item in partition["scenarios"]:
        if item["role"] in LABELLED:
            by_scenario[str(item["scenario"])] = _coverage(
                scenario == item["scenario"], values, eligible, gate, src_host
            )
    coverage["by_scenario"] = by_scenario
    coverage["from_flows_without_internal_source"] = int(without_source.sum())
    for name in LABELLED:
        for kind in ("positive", "negative"):
            if not coverage[name][kind]["eligible"]:
                raise Ctu13Error("INSUFFICIENT_TARGETS", f"No eligible {kind} target in {name}")
    for kind in ("positive", "negative"):
        if not coverage["validation"]["gate"][kind]["eligible"]:
            raise Ctu13Error("INSUFFICIENT_TARGETS", f"No eligible gate {kind} in Validation")
    train = np.flatnonzero(codes == CODES["train"])
    vocabulary = fit_vocabulary(
        categorical,
        train,
        dictionaries,
        limits=admission["categorical_columns"],
        min_count=admission["min_count"],
    )
    names = input_names(vocabulary)
    fit_rows = admission["preprocessor_fit_rows"]
    if len(train) > fit_rows:
        train = train[np.unique(np.linspace(0, len(train) - 1, fit_rows).astype(np.int64))]
    matrix = encode(numeric[train], categorical[train], dictionaries, vocabulary)
    preprocessor = Preprocessor.fit(
        matrix,
        names,
        train_flow_ids_hash=hash_json({"partition_hash": partition["partition_hash"]}),
        chunk_rows=admission["chunk_rows"],
    )
    del matrix
    staging = Path(tempfile.mkdtemp(prefix=f".{TARGETS}.partial-", dir=admitted))
    try:
        arrays = {
            "history": history,
            "offsets": offsets,
            "target_index": index,
            "prior_in_block": prior,
        }
        for name in ("train", "validation", "test"):
            positions = np.flatnonzero((codes == CODES[name]) & eligible)
            arrays[name] = positions
            if name in LABELLED:
                arrays[f"{name}-gate"] = gate[positions]
        entries = {}
        for name, array in arrays.items():
            np.save(staging / f"{name}.npy", array, allow_pickle=False)
            entries[name] = {"path": f"{name}.npy", "sha256": file_hash(staging / f"{name}.npy")}
        preprocessor.save(staging / PREPROCESSOR)
        targets = _sealed(
            {
                "schema_version": 1,
                "admission_hash": record["admission_hash"],
                "partition_hash": partition["partition_hash"],
                "labels_hash": labels["labels_hash"],
                "max_length": max_length,
                "eligibility": "at least max_length - 1 earlier flows of the host in the block",
                "target": "From-* flows (classes 0, 1, 2) in the history of their source",
                "gate": {
                    "services": settings["gate_services"],
                    "positive": "botnet without C&C (class 1)",
                    "negative": "normal (class 0)",
                },
                "vocabulary": vocabulary,
                "preprocessor_hash": preprocessor_hash(preprocessor, vocabulary),
                "preprocessor": {
                    "path": PREPROCESSOR,
                    "state_hash": preprocessor.state_hash,
                    "fit_partition": "train",
                    "fit_rows": int(len(train)),
                    "input_names": names,
                    "feature_names": preprocessor.feature_names,
                    "features": len(preprocessor.feature_names),
                },
                "history": {
                    "hosts": hosts,
                    "entries": int(len(history)),
                    "flows_in_two_histories": int(len(history) - len(src_host)),
                },
                "coverage": coverage,
                "arrays": entries,
            },
            "targets_hash",
        )
        write_json(staging / RECORD, targets)
        os.rename(staging, root)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return {**_summary(targets), "status": "built"}


def _summary(targets):
    return {
        "targets_hash": targets["targets_hash"],
        "preprocessor_hash": targets["preprocessor_hash"],
        "features": targets["preprocessor"]["features"],
        "max_length": targets["max_length"],
        "coverage": targets["coverage"],
    }


def read_targets(admitted, record=None, labels=None):
    admitted = Path(admitted)
    record = record or read_admission(admitted)
    labels = labels or read_labels(admitted, record)
    path = admitted / TARGETS / RECORD
    if not path.exists():
        raise Ctu13Error("ADMISSION_IDENTITY_MISMATCH", "Targets are not built yet")
    targets = _read_sealed(path, "targets_hash")
    if (
        targets["admission_hash"] != record["admission_hash"]
        or targets["labels_hash"] != labels["labels_hash"]
    ):
        raise Ctu13Error("ADMISSION_IDENTITY_MISMATCH", "Targets of another admission")
    preprocessor = Preprocessor.load(admitted / TARGETS / PREPROCESSOR)
    if preprocessor_hash(preprocessor, targets["vocabulary"]) != targets["preprocessor_hash"]:
        raise Ctu13Error("ADMISSION_IDENTITY_MISMATCH", "The preprocessor changed")
    return targets


def load_targets(admitted, targets, names=None):
    result = {}
    for name, entry in targets["arrays"].items():
        if names is not None and name not in names:
            continue
        path = Path(admitted) / TARGETS / entry["path"]
        if file_hash(path) != entry["sha256"]:
            raise Ctu13Error("ADMISSION_IDENTITY_MISMATCH", f"Target array changed: {name}")
        result[name] = np.load(path, allow_pickle=False)
    return result
