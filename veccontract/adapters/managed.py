"""A Qdrant server process owned by the test harness, so that a test can
crash it (SIGKILL) and start it again on the same storage directory.

    srv = ManagedQdrant("/path/to/qdrant", port=6390)
    srv.start(); ...; srv.crash_restart(); ...; srv.stop()
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
import urllib.request


class ManagedQdrant:
    def __init__(self, binary: str, port: int = 6390, storage: str | None = None, log_path: str | None = None):
        self.binary = os.path.abspath(binary)
        self.port = port
        self.own_storage = storage is None
        self.storage = storage or tempfile.mkdtemp(prefix="vc_qdrant_")
        self.log_path = log_path or os.path.join(self.storage, "server.log")
        self.proc = None
        self.restarts = 0
        self.version = None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def _get(self, path: str, timeout: float = 2.0):
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        req = urllib.request.Request(self.url + path, headers={"Host": f"127.0.0.1:{self.port}"})
        return opener.open(req, timeout=timeout)

    def _env(self):
        return dict(os.environ, QDRANT__STORAGE__STORAGE_PATH=os.path.join(self.storage, "data"),
                    QDRANT__STORAGE__SNAPSHOTS_PATH=os.path.join(self.storage, "snapshots"),
                    QDRANT__SERVICE__HTTP_PORT=str(self.port), QDRANT__SERVICE__GRPC_PORT=str(self.port + 1),
                    QDRANT__TELEMETRY_DISABLED="true")

    def start(self, timeout: float = 60) -> str:
        log = open(self.log_path, "a")
        self.proc = subprocess.Popen([self.binary], env=self._env(), cwd=self.storage, stdout=log,
                                     stderr=subprocess.STDOUT)
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.proc.poll() is not None:
                raise RuntimeError(f"qdrant exited with {self.proc.returncode}; see {self.log_path}")
            try:
                self.version = json.load(self._get("/", timeout=2))["version"]
                return self.version
            except Exception:
                time.sleep(0.2)
        raise RuntimeError("qdrant did not become ready")

    def wait_collections_loaded(self, timeout: float = 60) -> None:
        """After a restart, wait until every collection answers (shards are loaded)."""
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                cols = json.load(self._get("/collections", timeout=2))["result"]["collections"]
                for c in cols:
                    self._get(f"/collections/{c['name']}", timeout=2).read()
                return
            except Exception:
                time.sleep(0.2)
        raise RuntimeError("collections did not load after restart")

    def kill(self) -> None:
        if self.proc and self.proc.poll() is None:
            if hasattr(signal, "SIGKILL"):
                self.proc.send_signal(signal.SIGKILL)
            else:
                self.proc.kill()  # Windows TerminateProcess: immediate hard kill, no shutdown/flush
            self.proc.wait(timeout=30)

    def crash_restart(self) -> None:
        self.kill()
        self.start()
        self.wait_collections_loaded()
        self.restarts += 1

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                self.kill()
        if self.own_storage:
            shutil.rmtree(self.storage, ignore_errors=True)
