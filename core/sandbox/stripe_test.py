"""Stripe test mode: take a card payment with a test card.

Get a test key from the Stripe dashboard (Developers > API keys, with "Test mode"
on). It starts with sk_test_. Put it in secrets as STRIPE_TEST_SECRET_KEY.
"""
import uuid

import requests

from ..settings import get_secret
from . import SandboxError

API = "https://api.stripe.com/v1/payment_intents"


def check_key(key: str) -> None:
    if not key.startswith("sk_test_"):
        raise SandboxError("Only Stripe TEST keys (sk_test_...) are allowed in this course. Never use a live key.")


def charge_test_card(amount_cents: int, currency: str = "usd", description: str = "INFO 490 test payment",
                     key: str | None = None, idempotency_key: str | None = None) -> dict:
    """Charge Stripe's test Visa card. Returns {'id', 'status', 'simulated'}.

    Pass the same idempotency_key when you retry one payment (for example after a timeout or a
    double click) and Stripe charges once. Without one, every call is a new payment.
    """
    if amount_cents < 50:
        raise SandboxError("Stripe's minimum charge is 50 cents.")
    key = key if key is not None else get_secret("STRIPE_TEST_SECRET_KEY")
    if not key:
        return {"id": f"pi_sim_{uuid.uuid4().hex[:12]}", "status": "succeeded", "simulated": True}
    check_key(key)
    resp = requests.post(API, auth=(key, ""), timeout=20,
                         headers={"Idempotency-Key": idempotency_key or uuid.uuid4().hex}, data={
        "amount": amount_cents, "currency": currency.lower(), "description": description,
        "payment_method": "pm_card_visa", "confirm": "true",
        "automatic_payment_methods[enabled]": "true",
        "automatic_payment_methods[allow_redirects]": "never",
    })
    body = resp.json()
    if resp.status_code >= 400:
        raise SandboxError(body.get("error", {}).get("message", "Stripe test payment failed."))
    return {"id": body["id"], "status": body["status"], "simulated": False}
