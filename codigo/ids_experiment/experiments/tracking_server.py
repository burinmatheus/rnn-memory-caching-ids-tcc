"""Foreground, local-only MLflow lifecycle with persistent destination identity."""

import fcntl
import os
import signal
import socket
import subprocess
import sys
import time
import uuid
from importlib.metadata import version
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener

from ids_experiment.errors import ExitCode, ExperimentError
from ids_experiment.experiments.records import append_jsonl, read_json, write_json
from ids_experiment.experiments.tracking_records import TrackingDestination, require_ignored


class ServerError(ExperimentError):
    def __init__(self, message):
        super().__init__("TRACKING_SERVER_ERROR", message, ExitCode.TRACKING_PENDING)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        raise ServerError("Tracking redirects are prohibited")


def process_terminated(identity):
    if identity is None:
        return True
    # Absence of both the launcher-owned session/group and its original PID is
    # conservative evidence. PID/group reuse blocks recovery; it never authorizes it.
    for probe, identifier in (
        (os.killpg, identity["process_group_id"]),
        (os.kill, identity["pid"]),
    ):
        try:
            probe(identifier, 0)
            return False
        except ProcessLookupError:
            continue
        except PermissionError:
            return False
    return True


def _process_identity(pid, boot_id):
    return {
        "pid": pid,
        "process_group_id": pid,
        "server_boot_id": boot_id,
        "observed_started_at_ms": int(time.time() * 1000),
    }


def server_environment():
    blocked = {"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"}
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("MLFLOW_") and key.upper() not in blocked
    }
    env.update(
        {
            "MLFLOW_DISABLE_TELEMETRY": "true",
            "MLFLOW_DISABLE_AGENT_HINT": "1",
            "MLFLOW_ENABLE_ASYNC_LOGGING": "false",
        }
    )
    return env


