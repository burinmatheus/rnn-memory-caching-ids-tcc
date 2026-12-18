"""Acquisition of the Unraveled network flows at a pinned commit (research.md R-02, R-03).

The repository tree is listed through the GitLab API at the pinned commit. Only the subnet
captures are downloaded, through the API's raw-file endpoint
(`/api/v4/projects/<id>/repository/files/<path>/raw?ref=<commit>`), with the sha256 computed
while the bytes arrive and compared with the one GitLab publishes for the blob. The web
endpoint `/-/raw/<commit>/<path>` is recorded for reference only: since 2026-10-07 it answers
scripted clients with a Cloudflare challenge (HTTP 403). The gateway capture and any
unrecognized CSV stay listed in the inventory as excluded. A second run verifies the files
already present and downloads nothing.

GitLab throttles unauthenticated API clients (HTTP 429, 500 requests per window): every
request is retried with backoff, honoring `Retry-After`, and a download whose stream breaks is
restarted from the beginning.
"""

import hashlib
import http.client
import json
import os
import re
import ssl
import tempfile
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit

from ids_experiment.experiments.records import (
    _read_sealed,
    _sealed,
    hash_files,
    hash_json,
    write_json,
)
from ids_unraveled_experiment.config import UnraveledError

INVENTORY = "acquisition-inventory.json"
CHUNK_BYTES = 1 << 20
PAGE_SIZE = 100
RETRY_STATUS = frozenset({429, 500, 502, 503, 504})
TRANSIENT = (OSError, http.client.HTTPException)
DOWNLOAD_ATTEMPTS = 4
# `<day>/<capture>_Flow_labeled.csv`, or `<day>/<capture>_<day>_part_Flow_labeled.csv` when a
# capture restarted within the day (Week4_Day2: the part file holds the hours before the
# restart, the regular one the rest; disjoint in time, no repeated row).
NAME = re.compile(
    r"(?P<day>[^/]+)/(?P<capture>[A-Za-z0-9]+)(?:_(?P<part>[^/]+)_part)?_Flow_labeled\.csv"
)


def retry_delay(headers, attempt, *, ceiling=120):
    """Seconds to wait before the next attempt: `Retry-After` when given, else backoff."""
    value = (headers or {}).get("Retry-After") if headers is not None else None
    try:
        delay = float(value) if value is not None else None
    except ValueError:
        delay = None
    if delay is None or delay < 0:
        delay = 2.0**attempt
    return min(ceiling, delay)


class UrllibClient:
    """Default HTTP client: the standard library, verified TLS, bounded timeouts, retries."""

    def __init__(self, *, timeout=120, attempts=8, sleep=time.sleep):
        self.timeout = timeout
        self.attempts = attempts
        self.sleep = sleep
        self.context = ssl.create_default_context()

    def _open(self, url, method="GET"):
        if urlsplit(url).scheme != "https":
            raise UnraveledError("SOURCE_MISMATCH", "Only HTTPS sources are accepted")
        request = urllib.request.Request(
            url, method=method, headers={"User-Agent": "ids-unraveled-experiment"}
        )
        for attempt in range(self.attempts):
            try:
                return urllib.request.urlopen(request, timeout=self.timeout, context=self.context)
            except urllib.error.HTTPError as exc:
                if exc.code not in RETRY_STATUS or attempt + 1 == self.attempts:
                    raise
                delay = retry_delay(exc.headers, attempt)
            except TRANSIENT:
                if attempt + 1 == self.attempts:
                    raise
                delay = retry_delay(None, attempt)
            self.sleep(delay)
        raise AssertionError("unreachable")

    def get_json(self, url):
        with self._open(url) as response:
            headers = {key.lower(): value for key, value in response.headers.items()}
            return json.load(response), headers

    def head(self, url):
        with self._open(url, "HEAD") as response:
            return {key.lower(): value for key, value in response.headers.items()}

    def iter_bytes(self, url, chunk_size=CHUNK_BYTES):
        with self._open(url) as response:
            while block := response.read(chunk_size):
                yield block


