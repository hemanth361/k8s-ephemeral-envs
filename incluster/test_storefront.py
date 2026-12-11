"""Storefront over HTTP: form login, cookie session, buy flow rendered by web -> orders."""

import httpx
import pytest


@pytest.fixture
def browser(urls):
    with httpx.Client(base_url=urls["web"], timeout=5.0, follow_redirects=False) as c:
        yield c


def test_bad_login_redirects_with_error(browser):
    r = browser.post("/login", data={"email": "demo@qualitygate.dev", "password": "wrong"})
    assert r.status_code == 303
    assert r.headers["location"].startswith("/?error=")


def test_login_then_buy(browser, fresh_stock):
    r = browser.post("/login", data={"email": "demo@qualitygate.dev", "password": "Passw0rd!"})
    assert r.status_code == 303
    assert r.headers["location"] == "/products"
    assert browser.cookies.get("token")

    listing = browser.get("/products")
    assert 'data-testid="product-1"' in listing.text

    bought = browser.post("/buy/1", data={"card_number": "4242424242424242"})
    assert bought.status_code == 200
    assert 'data-testid="order-confirmation"' in bought.text


def test_products_page_requires_session(urls):
    with httpx.Client(base_url=urls["web"], timeout=5.0, follow_redirects=False) as anon:
        r = anon.get("/products")
    assert r.status_code == 303
    assert r.headers["location"] == "/"
