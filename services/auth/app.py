"""Auth service: issues and validates bearer tokens (in-memory demo)."""
import secrets

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

app = FastAPI(title="auth")

USERS = {"demo@qualitygate.dev": "Passw0rd!", "admin@qualitygate.dev": "Adm1n!"}
TOKENS: dict[str, str] = {}


class Credentials(BaseModel):
    email: str
    password: str


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/login")
def login(creds: Credentials):
    if USERS.get(creds.email) != creds.password:
        raise HTTPException(status_code=401, detail="invalid credentials")
    token = secrets.token_hex(16)
    TOKENS[token] = creds.email
    return {"access_token": token, "token_type": "bearer"}


@app.get("/validate")
def validate(authorization: str = Header(default="")):
    token = authorization.removeprefix("Bearer ").strip()
    if token not in TOKENS:
        raise HTTPException(status_code=401, detail="invalid token")
    return {"email": TOKENS[token]}
