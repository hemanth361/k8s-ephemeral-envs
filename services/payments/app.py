"""Payments service: fake charge processor with deterministic failure card."""
import uuid

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="payments")

DECLINED_CARD = "4000000000000002"


class Charge(BaseModel):
    order_id: str
    amount: float = Field(gt=0)
    card_number: str = Field(min_length=12, max_length=19)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/charges", status_code=201)
def create_charge(charge: Charge):
    if charge.card_number == DECLINED_CARD:
        raise HTTPException(status_code=402, detail="card declined")
    return {"charge_id": str(uuid.uuid4()), "order_id": charge.order_id,
            "amount": round(charge.amount, 2), "status": "captured"}
