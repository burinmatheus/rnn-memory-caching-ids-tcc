"""Acquisition of the 13 CTU-13 bidirectional NetFlow files (research.md R-02).

Scenario n lives in `<base_url>CTU-Malware-Capture-Botnet-<offset + n>/<labels_directory>/`.
The directory listing must hold exactly one file matching the profile's pattern
(`capture<date>[-<k>].binetflow`); nothing else is requested (no pcap, `.biargus`,
`.binetflow.2format` or malware executable). The server publishes no hash, so the sha256 is
computed while the bytes arrive and sealed in the inventory; every later acquisition verifies
the files against it and downloads only what is missing.

The HTTP client and its retries are those of feature 008 (imported unchanged).
"""

import hashlib
import os
import re
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from ids_ctu13_experiment.config import Ctu13Error
from ids_experiment.experiments.records import (
    _read_sealed,
    _sealed,
    hash_files,
    hash_json,
    write_json,
)
from ids_unraveled_experiment.data.acquisition import (
    DOWNLOAD_ATTEMPTS,
    TRANSIENT,
    UrllibClient,
    retry_delay,
)

INVENTORY = "acquisition-inventory.json"
HREF = re.compile(r"""href=["']([^"'?#]+)["']""", re.IGNORECASE)


class ListingClient(UrllibClient):
    """The feature 008 client, plus the text of a directory listing."""

    def get_text(self, url):
        with self._open(url) as response:
            return response.read().decode("utf-8", errors="replace")


def scenario_directory(source, scenario):
    capture = source["capture_offset"] + scenario
    return f"{source['base_url']}CTU-Malware-Capture-Botnet-{capture}/{source['labels_directory']}/"


def list_scenario_file(source, scenario, client):
    """The URL and name of the one labelled bidirectional NetFlow file of `scenario`."""
    directory = scenario_directory(source, scenario)
    pattern = re.compile(source["file_pattern"])
    names = sorted(
        {
            name
            for name in (
                href.rsplit("/", 1)[-1] for href in HREF.findall(client.get_text(directory))
            )
            if pattern.fullmatch(name)
        }
    )
    if len(names) != 1:
        raise Ctu13Error(
            "SOURCE_MISMATCH", f"Scenario {scenario}: {len(names)} files match in {directory}"
        )
    return directory + names[0], names[0]


def download(url, destination, client):
    """Stream to a temporary file, hash on the way, and publish only a complete copy."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    digest, size = hashlib.sha256(), 0
    descriptor, temporary = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".part", dir=destination.parent
    )
    try:
        with os.fdopen(descriptor, "wb") as stream:
            for block in client.iter_bytes(url):
                stream.write(block)
                digest.update(block)
                size += len(block)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return size, digest.hexdigest()


def fetch(url, destination, client):
    """`download`, restarted from the beginning when the stream breaks (transient errors)."""
    sleep = getattr(client, "sleep", time.sleep)
    for attempt in range(DOWNLOAD_ATTEMPTS):
        try:
            return download(url, destination, client)
        except TRANSIENT:
            if attempt + 1 == DOWNLOAD_ATTEMPTS:
                raise
            sleep(retry_delay(None, attempt))
    raise AssertionError("unreachable")


def source_identity(inventory):
    """The content identity of an acquisition: everything but when it happened."""
    return hash_json(
        {
            "base_url": inventory["base_url"],
            "files": [
                {key: item[key] for key in ("scenario", "name", "sha256", "size")}
                for item in inventory["files"]
            ],
        }
    )


def read_inventory(root, source=None, scenarios=None):
    """The sealed inventory, checked against the profile's source and scenarios when given."""
    path = Path(root) / INVENTORY
    if not path.exists():
        raise Ctu13Error("SOURCE_MISMATCH", f"No acquisition inventory in {root}")
    inventory = _read_sealed(path, "inventory_hash")
    if inventory["source_identity"] != source_identity(inventory):
        raise Ctu13Error("SOURCE_MISMATCH", "Inventory identity does not match its files")
    if source is not None and inventory["base_url"] != source["base_url"]:
        raise Ctu13Error("SOURCE_MISMATCH", "The inventory is of another source")
    if scenarios is not None and [item["scenario"] for item in inventory["files"]] != [
        item["scenario"] for item in scenarios
    ]:
        raise Ctu13Error("SOURCE_MISMATCH", "The inventory holds other scenarios")
    return inventory


def verify_files(root, inventory):
    """Re-hash every acquired file: any difference is a different source."""
    paths = [Path(root) / item["relative_path"] for item in inventory["files"]]
    missing = [str(path) for path in paths if not path.is_file()]
    if missing:
        raise Ctu13Error("SOURCE_MISMATCH", f"Acquired files are missing: {missing[:3]}")
    for item, digest in zip(inventory["files"], hash_files(paths), strict=True):
        if digest != item["sha256"]:
            raise Ctu13Error("SOURCE_MISMATCH", f"sha256 differs: {item['relative_path']}")
    return len(paths)


def _summary(inventory, status, downloaded):
    return {
        "status": status,
        "inventory_hash": inventory["inventory_hash"],
        "source_identity": inventory["source_identity"],
        "files": len(inventory["files"]),
        "bytes": sum(item["size"] for item in inventory["files"]),
        "downloaded": downloaded,
    }


def acquire(config, destination, client=None):
    """List, download (or verify) and seal `acquisition-inventory.json`; idempotent."""
    source, scenarios = config["source"], config["scenarios"]
    destination = Path(destination)
    if (destination / INVENTORY).exists():
        inventory = read_inventory(destination, source, scenarios)
        downloaded = 0
        for item in inventory["files"]:
            local = destination / item["relative_path"]
            if not local.exists():
                fetch(item["url"], local, client or ListingClient())
                downloaded += 1
        verify_files(destination, inventory)
        return _summary(inventory, "verified", downloaded)
    client = client or ListingClient()
    files, downloaded = [], 0
    for item in scenarios:
        scenario = item["scenario"]
        url, name = list_scenario_file(source, scenario, client)
        relative = f"scenario-{scenario:02d}/{name}"
        local = destination / relative
        if local.exists():
            size, digest = local.stat().st_size, hash_files([local])[0]
        else:
            size, digest = fetch(url, local, client)
            downloaded += 1
        if not size:
            raise Ctu13Error("SOURCE_MISMATCH", f"Scenario {scenario}: empty file {url}")
        files.append(
            {
                "scenario": scenario,
                "capture": item["capture"],
                "name": name,
                "relative_path": relative,
                "url": url,
                "size": size,
                "sha256": digest,
            }
        )
    inventory = {
        "schema_version": 1,
        "base_url": source["base_url"],
        "labels_directory": source["labels_directory"],
        "file_pattern": source["file_pattern"],
        "acquired_at": datetime.now(UTC).isoformat(),
        "files": files,
    }
    inventory["source_identity"] = source_identity(inventory)
    inventory = _sealed(inventory, "inventory_hash")
    write_json(destination / INVENTORY, inventory)
    return _summary(inventory, "acquired", downloaded)
