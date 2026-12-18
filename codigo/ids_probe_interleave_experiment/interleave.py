"""Construction, sealed identity and checked loading of the interleaved probe (plan R-03).

The base is the feature 007 probe of L = D = 256. For each K and probe partition, three arrays are
built from it, partition by partition (a window only ever mixes pairs of its own partition):
- `distractors` int64 [P, K - 1]: other pairs of the partition, distinct, never the pair itself,
  of another host when one is left (`other_pair_avoid_same_host`);
- `distractor_positive` bool [P, K - 1]: each distractor enters as positive with probability 1/2,
  independently of the pair; the positive and the negative of a pair share them;
- `streams` uint8 [P, K * D]: the stream of every window position, 0 for the pair's own host and
  j for distractor j; a row is a seeded shuffle of D - 1 zeros and D copies of every 1..K - 1,
  followed by a 0, so every host keeps its order and the pair's target comes last.
The generator is `numpy.random.default_rng([seed, K, partition index])`, drawn in that order:
distractors, then classes, then streams. The host of a pair is the destination key of its target
row in the preparation.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from ids_experiment.experiments.records import _read_sealed, _sealed, file_hash, write_json
from ids_probe_experiment.config import PROBE_PARTITIONS
from ids_probe_experiment.data.probe import ProbeSource, load_probe
from ids_probe_interleave_experiment import config as _config
from ids_probe_interleave_experiment.config import InterleaveMismatch, ReferenceMismatch

ARRAYS = ("distractors", "distractor_positive", "streams")
OVERSAMPLING = 64


def identity_path(results_root, k):
    return Path(results_root) / f"interleave-identity-K{k}.json"


def arrays_directory(scratch, k):
    return Path(scratch) / f"probe015-K{k}"


def host_codes(source):
    """Destination group of every prepared position (-1 when the position has no destination)."""
    order, starts, _ = source.destination
    order = np.asarray(order, dtype=np.int64)
    sizes = np.diff(np.asarray(starts, dtype=np.int64))
    codes = np.full(len(source.features), -1, dtype=np.int64)
    codes[order] = np.repeat(np.arange(len(sizes), dtype=np.int64), sizes)
    return codes


def pair_hosts(codes, background_index, starts, length):
    """Host of every pair: the destination of the pair's target row (the window's last row)."""
    return codes[np.asarray(background_index, dtype=np.int64)[np.asarray(starts) + length - 1]]


def sample_distractors(rng, hosts, k):
    """K - 1 distinct other pairs per pair, of another host while one is left."""
    pairs = len(hosts)
    needed = k - 1
    result = np.empty((pairs, needed), dtype=np.int64)
    if needed == 0:
        return result
    if pairs - 1 < needed:
        raise InterleaveMismatch(f"A partition with {pairs} pairs cannot give {needed} distractors")
    for pair in range(pairs):
        chosen = []
        for candidate in rng.integers(0, pairs, size=OVERSAMPLING * needed):
            candidate = int(candidate)
            if candidate != pair and candidate not in chosen and hosts[candidate] != hosts[pair]:
                chosen.append(candidate)
                if len(chosen) == needed:
                    break
        if len(chosen) < needed:
            others = [c for c in rng.permutation(pairs).tolist() if c != pair and c not in chosen]
            different = [c for c in others if hosts[c] != hosts[pair]]
            same = [c for c in others if hosts[c] == hosts[pair]]
            chosen.extend((different + same)[: needed - len(chosen)])
        result[pair] = chosen
    return result


def sample_streams(rng, pairs, k, distance):
    """Per pair: D - 1 target positions and D per distractor, shuffled, then the target last."""
    pool = np.concatenate(
        [
            np.zeros(distance - 1, dtype=np.uint8),
            np.repeat(np.arange(1, k, dtype=np.uint8), distance),
        ]
    )
    shuffled = rng.permuted(np.tile(pool, (pairs, 1)), axis=1)
    return np.concatenate([shuffled, np.zeros((pairs, 1), dtype=np.uint8)], axis=1)


def construct(hosts, *, k, distance, seed, partition_index):
    """The three arrays of one partition (deterministic given the arguments)."""
    rng = np.random.default_rng([seed, k, partition_index])
    distractors = sample_distractors(rng, hosts, k)
    positive = rng.random(distractors.shape) < _config.POSITIVE_RATE
    streams = sample_streams(rng, len(hosts), k, distance)
    return {"distractors": distractors, "distractor_positive": positive, "streams": streams}


def _save(path, array):
    path.parent.mkdir(parents=True, exist_ok=True)
    np.save(path, array, allow_pickle=False)
    return file_hash(path)


def _composition(arrays, hosts):
    distractors, positive = arrays["distractors"], arrays["distractor_positive"]
    same = hosts[distractors] == hosts[:, None] if distractors.size else np.zeros((0, 0), bool)
    return {
        "pairs": len(hosts),
        "distractor_positive_rate": float(positive.mean()) if positive.size else None,
        "same_host_fraction": float(same.mean()) if same.size else None,
    }


def build(config, scratch, *, prepared=None, source=None, results_root=None):
    """Build and seal the interleaved arrays of the profile's K over the installed base probe."""
    data = config.to_dict()
    block, length = data["interleave"], data["probe"]["length"]
    results_root = Path(results_root or data["runtime"]["results_root"])
    base = load_probe(config, scratch, results_root)
    if source is None:
        source = ProbeSource.from_prepared(prepared)
    codes = host_codes(source)
    directory = arrays_directory(scratch, block["k"])
    hashes, composition = {}, {}
    for index, partition in enumerate(PROBE_PARTITIONS):
        index_path = Path(scratch) / "probe007-arrays" / f"background-{partition}-index.npy"
        if file_hash(index_path) != base.identity["arrays"][partition]["background_index"]:
            raise ReferenceMismatch(f"{index_path.name} differs from the feature 007 identity")
        hosts = pair_hosts(codes, np.load(index_path), base.starts[partition], length)
        arrays = construct(
            hosts,
            k=block["k"],
            distance=block["distance"],
            seed=block["seed"],
            partition_index=index,
        )
        hashes[partition] = {
            name: _save(directory / partition / f"{name}.npy", array)
            for name, array in arrays.items()
        }
        composition[partition] = _composition(arrays, hosts)
    content = {
        "schema_version": 1,
        "kind": "interleaved_probe",
        "k": block["k"],
        "distance": block["distance"],
        "length": block["k"] * block["distance"],
        "seed": block["seed"],
        "interleave": block,
        "probe": data["probe"],
        "base_identity_hash": base.identity["record_hash"],
        "arrays": hashes,
        "composition": composition,
        "feature_names": [*base.identity["feature_names"], _config.FEATURE],
        "preparation": base.identity["preparation"],
    }
    path = identity_path(results_root, block["k"])
    if path.exists():
        existing = _read_sealed(path, "record_hash")
        if {key: existing.get(key) for key in content} != content:
            raise InterleaveMismatch(
                f"{path.name} exists and differs from the rebuilt K = {block['k']} probe"
            )
        return existing
    record = _sealed({**content, "created_at": datetime.now(UTC).isoformat()}, "record_hash")
    write_json(path, record)
    return record


