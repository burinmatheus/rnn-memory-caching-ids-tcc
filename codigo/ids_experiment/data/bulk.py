"""Speed-only settings of the preparation: SQLite bulk loads and one process per source file.

The ten-day CSE-CIC-IDS2018 preparation ran for more than nine hours with the CPU and the
memory of the runtime nearly idle (2026-09-28): every CSV pass used one core, and every
SQLite index keyed by a SHA-256 flow id was built by 63 M random insertions through the
default 2 MB page cache and a rollback journal -- waiting on the disk, not computing.

Nothing here may change a byte of a preparation. The PRAGMAs below touch neither the file
format (the header stays in rollback mode) nor the B-tree algorithm (page layout does not
depend on when dirty pages reach the disk), and a worker writes exactly the values the
serial loop wrote, at the same positions. The worker count is a runtime choice and never
part of the configuration, whose hash binds the preparation's inputs.
"""

import multiprocessing
import os
from concurrent.futures import ProcessPoolExecutor

GIB = 1 << 30
# Per connection; the context phase holds two large ones open at the same time.
MAX_CACHE_BYTES = 8 * GIB
# Peak of one worker: a 100k-row chunk of 91 string columns plus its numeric copy, and the
# entity keys of a whole CSE-CIC-IDS2018 day (up to 7.4 M flows) on their way back.
WORKER_BYTES = 2 * GIB
# Below this much source, starting processes costs more than it saves (the fixtures).
PARALLEL_MIN_BYTES = 64 << 20
# SQLite clamps `PRAGMA threads` to its compile-time SQLITE_MAX_WORKER_THREADS (8).
MAX_SORT_THREADS = 8


def physical_memory():
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (ValueError, OSError, AttributeError):
        return 4 * GIB


def available_cpus():
    try:
        return len(os.sched_getaffinity(0))
    except AttributeError:  # macOS
        return os.cpu_count() or 1


def cache_kib():
    return min(MAX_CACHE_BYTES, physical_memory() // 6) // 1024


def bulk_settings(connection):
    """Settings for a database this process writes once, in one transaction, from scratch.

    No journal and no fsync: a preparation interrupted mid-phase discards that phase's
    files anyway (`_Resume` only adopts phases whose hashes verify), so crash safety buys
    nothing -- while the journal doubled every page written, and the `VACUUM` of the split
    index copied the whole database into it.
    """
    connection.execute("PRAGMA journal_mode=OFF")
    connection.execute("PRAGMA synchronous=OFF")
    connection.execute(f"PRAGMA cache_size=-{cache_kib()}")
    connection.execute(f"PRAGMA threads={min(available_cpus(), MAX_SORT_THREADS)}")
    return connection


def default_workers(file_sizes):
    """One process per source file, bounded by the cores and by half of the memory."""
    file_sizes = [size or 0 for size in file_sizes]
    if sum(file_sizes) < PARALLEL_MIN_BYTES:
        return 1
    by_memory = max(1, physical_memory() // 2 // WORKER_BYTES)
    return max(1, min(available_cpus(), len(file_sizes), by_memory))


def parallel_map(function, items, workers):
    """`function` over `items`, results in input order; in-process when one worker suffices.

    Worker processes are spawned, never forked: the parent holds open SQLite connections,
    which a forked child must not inherit.
    """
    items = list(items)
    workers = max(1, min(workers, len(items)))
    if workers == 1:
        yield from map(function, items)
        return
    pool = ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn"))
    try:
        yield from pool.map(function, items)
    finally:
        # A failure in one file must not wait for every other file to finish parsing.
        pool.shutdown(wait=True, cancel_futures=True)