class LocalServer:
    def __init__(self, profile, *, readiness_timeout=45):
        self.profile = profile
        self.data = profile.to_dict()
        self.destination = None
        self.process = None
        self._lock = None
        self._startup_lock = None
        self._log = None
        self.server_boot_id = None
        self.readiness_timeout = readiness_timeout

    def __enter__(self):
        data = self.data
        if version("mlflow") != "3.16.0":
            raise ServerError("The launcher requires the validated MLflow 3.16.0 lock")
        require_ignored(Path(data["storage_root"]).resolve() / "destination.json")
        self.destination = TrackingDestination.initialize(self.profile)
        lock_path = self.destination.root / "server.lock"
        descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        self._lock = os.fdopen(descriptor, "a+b")
        try:
            fcntl.flock(self._lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            self._lock.close()
            self._lock = None
            raise ServerError("A launcher already owns this destination") from exc
        try:
            descriptor = os.open(
                self.destination.root / "writer.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600
            )
            self._startup_lock = os.fdopen(descriptor, "a+b")
            try:
                fcntl.flock(self._startup_lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ServerError(
                    "Cannot start a new server boot during publication or benchmark"
                ) from exc
            record = read_json(self.destination.root / "destination.json")
            previous = record.get("server")
            if previous and previous.get("status") != "stopped":
                identities = previous.get("processes", [])
                if not identities or not all(process_terminated(item) for item in identities):
                    raise ServerError("Previous server termination has not been proved")
                previous.update(
                    status="stopped",
                    ended_at_ms=int(time.time() * 1000),
                    termination_proof="recorded_process_identities_terminated",
                )
                append_jsonl(
                    self.destination.root / "server-history.jsonl", {"event": "stop", **previous}
                )
                record["server"] = previous
                write_json(self.destination.root / "destination.json", record, overwrite=True)
            parsed = urlsplit(data["tracking_uri"])
            port = parsed.port or 80
            with socket.socket() as probe:
                # A stopped server can leave TIME_WAIT sockets. Reuse that state,
                # but never share a live listening port with another process.
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                probe.bind(("127.0.0.1", port))
                probe.listen(1)
            self.server_boot_id = uuid.uuid4().hex
            self._log = (self.destination.root / f"server-{self.server_boot_id}.log").open("xb")
            command = [
                sys.executable,
                "-m",
                "mlflow",
                "server",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--workers",
                "1",
                "--backend-store-uri",
                f"sqlite:///{record['database_path']}",
                "--serve-artifacts",
                "--default-artifact-root",
                "mlflow-artifacts:/",
                "--artifacts-destination",
                record["artifacts_path"],
                "--allowed-hosts",
                f"127.0.0.1:{port},localhost:{port}",
                "--cors-allowed-origins",
                f"http://127.0.0.1:{port},http://localhost:{port}",
                "--x-frame-options",
                "DENY",
            ]
            self.process = subprocess.Popen(
                command,
                cwd=self.destination.root,
                env=server_environment(),
                stdout=self._log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            server = {
                "server_boot_id": self.server_boot_id,
                "status": "starting",
                "tracking_uri": data["tracking_uri"],
                "pid": self.process.pid,
                "processes": [_process_identity(self.process.pid, self.server_boot_id)],
                "started_at_ms": int(time.time() * 1000),
                "ended_at_ms": None,
                "termination_proof": None,
            }
            record["server"] = server
            write_json(self.destination.root / "destination.json", record, overwrite=True)
            append_jsonl(
                self.destination.root / "server-history.jsonl", {"event": "start", **server}
            )
            opener = build_opener(ProxyHandler({}), NoRedirect())
            deadline = time.monotonic() + self.readiness_timeout
            while time.monotonic() < deadline:
                if self.process.poll() is not None:
                    raise ServerError(
                        "Managed MLflow server exited before readiness; inspect its local log"
                    )
                try:
                    with opener.open(
                        data["tracking_uri"].rstrip("/") + "/health", timeout=1
                    ) as response:
                        if response.status == 200:
                            break
                except (URLError, TimeoutError, OSError):
                    time.sleep(0.1)
            else:
                raise ServerError("Managed MLflow server did not become ready within its deadline")
            server["status"] = "running"
            self.destination.bind_new_backend()
            record["backend_initialized"] = True
            record["server"] = server
            write_json(self.destination.root / "destination.json", record, overwrite=True)
            append_jsonl(
                self.destination.root / "server-history.jsonl", {"event": "ready", **server}
            )
            self.destination = TrackingDestination(self.destination.root, record)
            fcntl.flock(self._startup_lock.fileno(), fcntl.LOCK_UN)
            self._startup_lock.close()
            self._startup_lock = None
            return self
        except BaseException:
            self.close()
            raise

    def close(self):
        try:
            if self.process is not None:
                record_path = self.destination.root / "destination.json"
                record = read_json(record_path)
                server = record["server"]
                if server["server_boot_id"] != self.server_boot_id:
                    raise ServerError(
                        "Refuse to alter lifecycle metadata of a different server boot"
                    )
                identities = server["processes"]
                if self.process.poll() is None:
                    # This group was created by this launcher; never signal a discovered external PID.
                    os.killpg(self.process.pid, signal.SIGTERM)
                    try:
                        self.process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(self.process.pid, signal.SIGKILL)
                        self.process.wait(timeout=5)
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline and not all(
                    process_terminated(p) for p in identities
                ):
                    time.sleep(0.05)
                proved = all(process_terminated(p) for p in identities)
                server.update(
                    status="stopped" if proved else "termination_unverified",
                    processes=identities,
                    ended_at_ms=int(time.time() * 1000),
                    termination_proof="owned_processes_terminated" if proved else None,
                )
                record["server"] = server
                write_json(record_path, record, overwrite=True)
                append_jsonl(
                    self.destination.root / "server-history.jsonl", {"event": "stop", **server}
                )
                self.destination = TrackingDestination(self.destination.root, record)
        finally:
            if self.process is not None and self.process.poll() is None:
                # Also clean up our child if an I/O error prevented lifecycle recording.
                os.killpg(self.process.pid, signal.SIGKILL)
                self.process.wait(timeout=5)
            self.process = None
            if self._startup_lock is not None:
                fcntl.flock(self._startup_lock.fileno(), fcntl.LOCK_UN)
                self._startup_lock.close()
                self._startup_lock = None
            if self._log is not None:
                self._log.close()
                self._log = None
            if self._lock is not None:
                fcntl.flock(self._lock.fileno(), fcntl.LOCK_UN)
                self._lock.close()
                self._lock = None

    def __exit__(self, *exc):
        self.close()
