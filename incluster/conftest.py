"""Fixtures for the in-cluster suite.

Inside the cluster every service is reached by its Service name (http://auth:8000, ...).
Outside it, *_URL environment variables point the same suite at any other deployment.
"""

import os

import httpx
import pytest

SERVICES = ("auth", "catalog", "orders", "payments", "web")
DEMO = {"email": "demo@qualitygate.dev", "password": "Passw0rd!"}  # seeded demo user, not a secret
ADMIN = {"email": "admin@qualitygate.dev", "password": "Adm1n!"}  # seeded demo user, not a secret


@pytest.fixture(scope="session")
def urls() -> dict[str, str]:
    return {s: os.environ.get(f"{s.upper()}_URL", f"http://{s}:8000").rstrip("/") for s in SERVICES}


@pytest.fixture(scope="session")
def client():
    with httpx.Client(timeout=5.0) as c:
        yield c


def _login(client: httpx.Client, url: str, creds: dict) -> str:
    r = client.post(f"{url}/login", json=creds)
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture
def demo_auth(client, urls) -> dict[str, str]:
    return {"Authorization": f"Bearer {_login(client, urls['auth'], DEMO)}"}


@pytest.fixture
def admin_auth(client, urls) -> dict[str, str]:
    return {"Authorization": f"Bearer {_login(client, urls['auth'], ADMIN)}"}


@pytest.fixture
def fresh_stock(client, urls):
    """Restore seed stock (catalog runs with TEST_MODE=1 in the ephemeral env)."""
    r = client.post(f"{urls['catalog']}/_test/reset")
    assert r.status_code == 200, "catalog must run with TEST_MODE=1 in an ephemeral env"


def stock(client: httpx.Client, urls: dict, product_id: int) -> int:
    return client.get(f"{urls['catalog']}/products/{product_id}").json()["stock"]


@pytest.fixture
def stock_of(client, urls):
    return lambda product_id: stock(client, urls, product_id)
