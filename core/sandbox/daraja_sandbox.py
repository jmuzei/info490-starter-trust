"""Safaricom M-Pesa Daraja sandbox: send an STK push (a payment prompt) to a test phone.

Create a sandbox app on the Daraja developer portal and copy its consumer key
and secret, plus the test shortcode and passkey shown in the portal's
"Lipa Na M-Pesa Online" simulator. Put them in secrets as DARAJA_CONSUMER_KEY,
DARAJA_CONSUMER_SECRET, DARAJA_SHORTCODE, and DARAJA_PASSKEY. The code only ever
calls sandbox.safaricom.co.ke.
"""
import base64
import uuid
from datetime import datetime

import requests

from ..settings import get_secret
from . import SandboxError

BASE = "https://sandbox.safaricom.co.ke"
CALLBACK = "https://example.com/daraja-callback"  # replace if your team builds a callback endpoint
# The Safaricom sandbox test phone number. It is the ONLY number this app accepts:
# never type a real person's phone number into a prototype.
TEST_MSISDN = "254708374149"


def check_base_url(url: str) -> None:
    """Refuse any Daraja address except the sandbox (like the Stripe check that refuses live keys)."""
    if url.rstrip("/") != "https://sandbox.safaricom.co.ke":
        raise SandboxError("Only the Daraja sandbox (https://sandbox.safaricom.co.ke) is allowed in this course. "
                           "Never point the app at the live M-Pesa API.")


def check_phone(phone: str) -> None:
    """Accept only the Safaricom sandbox test number, never a real phone number."""
    phone = (phone or "").strip()
    if not phone.startswith("254") or not phone.isdigit() or len(phone) != 12:
        raise SandboxError(f"Use the 12-digit format 2547XXXXXXXX. In this course that means the sandbox test number {TEST_MSISDN}.")
    if phone != TEST_MSISDN:
        raise SandboxError(f"Only the Safaricom sandbox test number {TEST_MSISDN} is allowed. "
                           "Never use a real phone number in a prototype.")


def _token(key: str, secret: str) -> str:
    check_base_url(BASE)
    resp = requests.get(BASE + "/oauth/v1/generate?grant_type=client_credentials", auth=(key, secret), timeout=20)
    if resp.status_code >= 400:
        raise SandboxError("Daraja sandbox sign-in failed. Check the consumer key and secret.")
    return resp.json()["access_token"]


def stk_push(phone: str, amount: int, reference: str = "INFO490", description: str = "Test payment") -> dict:
    """Ask the sandbox test phone to approve a payment. Amount is in whole shillings.

    This only SENDS the prompt. The money has not moved yet: M-Pesa tells you the
    result later, in a callback (see parse_callback). Until then, treat the deposit
    as pending.
    """
    phone = (phone or "").strip()
    check_phone(phone)
    check_base_url(BASE)
    if amount < 1:
        raise SandboxError("Amount must be at least 1 shilling.")
    key, secret = get_secret("DARAJA_CONSUMER_KEY"), get_secret("DARAJA_CONSUMER_SECRET")
    shortcode, passkey = get_secret("DARAJA_SHORTCODE"), get_secret("DARAJA_PASSKEY")
    if not all([key, secret, shortcode, passkey]):
        return {"CheckoutRequestID": f"ws_sim_{uuid.uuid4().hex[:10]}", "ResponseDescription":
                "Simulated: request accepted for processing", "simulated": True}
    ts = datetime.now().strftime("%Y%m%d%H%M%S")
    password = base64.b64encode(f"{shortcode}{passkey}{ts}".encode()).decode()
    resp = requests.post(BASE + "/mpesa/stkpush/v1/processrequest", timeout=30,
                         headers={"Authorization": f"Bearer {_token(key, secret)}"},
                         json={"BusinessShortCode": shortcode, "Password": password, "Timestamp": ts,
                               "TransactionType": "CustomerPayBillOnline", "Amount": int(amount),
                               "PartyA": phone, "PartyB": shortcode, "PhoneNumber": phone,
                               "CallBackURL": CALLBACK, "AccountReference": reference[:12],
                               "TransactionDesc": description[:13]})
    body = resp.json()
    if resp.status_code >= 400:
        raise SandboxError(body.get("errorMessage", "Daraja sandbox request failed."))
    return {**body, "simulated": False}


def simulated_callback(checkout_request_id: str, success: bool = True) -> dict:
    """A callback shaped like the one Daraja sends to CALLBACK when the customer answers the prompt.

    Use it in demo mode, or in sandbox mode when your team has no callback endpoint,
    to simulate the customer approving (success=True) or cancelling the payment.
    """
    return {"Body": {"stkCallback": {
        "MerchantRequestID": "sim", "CheckoutRequestID": checkout_request_id,
        "ResultCode": 0 if success else 1032,
        "ResultDesc": "The service request is processed successfully." if success else "Request cancelled by user",
    }}}


def parse_callback(body: dict) -> dict:
    """Read a Daraja STK callback. Returns {"checkout_id", "paid" (bool), "message"}.

    ResultCode 0 means the customer approved and the money moved. Anything else
    (for example 1032, cancelled by the user) means it did not.
    """
    try:
        cb = body["Body"]["stkCallback"]
        return {"checkout_id": cb["CheckoutRequestID"], "paid": int(cb["ResultCode"]) == 0,
                "message": cb.get("ResultDesc", "")}
    except (KeyError, TypeError, ValueError):
        raise SandboxError("That does not look like a Daraja STK callback.") from None
