"""Orders service: orchestrates auth -> catalog -> payments."""
import os
import uuid

import httpx
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="orders")

AUTH_URL = os.getenv("AUTH_URL", "http://127.0.0.1:8001")
CATALOG_URL = os.getenv("CATALOG_URL", "http://127.0.0.1:8002")
PAYMENTS_URL = os.getenv("PAYMENTS_URL", "http://127.0.0.1:8004")

# One pooled client with an explicit timeout: downstream calls fail fast and predictably
# instead of hanging on httpx's implicit default.
TIMEOUT = float(os.getenv("DOWNSTREAM_TIMEOUT_S", "3"))
http = httpx.Client(timeout=TIMEOUT)

ORDERS: dict[str, dict] = {}


class OrderRequest(BaseModel):
    product_id: int
    quantity: int = Field(default=1, ge=1)
    card_number: str


@app.get("/health")
def health():
    return {"status": "ok"}


def _user(authorization: str) -> str:
    r = http.get(f"{AUTH_URL}/validate", headers={"Authorization": authorization})
    if r.status_code != 200:
        raise HTTPException(status_code=401, detail="unauthorized")
    return r.json()["email"]


@app.post("/orders", status_code=201)
def create_order(req: OrderRequest, authorization: str = Header(default="")):
    email = _user(authorization)

    product = http.get(f"{CATALOG_URL}/products/{req.product_id}")
    if product.status_code == 404:
        raise HTTPException(status_code=404, detail="product not found")
    price = product.json()["price"]

    reserve = http.post(f"{CATALOG_URL}/products/{req.product_id}/reserve",
                         params={"quantity": req.quantity})
    if reserve.status_code == 409:
        raise HTTPException(status_code=409, detail="insufficient stock")

    order_id = str(uuid.uuid4())
    charge = http.post(f"{PAYMENTS_URL}/charges", json={
        "order_id": order_id, "amount": price * req.quantity, "card_number": req.card_number})
    if charge.status_code != 201:
        raise HTTPException(status_code=402, detail="payment failed")

    order = {"order_id": order_id, "email": email, "product_id": req.product_id,
             "quantity": req.quantity, "total": round(price * req.quantity, 2), "status": "paid"}
    ORDERS[order_id] = order
    return order


@app.get("/orders/{order_id}")
def get_order(order_id: str, authorization: str = Header(default="")):
    email = _user(authorization)
    order = ORDERS.get(order_id)
    if not order or order["email"] != email:
        raise HTTPException(status_code=404, detail="order not found")
    return order
