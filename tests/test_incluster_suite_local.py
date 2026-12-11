"""Runs the real in-cluster suite against the five services started as local processes.

This proves the suite itself (fixtures, URLs, assertions, the strict xfail) before it is baked into
the test image; CI then runs the same files inside the PR namespace via `helm test`.
"""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
ORDER = ("auth", "catalog", "payments", "orders", "web")

pytestmark = pytest.mark.integration


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def stack():
    ports = {name: _free_port() for name in ORDER}
    urls = {name: f"http://127.0.0.1:{port}" for name, port in ports.items()}
    extra = {
        "catalog": {"TEST_MODE": "1"},
        "orders": {"AUTH_URL": urls["auth"], "CATALOG_URL": urls["catalog"], "PAYMENTS_URL": urls["payments"]},
        "web": {"AUTH_URL": urls["auth"], "CATALOG_URL": urls["catalog"], "ORDERS_URL": urls["orders"]},
    }
    procs = []
    try:
        for name in ORDER:
            env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **extra.get(name, {})}
            cmd = [
                sys.executable,
                "-m",
                "uvicorn",
                "app:app",
                "--app-dir",
                str(ROOT / "services" / name),
                "--host",
                "127.0.0.1",
                "--port",
                str(ports[name]),
                "--log-level",
                "warning",
            ]
            procs.append(subprocess.Popen(cmd, env=env))
        deadline = time.monotonic() + 30
        for name in ORDER:
            while True:
                try:
                    if httpx.get(f"{urls[name]}/health", timeout=1).status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                if time.monotonic() > deadline:
                    pytest.fail(f"{name} did not become healthy")
                time.sleep(0.2)
        yield urls
    finally:
        for p in procs:
            p.terminate()
        for p in procs:
            p.wait(timeout=10)


def _run_suite(urls: dict, *args: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **{f"{k.upper()}_URL": v for k, v in urls.items()}}
    env.pop("EXPECTED_NAMESPACE", None)
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "incluster", *args],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_suite_passes_against_a_healthy_stack(stack):
    r = _run_suite(stack)
    assert r.returncode == 0, r.stdout + r.stderr
    summary = r.stdout.strip().splitlines()[-1]
    assert "19 passed" in summary, summary
    assert "1 xfailed" in summary, summary  # the known stock-leak defect, pinned with strict xfail
    assert "6 skipped" in summary, summary  # cluster-only checks need the Helm test Pod


def test_suite_fails_when_a_service_is_down(stack):
    dead = {**stack, "payments": f"http://127.0.0.1:{_free_port()}"}
    r = _run_suite(dead, "-k", "health")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "test_health[payments] FAILED" in r.stdout or "1 failed" in r.stdout.strip().splitlines()[-1]
