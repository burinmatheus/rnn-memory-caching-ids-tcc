"""Read-only local acquisition, verified downloads and conservative ZIP extraction."""

import csv
import hashlib
import shutil
import stat
import urllib.error
import urllib.request
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit
from zipfile import BadZipFile, ZipFile

import pandas as pd

from ids_experiment.data.schema import SchemaError, normalize_headers
from ids_experiment.errors import ExitCode, ExperimentError
from ids_experiment.experiments.records import file_hash, hash_files


class SourceError(ExperimentError):
    def __init__(self, message, code="SOURCE_INCOMPLETE"):
        super().__init__(code, message, ExitCode.DATA)


def flow_id(source_hash, original_row_number):
    return hashlib.sha256(f"{source_hash}:{original_row_number}".encode("ascii")).hexdigest()


def discover_csvs(root, *, expected_files=None, allow_extra_files=False):
    """CSV files under `root`; with `expected_files` the local set must match exactly.

    `allow_extra_files` admits a local source larger than the expectation and returns only
    the expected files (development subsets of a full source, feature 005); missing files
    are still an error.
    """
    root = Path(root)
    if not root.exists() or root.is_symlink():
        raise SourceError("Local source is missing or a symlink")
    files = (
        [root]
        if root.is_file() and root.suffix.lower() == ".csv"
        else (
            sorted(
                path for path in root.rglob("*") if path.is_file() and path.suffix.lower() == ".csv"
            )
            if root.is_dir()
            else []
        )
    )
    if not files or any(path.is_symlink() for path in files):
        raise SourceError("No valid local CSV source")
    base = root if root.is_dir() else root.parent
    if expected_files is not None:
        actual = {path.relative_to(base).as_posix() for path in files}
        expected = set(expected_files)
        if allow_extra_files:
            if not expected <= actual:
                raise SourceError("Local CSV set lacks files of the expected inventory")
            files = [path for path in files if path.relative_to(base).as_posix() in expected]
        elif actual != expected:
            raise SourceError("Local CSV set differs from the expected inventory")
    # Every entry into a source re-proves the set has no duplicate; ten 3-4 GB days hashed
    # one after another cost minutes on each of the five entries a preparation makes.
    hashes = hash_files(files)
    if len(set(hashes)) != len(hashes):
        raise SourceError("Duplicate file hashes would count the same source twice")
    return files


def csv_headers(path, *, encoding="utf-8-sig", schema=None):
    """The file's normalized header, read on its own (one line, no scan)."""
    return _headers(path, encoding, schema)


def _headers(path, encoding, schema=None):
    try:
        with Path(path).open(encoding=encoding, errors="strict", newline="") as stream:
            header = next(csv.reader(stream), [])
        return normalize_headers(header, schema=schema)
    except (UnicodeError, LookupError, csv.Error, SchemaError) as exc:
        raise SourceError("CSV header or encoding is invalid", "INVALID_SCHEMA") from exc


def _blank(row):
    return all(cell == "" for cell in row)


def _projection(names, columns):
    """Positions of the columns a caller asked for, or `None` for the whole row.

    Materialising all 91 string columns of a corrected CSE-CIC-IDS2018 CSV costs ~100x more
    than tokenising it, and most passes read one or two columns (a timestamp, a label). The
    projection changes nothing a scan validates -- width, blank rows and encoding are checked
    on the raw row, exactly as before -- only which columns reach the frame (feature 005).
    """
    if columns is None:
        return None
    missing = [name for name in columns if name not in names]
    if missing:
        raise SourceError(f"CSV lacks the requested columns: {sorted(missing)}", "INVALID_SCHEMA")
    return [(name, names.index(name)) for name in columns]


def _frame(rows, names, projection, offset):
    index = range(offset, offset + len(rows))
    if projection is None:
        return pd.DataFrame(rows, columns=names, index=index)
    return pd.DataFrame(
        {name: [row[position] for row in rows] for name, position in projection}, index=index
    )


