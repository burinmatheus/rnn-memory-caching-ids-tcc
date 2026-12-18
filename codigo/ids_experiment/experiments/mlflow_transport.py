"""Pinned MLflow SDK adapter: loopback only, synchronous, zero hidden HTTP retries."""

import math
import os
import socket
from importlib.metadata import version
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from ids_experiment.experiments.records import write_bytes
from ids_experiment.experiments.tracking_records import TrackingConflict


class MLflowTransport:
    def __init__(self, profile):
        if version("mlflow") != "3.16.0":
            raise TrackingConflict("Tracking requires the validated MLflow 3.16.0 client")
        data = profile.to_dict()
        self.uri = data["tracking_uri"].rstrip("/")
        parsed = urlsplit(self.uri)
        addresses = socket.getaddrinfo(parsed.hostname, parsed.port, type=socket.SOCK_STREAM)
        if any(item[4][0] not in ("127.0.0.1", "::1") for item in addresses):
            raise TrackingConflict("Tracking host must resolve exclusively to loopback")
        # This adapter is constructed only inside the supervised publication process.
        for key in list(os.environ):
            if key.startswith("MLFLOW_") or key.upper() in {
                "HTTP_PROXY",
                "HTTPS_PROXY",
                "ALL_PROXY",
                "NO_PROXY",
            }:
                del os.environ[key]
        os.environ.update(
            {
                "MLFLOW_HTTP_REQUEST_MAX_RETRIES": "0",
                "MLFLOW_HTTP_REQUEST_BACKOFF_FACTOR": "0",
                "MLFLOW_HTTP_REQUEST_BACKOFF_JITTER": "0",
                "MLFLOW_HTTP_REQUEST_TIMEOUT": str(max(1, math.ceil(data["http_timeout_seconds"]))),
                "MLFLOW_ENABLE_ASYNC_LOGGING": "false",
                "MLFLOW_DISABLE_TELEMETRY": "true",
                "MLFLOW_DISABLE_AGENT_HINT": "1",
                "MLFLOW_TRACKING_URI": self.uri,
            }
        )
        from mlflow import MlflowClient
        from mlflow.entities import ViewType
        from mlflow.utils import request_utils

        original = request_utils._get_request_session
        allowed_origin = (parsed.scheme, parsed.hostname, parsed.port or 80)
        guard_identity = (allowed_origin, data["http_timeout_seconds"])

        def guarded_session(*args, **kwargs):
            session = original(*args, **kwargs)
            session.trust_env = False
            session.max_redirects = 0
            if getattr(session, "_ids_origin", None) != guard_identity:
                send = getattr(session, "_ids_unguarded_send", session.send)
                session._ids_unguarded_send = send

                def checked_send(request, **options):
                    target = urlsplit(request.url)
                    if (target.scheme, target.hostname, target.port or 80) != allowed_origin:
                        raise TrackingConflict(
                            "A tracking request attempted to leave its configured origin"
                        )
                    options["allow_redirects"] = False
                    # The SDK environment variable is integer-only; enforce the exact
                    # (possibly fractional) configured timeout on the actual request.
                    options["timeout"] = data["http_timeout_seconds"]
                    response = send(request, **options)
                    if 300 <= response.status_code < 400:
                        response.close()
                        raise TrackingConflict("Tracking redirects are prohibited")
                    return response

                session.send = checked_send
                session._ids_origin = guard_identity
            for adapter in session.adapters.values():
                if adapter.max_retries.total != 0:
                    raise TrackingConflict("MLflow transport has hidden retries enabled")
            return session

        request_utils._get_request_session = guarded_session
        self.client = MlflowClient(tracking_uri=self.uri)
        self.view_all = ViewType.ALL
        self.max_artifact_bytes = data["max_artifact_bytes"]

    def find_experiments(self, name):
        result, token = [], None
        while True:
            page = self.client.search_experiments(
                view_type=self.view_all,
                filter_string=f"name = '{name}'",
                max_results=100,
                page_token=token,
            )
            result.extend(
                {
                    "experiment_id": item.experiment_id,
                    "name": item.name,
                    "tags": item.tags,
                    "lifecycle_stage": item.lifecycle_stage,
                }
                for item in page
            )
            token = page.token
            if not token:
                return result

    def create_experiment(self, name, tags):
        return self.client.create_experiment(name, tags=tags)

    def find_runs(self, experiment_id, identity):
        clauses = [f"tags.`ids.{key}` = '{value}'" for key, value in sorted(identity.items())]
        result, token = [], None
        while True:
            page = self.client.search_runs(
                [experiment_id],
                filter_string=" AND ".join(clauses),
                run_view_type=self.view_all,
                max_results=100,
                page_token=token,
            )
            result.extend(
                {
                    "run_id": item.info.run_id,
                    "experiment_id": item.info.experiment_id,
                    "tags": item.data.tags,
                    "start_time": item.info.start_time,
                    "lifecycle_stage": item.info.lifecycle_stage,
                }
                for item in page
            )
            token = page.token
            if not token:
                return result

    def create_run(self, experiment_id, tags, start_time):
        return self.client.create_run(experiment_id, tags=tags, start_time=start_time).info.run_id

    def get_metric_history(self, run_id, key):
        # In pinned MLflow 3.16 this method consumes all REST history pages internally.
        return [
            {"key": item.key, "step": item.step, "timestamp": item.timestamp, "value": item.value}
            for item in self.client.get_metric_history(run_id, key)
        ]

    def log_metric(self, run_id, key, value, timestamp, step):
        self.client.log_metric(run_id, key, value, timestamp=timestamp, step=step, synchronous=True)

    def get_params(self, run_id):
        return self.client.get_run(run_id).data.params

    def log_param(self, run_id, key, value):
        self.client.log_param(run_id, key, value, synchronous=True)

    def _artifact_guard(self, run_id, path):
        part = PurePosixPath(path)
        if part.is_absolute() or ".." in part.parts or "\\" in path:
            raise TrackingConflict("Invalid remote artifact path")
        uri = self.client.get_run(run_id).info.artifact_uri
        parsed = urlsplit(uri)
        if (
            parsed.scheme != "mlflow-artifacts"
            or parsed.netloc
            or ".." in PurePosixPath(parsed.path).parts
        ):
            raise TrackingConflict("Artifacts must use the managed local proxy store")
        return part

    def read_artifact(self, run_id, path):
        part = self._artifact_guard(run_id, path)
        found = [
            item
            for item in self.client.list_artifacts(run_id, str(part.parent))
            if item.path == path
        ]
        if not found:
            return None
        if len(found) != 1 or found[0].is_dir or found[0].file_size > self.max_artifact_bytes:
            raise TrackingConflict("Remote artifact type or size conflicts with the allowlist")
        with TemporaryDirectory(prefix="ids-tracking-read-") as temporary:
            local = Path(self.client.download_artifacts(run_id, path, dst_path=temporary))
            if not local.resolve().is_relative_to(Path(temporary).resolve()) or local.is_symlink():
                raise TrackingConflict("Remote artifact escaped the temporary directory")
            if local.stat().st_size > self.max_artifact_bytes:
                raise TrackingConflict("Downloaded artifact exceeds its declared bound")
            return local.read_bytes()

    def log_artifact(self, run_id, path, payload):
        part = self._artifact_guard(run_id, path)
        if len(payload) > self.max_artifact_bytes:
            raise TrackingConflict("Artifact exceeds the configured upload limit")
        with TemporaryDirectory(prefix="ids-tracking-write-") as temporary:
            local = Path(temporary) / part.name
            write_bytes(local, payload)
            self.client.log_artifact(run_id, str(local), artifact_path=str(part.parent))
