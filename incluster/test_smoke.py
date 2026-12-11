"""Smoke: every service is up, healthy and fast, and the seeded data is there."""

import pytest

SERVICES = ("auth", "catalog", "orders", "payments", "web")


@pytest.mark.parametrize("service", SERVICES)
def test_health(client, urls, service):
    r = client.get(f"{urls[service]}/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
    assert r.elapsed.total_seconds() < 1.0, f"{service} /health took {r.elapsed.total_seconds():.3f}s"


def test_catalog_has_seed_products(client, urls):
    ids = {p["id"] for p in client.get(f"{urls['catalog']}/products").json()}
    assert ids == {1, 2, 3}


def test_storefront_serves_login_form(client, urls):
    r = client.get(f"{urls['web']}/")
    assert r.status_code == 200
    assert 'data-testid="login-form"' in r.text
