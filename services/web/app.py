"""Web storefront: server-rendered pages that call the backend services."""
import os

import httpx
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

app = FastAPI(title="web")

AUTH_URL = os.getenv("AUTH_URL", "http://127.0.0.1:8001")
CATALOG_URL = os.getenv("CATALOG_URL", "http://127.0.0.1:8002")
ORDERS_URL = os.getenv("ORDERS_URL", "http://127.0.0.1:8003")

# One pooled client with an explicit timeout: downstream calls fail fast and predictably
# instead of hanging on httpx's implicit default.
TIMEOUT = float(os.getenv("DOWNSTREAM_TIMEOUT_S", "3"))
http = httpx.Client(timeout=TIMEOUT)


def page(body: str) -> HTMLResponse:
    return HTMLResponse(f"""<!doctype html><html><head><title>QualityGate Shop</title>
<style>body{{font-family:sans-serif;max-width:720px;margin:2rem auto}}
.card{{border:1px solid #ddd;padding:1rem;margin:.5rem 0;border-radius:8px}}
.error{{color:#b00020}}</style></head><body><h1>QualityGate Shop</h1>{body}</body></html>""")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
def login_form(error: str = ""):
    err = f'<p class="error" data-testid="login-error">{error}</p>' if error else ""
    return page(f"""{err}<form method="post" action="/login" data-testid="login-form">
<label>Email <input name="email" data-testid="email"></label><br>
<label>Password <input name="password" type="password" data-testid="password"></label><br>
<button type="submit" data-testid="login-submit">Sign in</button></form>""")


@app.post("/login")
def do_login(email: str = Form(...), password: str = Form(...)):
    r = http.post(f"{AUTH_URL}/login", json={"email": email, "password": password})
    if r.status_code != 200:
        return RedirectResponse("/?error=Invalid+email+or+password", status_code=303)
    resp = RedirectResponse("/products", status_code=303)
    resp.set_cookie("token", r.json()["access_token"], httponly=True)
    return resp


@app.get("/products", response_class=HTMLResponse)
def products(request: Request):
    if not request.cookies.get("token"):
        return RedirectResponse("/", status_code=303)
    items = http.get(f"{CATALOG_URL}/products").json()
    cards = "".join(
        f"""<div class="card" data-testid="product-{p['id']}"><b>{p['name']}</b>
<span data-testid="price">${p['price']:.2f}</span> · stock {p['stock']}
<form method="post" action="/buy/{p['id']}"><input name="card_number" value="4242424242424242"
data-testid="card-{p['id']}"><button data-testid="buy-{p['id']}">Buy</button></form></div>"""
        for p in items)
    return page(cards)


@app.post("/buy/{product_id}", response_class=HTMLResponse)
def buy(product_id: int, request: Request, card_number: str = Form(...)):
    token = request.cookies.get("token", "")
    try:
        r = http.post(f"{ORDERS_URL}/orders", headers={"Authorization": f"Bearer {token}"},
                      json={"product_id": product_id, "quantity": 1, "card_number": card_number})
    except httpx.TimeoutException:
        return HTMLResponse(page('<p class="error" data-testid="order-error">Order failed: '
                                 'service unavailable, please retry</p>').body, status_code=503)
    if r.status_code != 201:
        return page(f'<p class="error" data-testid="order-error">Order failed: '
                    f'{r.json().get("detail")}</p><a href="/products">Back</a>')
    o = r.json()
    return page(f"""<p data-testid="order-confirmation">Order confirmed</p>
<p>Order <code data-testid="order-id">{o['order_id']}</code> · total
<span data-testid="order-total">${o['total']:.2f}</span></p><a href="/products">Continue shopping</a>""")
