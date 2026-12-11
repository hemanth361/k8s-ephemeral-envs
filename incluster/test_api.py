"""API: auth, catalog and the orders saga (auth -> catalog -> payments) across services."""

import pytest

GOOD_CARD = "4242424242424242"
DECLINED_CARD = "4000000000000002"  # the payments service's deterministic decline card


def test_login_rejects_bad_password(client, urls):
    r = client.post(f"{urls['auth']}/login", json={"email": "demo@qualitygate.dev", "password": "nope"})
    assert r.status_code == 401


def test_token_validates(client, urls, demo_auth):
    r = client.get(f"{urls['auth']}/validate", headers=demo_auth)
    assert r.status_code == 200
    assert r.json() == {"email": "demo@qualitygate.dev"}


def test_order_happy_path_reserves_stock(client, urls, demo_auth, fresh_stock, stock_of):
    before = stock_of(2)
    r = client.post(
        f"{urls['orders']}/orders", headers=demo_auth, json={"product_id": 2, "quantity": 2, "card_number": GOOD_CARD}
    )
    assert r.status_code == 201, r.text
    order = r.json()
    assert order["status"] == "paid"
    assert order["total"] == 398.0
    assert stock_of(2) == before - 2


def test_order_is_visible_to_owner_only(client, urls, demo_auth, admin_auth, fresh_stock):
    order = client.post(
        f"{urls['orders']}/orders", headers=demo_auth, json={"product_id": 1, "card_number": GOOD_CARD}
    ).json()
    mine = client.get(f"{urls['orders']}/orders/{order['order_id']}", headers=demo_auth)
    theirs = client.get(f"{urls['orders']}/orders/{order['order_id']}", headers=admin_auth)
    assert mine.status_code == 200
    assert theirs.status_code == 404


def test_order_without_token_is_401(client, urls):
    r = client.post(f"{urls['orders']}/orders", json={"product_id": 1, "card_number": GOOD_CARD})
    assert r.status_code == 401


def test_declined_card_is_402(client, urls, demo_auth, fresh_stock):
    r = client.post(f"{urls['orders']}/orders", headers=demo_auth, json={"product_id": 1, "card_number": DECLINED_CARD})
    assert r.status_code == 402


@pytest.mark.xfail(
    strict=True,
    reason="Known QualityGate defect: orders reserves stock before charging and never releases it on a 402. "
    "strict=True makes this test fail loudly once the saga gets a compensating release.",
)
def test_declined_payment_releases_reserved_stock(client, urls, demo_auth, fresh_stock, stock_of):
    before = stock_of(2)
    r = client.post(f"{urls['orders']}/orders", headers=demo_auth, json={"product_id": 2, "card_number": DECLINED_CARD})
    assert r.status_code == 402
    assert stock_of(2) == before


def test_out_of_stock_is_409(client, urls, demo_auth, fresh_stock):
    r = client.post(f"{urls['orders']}/orders", headers=demo_auth, json={"product_id": 3, "card_number": GOOD_CARD})
    assert r.status_code == 409


def test_unknown_product_is_404(client, urls, demo_auth):
    r = client.post(f"{urls['orders']}/orders", headers=demo_auth, json={"product_id": 999, "card_number": GOOD_CARD})
    assert r.status_code == 404


def test_zero_quantity_is_422(client, urls, demo_auth):
    r = client.post(
        f"{urls['orders']}/orders",
        headers=demo_auth,
        json={"product_id": 1, "quantity": 0, "card_number": GOOD_CARD},
    )
    assert r.status_code == 422