def _endpoints(source):
    parts = urlsplit(source["repository"])
    project = quote(source["project"], safe="")
    api = f"{parts.scheme}://{parts.netloc}/api/v4/projects/{project}/repository"
    return api, source["repository"].rstrip("/")


def raw_url(source, path):
    """The API raw-file endpoint of `path` at the pinned commit (the download URL)."""
    api, _ = _endpoints(source)
    return f"{api}/files/{quote(path, safe='')}/raw?{urlencode({'ref': source['commit']})}"


def list_flow_files(source, client):
    """Every CSV under the flows directory at the pinned commit, classified (R-03)."""
    api, repository = _endpoints(source)
    commit, directory = source["commit"], source["flows_directory"]
    entries, page = [], "1"
    while page:
        query = urlencode(
            {
                "path": directory,
                "ref": commit,
                "recursive": "true",
                "per_page": PAGE_SIZE,
                "page": page,
            }
        )
        payload, headers = client.get_json(f"{api}/tree?{query}")
        if not isinstance(payload, list):
            raise UnraveledError("SOURCE_MISMATCH", "Unexpected repository tree listing")
        entries.extend(payload)
        page = headers.get("x-next-page", "")
    files = []
    for entry in entries:
        path = entry.get("path", "")
        if entry.get("type") != "blob" or not path.lower().endswith(".csv"):
            continue
        if not path.startswith(f"{directory}/"):
            raise UnraveledError("SOURCE_MISMATCH", "A listed file lies outside the directory")
        relative = path[len(directory) + 1 :]
        record = {
            "path": path,
            "relative_path": relative,
            "day": None,
            "capture": None,
            "url": raw_url(source, path),
            "web_url": f"{repository}/-/raw/{commit}/{quote(path)}",
            "status": "excluded",
            "reason": "unrecognized_name",
        }
        match = NAME.fullmatch(relative)
        if match is not None:
            capture = match["capture"]
            record.update(day=match["day"], capture=capture)
            if capture in source["captures"]:
                record.update(status="acquired", reason=None)
            elif capture in source["excluded_captures"]:
                record.update(reason="gateway_capture_nat")
            else:
                record.update(reason="capture_not_in_profile")
        files.append(record)
    files.sort(key=lambda item: item["path"])
    if not any(item["status"] == "acquired" for item in files):
        raise UnraveledError("SOURCE_MISMATCH", "No subnet capture at the pinned commit")
    return files


def download(url, destination, client, *, expected_sha256, expected_size):
    """Stream to a temporary file, hash on the way, and publish only a verified copy."""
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
        if (size, digest.hexdigest()) != (expected_size, expected_sha256):
            raise UnraveledError(
                "SOURCE_MISMATCH", f"Downloaded bytes differ from the published blob: {url}"
            )
        os.replace(temporary, destination)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return size, digest.hexdigest()


def fetch(url, destination, client, *, expected_sha256, expected_size):
    """`download`, restarted from the beginning when the stream breaks (transient errors)."""
    sleep = getattr(client, "sleep", time.sleep)
    for attempt in range(DOWNLOAD_ATTEMPTS):
        try:
            return download(
                url,
                destination,
                client,
                expected_sha256=expected_sha256,
                expected_size=expected_size,
            )
        except TRANSIENT:
            if attempt + 1 == DOWNLOAD_ATTEMPTS:
                raise
            sleep(retry_delay(None, attempt))
    raise AssertionError("unreachable")


def source_identity(inventory):
    """The content identity of an acquisition: everything but when it happened."""
    return hash_json(
        {
            key: inventory[key]
            for key in ("repository", "project", "commit", "flows_directory", "captures")
        }
        | {
            "files": [
                {key: item[key] for key in ("path", "capture", "status", "reason", "sha256")}
                for item in inventory["files"]
            ]
        }
    )


def acquired_files(inventory):
    return [item for item in inventory["files"] if item["status"] == "acquired"]