def _scan_csv(path, *, chunk_rows, encoding, schema, columns=None):
    """Yield (chunk, blank_trailing_total); blank rows are only tolerated after all data."""
    names = _headers(path, encoding, schema)
    projection = _projection(names, columns)
    try:
        with Path(path).open(encoding=encoding, errors="strict", newline="") as stream:
            reader = csv.reader(stream, strict=True)
            next(reader)
            rows, offset, blank = [], 0, 0
            for row in reader:
                if len(row) != len(names):
                    raise SourceError("CSV row/header width mismatch")
                if _blank(row):
                    blank += 1
                    continue
                if blank:
                    # Data after an empty record: the file is malformed, never "cleaned".
                    raise SourceError("CSV is incomplete or malformed")
                rows.append(row)
                if len(rows) == chunk_rows:
                    yield _frame(rows, names, projection, offset), None
                    offset += len(rows)
                    rows = []
            if rows:
                yield _frame(rows, names, projection, offset), None
            yield None, blank
    except (csv.Error, UnicodeError, StopIteration) as exc:
        raise SourceError("CSV is incomplete or malformed") from exc


def iter_csv(path, *, chunk_rows=100000, encoding="utf-8-sig", schema=None, columns=None):
    if type(chunk_rows) is not int or chunk_rows < 1:
        raise SourceError("Chunk size must be a positive integer")
    for chunk, _ in _scan_csv(
        path, chunk_rows=chunk_rows, encoding=encoding, schema=schema, columns=columns
    ):
        if chunk is not None:
            yield chunk


def inspect_csv(
    path, *, encoding="utf-8-sig", chunk_rows=100000, schema=None, columns=(), observer=None
):
    """Measure the file; `observer` sees every chunk, so a caller that would otherwise re-read
    the bytes (labels, duplicate pairs) rides along on this one pass. `columns` defaults to
    none at all: counting rows never needed their values."""
    path = Path(path)
    digest = file_hash(path)
    names = _headers(path, encoding, schema)
    rows, blank = 0, 0
    for chunk, trailing in _scan_csv(
        path, chunk_rows=chunk_rows, encoding=encoding, schema=schema, columns=columns
    ):
        if chunk is not None:
            rows += len(chunk)
            if observer is not None:
                observer(chunk)
        else:
            blank = trailing
    if not rows:
        raise SourceError("Empty source CSV")
    if file_hash(path) != digest:
        raise SourceError("Source changed while reading")
    return {
        "path": path.name,
        "sha256": digest,
        "size_bytes": path.stat().st_size,
        "rows": rows,
        "rows_blank_trailing": blank,
        "encoding": encoding,
        "schema": names,
    }


def extract_zip(source, destination):
    """Validate every member before copying; never overwrite or follow symlinks."""
    source, destination = Path(source), Path(destination)
    if destination.exists():
        raise FileExistsError(destination)
    try:
        with ZipFile(source) as archive:
            members = archive.infolist()
            names = set()
            for item in members:
                name = item.filename
                path = PurePosixPath(name)
                mode = item.external_attr >> 16
                if (
                    not name
                    or path.is_absolute()
                    or ".." in path.parts
                    or "\\" in name
                    or ":" in name
                    or stat.S_ISLNK(mode)
                    or name.casefold() in names
                ):
                    raise SourceError("Unsafe or duplicate ZIP member")
                names.add(name.casefold())
                if item.flag_bits & 1:
                    raise SourceError("Encrypted source archives are not supported")
            destination.mkdir(parents=True, exist_ok=False)
            for item in members:
                output = destination.joinpath(*PurePosixPath(item.filename).parts)
                if not output.resolve().is_relative_to(destination.resolve()):
                    raise SourceError("ZIP member escapes its destination")
                if item.is_dir():
                    output.mkdir(parents=True, exist_ok=True)
                else:
                    output.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(item) as reader, output.open("xb") as writer:
                        shutil.copyfileobj(reader, writer, length=1024 * 1024)
    except BadZipFile as exc:
        raise SourceError("Input is not a complete ZIP archive (possibly HTML)") from exc
    return discover_csvs(destination)


