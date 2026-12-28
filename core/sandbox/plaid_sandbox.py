"""Plaid Sandbox: link a test bank account and read its balances.

Get sandbox keys from the Plaid dashboard (Team settings > Keys). Put them in
secrets as PLAID_CLIENT_ID and PLAID_SANDBOX_SECRET. The code only ever calls
sandbox.plaid.com, so it cannot reach real bank accounts.
"""
import requests

from ..settings import get_secret
from . import SandboxError

BASE = "https://sandbox.plaid.com"
TEST_INSTITUTION = "ins_109508"  # "First Platypus Bank", a Plaid sandbox test bank

SIMULATED = [
    {"name": "Plaid Checking", "type": "depository", "subtype": "checking", "balance": 110.00},
    {"name": "Plaid Saving", "type": "depository", "subtype": "savings", "balance": 210.00},
    {"name": "Plaid Credit Card", "type": "credit", "subtype": "credit card", "balance": 410.00},
]


def check_base_url(url: str) -> None:
    """Refuse any Plaid address except the Sandbox (like the Stripe check that refuses live keys)."""
    if not url.startswith("https://sandbox.plaid.com"):
        raise SandboxError("Only the Plaid Sandbox (https://sandbox.plaid.com) is allowed in this course. "
                           "Never point the app at Plaid Development or Production.")


def _post(path: str, payload: dict, base: str | None = None) -> dict:
    base = base or BASE
    check_base_url(base)
    resp = requests.post(base + path, json=payload, timeout=30)
    body = resp.json()
    if resp.status_code >= 400:
        raise SandboxError(body.get("error_message", "Plaid sandbox request failed."))
    return body


def linked_accounts(client_id: str | None = None, secret: str | None = None) -> dict:
    """Create a sandbox link to a test bank and return its accounts."""
    client_id = client_id if client_id is not None else get_secret("PLAID_CLIENT_ID")
    secret = secret if secret is not None else get_secret("PLAID_SANDBOX_SECRET")
    if not (client_id and secret):
        return {"accounts": SIMULATED, "simulated": True}
    auth = {"client_id": client_id, "secret": secret}
    public_token = _post("/sandbox/public_token/create",
                         {**auth, "institution_id": TEST_INSTITUTION, "initial_products": ["auth"]})["public_token"]
    access_token = _post("/item/public_token/exchange", {**auth, "public_token": public_token})["access_token"]
    raw = _post("/accounts/balance/get", {**auth, "access_token": access_token})["accounts"]
    accounts = [{"name": a["name"], "type": a["type"], "subtype": a.get("subtype"),
                 "balance": a["balances"].get("current")} for a in raw]
    return {"accounts": accounts, "simulated": False}