def read_inventory(root, source=None):
    """The sealed inventory, checked against the profile's source when one is given."""
    inventory = _read_sealed(Path(root) / INVENTORY, "inventory_hash")
    if inventory["source_identity"] != source_identity(inventory):
        raise UnraveledError("SOURCE_MISMATCH", "Inventory identity does not match its files")
    if source is not None and (
        any(
            inventory[key] != source[key]
            for key in ("repository", "project", "commit", "flows_directory")
        )
        or inventory["captures"] != list(source["captures"])
    ):
        raise UnraveledError("SOURCE_MISMATCH", "The inventory is of another source or captures")
    return inventory


def verify_files(root, inventory):
    """Re-hash every acquired file: any difference is a different source."""
    files = acquired_files(inventory)
    paths = [Path(root) / item["relative_path"] for item in files]
    missing = [str(path) for path in paths if not path.is_file()]
    if missing:
        raise UnraveledError("SOURCE_MISMATCH", f"Acquired files are missing: {missing[:3]}")
    for item, digest in zip(files, hash_files(paths), strict=True):
        if digest != item["sha256"]:
            raise UnraveledError("SOURCE_MISMATCH", f"sha256 differs: {item['relative_path']}")
    return len(files)


def _summary(inventory, status, downloaded):
    files = acquired_files(inventory)
    return {
        "status": status,
        "commit": inventory["commit"],
        "inventory_hash": inventory["inventory_hash"],
        "source_identity": inventory["source_identity"],
        "acquired_files": len(files),
        "excluded_files": len(inventory["files"]) - len(files),
        "bytes": sum(item["size"] for item in files),
        "downloaded": downloaded,
    }


def acquire(config, destination, client=None):
    """List, download (or verify) and seal `acquisition-inventory.json`; idempotent."""
    source = config["source"]
    destination = Path(destination)
    if (destination / INVENTORY).exists():
        inventory = read_inventory(destination, source)
        downloaded = 0
        for item in acquired_files(inventory):
            local = destination / item["relative_path"]
            if not local.exists():
                client = client or UrllibClient()
                fetch(
                    item["url"],
                    local,
                    client,
                    expected_sha256=item["sha256"],
                    expected_size=item["size"],
                )
                downloaded += 1
        verify_files(destination, inventory)
        return _summary(inventory, "verified", downloaded)
    client = client or UrllibClient()
    files = list_flow_files(source, client)
    api, _ = _endpoints(source)
    downloaded = 0
    for item in files:
        item.update(size=None, sha256=None, blob_id=None)
        if item["status"] != "acquired":
            continue
        headers = client.head(
            f"{api}/files/{quote(item['path'], safe='')}?{urlencode({'ref': source['commit']})}"
        )
        if headers.get("x-gitlab-commit-id", source["commit"]) != source["commit"]:
            raise UnraveledError("SOURCE_MISMATCH", "GitLab resolved another commit")
        expected = int(headers["x-gitlab-size"]), headers["x-gitlab-content-sha256"]
        local = destination / item["relative_path"]
        if local.exists():
            found = local.stat().st_size, hash_files([local])[0]
            if found != expected:
                raise UnraveledError(
                    "SOURCE_MISMATCH", f"A local file differs from the blob: {local}"
                )
        else:
            found = fetch(
                item["url"], local, client, expected_sha256=expected[1], expected_size=expected[0]
            )
            downloaded += 1
        item.update(size=found[0], sha256=found[1], blob_id=headers.get("x-gitlab-blob-id"))
    inventory = {
        "schema_version": 1,
        "repository": source["repository"],
        "project": source["project"],
        "commit": source["commit"],
        "flows_directory": source["flows_directory"],
        "captures": list(source["captures"]),
        "excluded_captures": list(source["excluded_captures"]),
        "acquired_at": datetime.now(UTC).isoformat(),
        "files": files,
    }
    inventory["source_identity"] = source_identity(inventory)
    inventory = _sealed(inventory, "inventory_hash")
    write_json(destination / INVENTORY, inventory)
    return _summary(inventory, "acquired", downloaded)