# --- Verified download (feature 005) ---------------------------------------------------------
#
# The corrected CSE-CIC-IDS2018 archive (10.4 GB) cannot live on the researcher's disk, so the
# Colab runtime fetches it from the official URL declared in the versioned inventory. The
# download is resumable (HTTP Range), written to a `.part` file and renamed only after the
# declared size and SHA-256 match; a mismatch leaves the partial file for inspection and
# extracts nothing. No credential is ever accepted in the URL.


def _check_download_url(url):
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.netloc
        or "@" in parsed.netloc
        or any(marker in url.lower() for marker in ("token=", "key=", "secret=", "password="))
    ):
        raise SourceError("Download URL must be plain https without credentials")


def _content_length(response):
    value = response.headers.get("Content-Length")
    return int(value) if value is not None and value.isdigit() else None


def download_archive(
    url, destination, *, expected_sha256, expected_size, chunk_size=1 << 20, opener=None
):
    """Fetch `url` into `destination` (a file path), resuming a `.part` when the server allows.

    `expected_sha256` may be None on the very first acquisition (the inventory is written
    from the measured hash afterwards); `expected_size` may be None likewise. Returns the
    measured `{path, sha256, size_bytes, resumed_from}`.
    """
    _check_download_url(url)
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(destination.name + ".part")
    open_url = (opener or urllib.request.build_opener()).open
    resumed_from = partial.stat().st_size if partial.exists() else 0
    headers = {"Range": f"bytes={resumed_from}-"} if resumed_from else {}
    request = urllib.request.Request(url, headers=headers)
    try:
        response = open_url(request)
    except urllib.error.HTTPError as exc:
        if (
            exc.code == 416
            and resumed_from
            and (expected_size is None or resumed_from == expected_size)
        ):
            response = None  # the partial file is already complete
        else:
            raise SourceError(f"Download failed with HTTP {exc.code}") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise SourceError(f"Download failed: {exc}") from exc
    if response is not None:
        with response:
            if resumed_from and response.status != 206:
                resumed_from = 0  # the server ignored the range: start over
                mode = "wb"
            else:
                mode = "ab" if resumed_from else "wb"
            remaining = _content_length(response)
            with partial.open(mode) as stream:
                while True:
                    chunk = response.read(chunk_size)
                    if not chunk:
                        break
                    stream.write(chunk)
            if remaining is not None and partial.stat().st_size != resumed_from + remaining:
                raise SourceError("Download ended before the announced Content-Length")
    size = partial.stat().st_size
    if expected_size is not None and size != expected_size:
        raise SourceError(
            f"Downloaded {size} bytes, inventory declares {expected_size}; partial file kept"
        )
    digest = file_hash(partial)
    if expected_sha256 is not None and digest != expected_sha256:
        raise SourceError(
            "Downloaded archive differs from the inventoried SHA-256; partial file kept"
        )
    partial.rename(destination)
    return {
        "path": str(destination),
        "sha256": digest,
        "size_bytes": size,
        "resumed_from": resumed_from,
    }


def verify_archive(path, *, expected_sha256, expected_size=None):
    """SHA-256 (and size) of an existing archive against the inventory; returns the digest."""
    path = Path(path)
    if not path.is_file():
        raise SourceError(f"{path} is not a file")
    if expected_size is not None and path.stat().st_size != expected_size:
        raise SourceError("Archive size differs from the inventory")
    digest = file_hash(path)
    if expected_sha256 is not None and digest != expected_sha256:
        raise SourceError("Archive differs from the inventoried SHA-256")
    return digest


def persist_archive(path, directory, *, expected_sha256):
    """Copy a verified archive into `directory` (e.g. Drive) and verify the copy too."""
    path, directory = Path(path), Path(directory)
    verify_archive(path, expected_sha256=expected_sha256)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / path.name
    if target.exists():
        verify_archive(target, expected_sha256=expected_sha256)
        return {"path": str(target), "copied": False}
    temporary = target.with_name(target.name + ".copying")
    shutil.copyfile(path, temporary)
    if file_hash(temporary) != file_hash(path):
        temporary.unlink()
        raise SourceError("Archive copy is corrupt")
    temporary.rename(target)
    return {"path": str(target), "copied": True}
