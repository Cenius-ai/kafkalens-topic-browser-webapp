"""Test fixtures: boot the real Sanic app against a throwaway SQLite file.

The suite drives the running application over HTTP exactly as a browser would, so it
exercises routing, middleware, auth, the repository layer and the seed together. No
network access and no external services are required; every fixture is inline.
"""

from __future__ import annotations

import http.cookiejar
import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEMO_EMAIL = "cenius@cenius.ai"
DEMO_PASSWORD = "cenius"
BOOT_TIMEOUT = 90


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Surface redirects as-is so tests can assert on the 302/303 target."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102
        return None


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class AppServer:
    """A running instance of the app plus the SQLite file it is using."""

    def __init__(self, db_path: Path, port: int, process: subprocess.Popen):
        self.db_path = db_path
        self.port = port
        self.process = process
        self.base_url = f"http://127.0.0.1:{port}"

    def stop(self) -> None:
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn


def _boot_server(db_path: Path) -> AppServer:
    port = _free_port()
    env = dict(os.environ)
    env.update(
        {
            "KAFKALENS_DB": str(db_path),
            "PORT": str(port),
            "PYTHONUNBUFFERED": "1",
            "KAFKALENS_COOKIE_SECURE": "false",
        }
    )
    process = subprocess.Popen(
        [sys.executable, "-m", "kafkalens"],
        cwd=str(PROJECT_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    base_url = f"http://127.0.0.1:{port}"
    deadline = time.time() + BOOT_TIMEOUT
    while time.time() < deadline:
        if process.poll() is not None:
            output = process.stdout.read() if process.stdout else ""
            raise RuntimeError(f"app exited during boot:\n{output}")
        try:
            with urllib.request.urlopen(base_url + "/health", timeout=1) as response:
                if response.status == 200:
                    return AppServer(db_path, port, process)
        except (urllib.error.URLError, ConnectionError, OSError, TimeoutError):
            time.sleep(0.15)
    process.kill()
    raise RuntimeError("app did not become reachable within the boot timeout")


class ApiClient:
    """Cookie-aware HTTP client used by the tests."""

    def __init__(self, base_url: str):
        self.base_url = base_url
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            _NoRedirect(), urllib.request.HTTPCookieProcessor(self.jar)
        )

    def request(
        self,
        method: str,
        path: str,
        *,
        json_body: Any = None,
        form: dict | None = None,
        headers: dict | None = None,
    ) -> tuple[int, str, Any]:
        url = self.base_url + path
        body: bytes | None = None
        request_headers = {"Accept": "text/html,application/json"}
        if json_body is not None:
            body = json.dumps(json_body).encode("utf-8")
            request_headers["Content-Type"] = "application/json"
        elif form is not None:
            body = urllib.parse.urlencode(form).encode("utf-8")
            request_headers["Content-Type"] = "application/x-www-form-urlencoded"
        if headers:
            request_headers.update(headers)
        request = urllib.request.Request(url, data=body, headers=request_headers, method=method)
        try:
            with self.opener.open(request, timeout=15) as response:
                return response.status, response.read().decode("utf-8", "replace"), response.headers
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode("utf-8", "replace"), error.headers

    def get(self, path: str, **kwargs) -> tuple[int, str, Any]:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs) -> tuple[int, str, Any]:
        return self.request("POST", path, **kwargs)

    def get_json(self, path: str) -> tuple[int, Any]:
        status, body, _ = self.get(path)
        try:
            return status, json.loads(body)
        except ValueError:
            return status, body

    def login(self, email: str = DEMO_EMAIL, password: str = DEMO_PASSWORD):
        return self.post("/api/auth/login", json_body={"email": email, "password": password})


@pytest.fixture(scope="session")
def server(tmp_path_factory) -> AppServer:
    db_dir = tmp_path_factory.mktemp("kafkalens-session")
    instance = _boot_server(db_dir / "kafkalens.db")
    yield instance
    instance.stop()


@pytest.fixture()
def client(server: AppServer) -> ApiClient:
    return ApiClient(server.base_url)


@pytest.fixture()
def auth_client(server: AppServer) -> ApiClient:
    api = ApiClient(server.base_url)
    status, _, headers = api.login()
    assert status == 200, "demo account must be able to sign in"
    assert "kafkalens_session" in headers.get("Set-Cookie", "")
    return api


@pytest.fixture()
def fresh_server(tmp_path) -> AppServer:
    """A brand-new instance with its own database, for tests that mutate data."""
    instance = _boot_server(tmp_path / "fresh.db")
    yield instance
    instance.stop()


@pytest.fixture()
def fresh_client(fresh_server: AppServer) -> ApiClient:
    api = ApiClient(fresh_server.base_url)
    status, _, _ = api.login()
    assert status == 200
    return api
