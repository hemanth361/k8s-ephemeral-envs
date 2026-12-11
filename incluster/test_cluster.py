"""Cluster-only checks: the suite really ran inside the PR namespace and reached services via cluster DNS.

Skipped outside Kubernetes (EXPECTED_NAMESPACE is only set by the Helm test Pod).
"""

import os
import socket

import pytest

SERVICES = ("auth", "catalog", "orders", "payments", "web")
EXPECTED = os.environ.get("EXPECTED_NAMESPACE", "")

pytestmark = pytest.mark.skipif(not EXPECTED, reason="not running inside the ephemeral namespace")


def test_runs_in_the_pr_namespace():
    assert os.environ.get("POD_NAMESPACE") == EXPECTED


@pytest.mark.parametrize("service", SERVICES)
def test_service_reachable_by_fqdn(client, service):
    fqdn = f"{service}.{EXPECTED}.svc.cluster.local"
    assert socket.gethostbyname(fqdn)
    r = client.get(f"http://{fqdn}:8000/health")
    assert r.status_code == 200