@dataclass
class InterleavedArrays:
    """The feature 007 base arrays and the interleaved arrays, with the interleaved identity."""

    length: int
    k: int
    distance: int
    identity: dict
    background: dict
    triggers: dict
    starts: dict
    trigger_rows: dict
    distractors: dict
    distractor_positive: dict
    streams: dict


def load_interleaved(config, scratch, results_root=None):
    """The base probe (checked by feature 007) and the interleaved arrays (checked here)."""
    data = config.to_dict()
    block = data["interleave"]
    results_root = Path(results_root or data["runtime"]["results_root"])
    base = load_probe(config, scratch, results_root)
    path = identity_path(results_root, block["k"])
    if not path.is_file():
        raise InterleaveMismatch(f"Run build-interleave first: no K = {block['k']} identity")
    identity = _read_sealed(path, "record_hash")
    if (
        identity["interleave"] != block
        or identity["probe"] != data["probe"]
        or identity["base_identity_hash"] != base.identity["record_hash"]
    ):
        raise InterleaveMismatch("The interleaved probe was built from another profile or base")
    directory = arrays_directory(scratch, block["k"])
    loaded = {name: {} for name in ARRAYS}
    for partition in PROBE_PARTITIONS:
        for name in ARRAYS:
            array_path = directory / partition / f"{name}.npy"
            if (
                not array_path.is_file()
                or file_hash(array_path) != identity["arrays"][partition][name]
            ):
                raise InterleaveMismatch(f"{partition}/{name}.npy differs from its identity")
            loaded[name][partition] = np.load(array_path, allow_pickle=False)
        pairs = len(base.starts[partition])
        shapes = (loaded["streams"][partition].shape, loaded["distractors"][partition].shape)
        if shapes != ((pairs, identity["length"]), (pairs, block["k"] - 1)):
            raise InterleaveMismatch(f"The {partition} arrays do not match the base pairs")
    return InterleavedArrays(
        length=identity["length"],
        k=block["k"],
        distance=block["distance"],
        identity=identity,
        background=base.background,
        triggers=base.triggers,
        starts=base.starts,
        trigger_rows=base.trigger_rows,
        **loaded,
    )


def require_base(results_root, length):
    """The sealed feature 007 identity of L = `length` must already be installed (`install-probe`)."""
    path = Path(results_root) / f"probe-identity-L{length}.json"
    if not path.is_file() or file_hash(path) != _config.PROBE_007_SHA256.get(length):
        raise ReferenceMismatch(f"Run install-probe first: no feature 007 probe of L = {length}")
