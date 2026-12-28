"""Tests for the shared core. Run all tests with:  pytest"""
import pytest

from core import auth, ledger, metrics
from core.sandbox import SandboxError, daraja_sandbox, plaid_sandbox, stripe_test


# ---------- ledger ----------
def test_balanced_entry_and_balances():
    bank = ledger.account("platform", "Bank", "asset")
    wallet = ledger.account("alice", "Wallet", "liability")
    ledger.post("Top-up", [(bank, 5000), (wallet, -5000)])
    assert ledger.balance(bank) == 5000
    assert ledger.balance(wallet) == 5000      # customer sees a positive balance
    assert ledger.trial_balance() == 0


def test_unbalanced_entry_is_refused():
    a = ledger.account("platform", "Bank", "asset")
    b = ledger.account("bob", "Wallet", "liability")
    with pytest.raises(ledger.LedgerError):
        ledger.post("Broken", [(a, 100), (b, -90)])


def test_transfer_must_be_positive():
    a = ledger.account("platform", "Bank", "asset")
    b = ledger.account("carol", "Wallet", "liability")
    with pytest.raises(ledger.LedgerError):
        ledger.transfer("Zero", a, b, 0)


def test_to_cents_avoids_float_errors():
    assert ledger.to_cents(0.1 + 0.2) == 30


# ---------- login ----------
def test_password_is_hashed_and_verified():
    auth.create_user("tester1", "a-long-test-password", "Tester")
    assert auth.verify("tester1", "a-long-test-password")["name"] == "Tester"
    assert auth.verify("tester1", "wrong-password") is None
    assert "a-long-test-password" not in auth.USERS_FILE.read_text()


def test_short_password_refused():
    with pytest.raises(ValueError):
        auth.create_user("tester2", "short", "T")


def test_reserved_usernames_cannot_sign_up():
    """A sign-up called "platform" would see the platform ledger, which touches every customer."""
    for name in ("platform", "Platform", " admin "):
        with pytest.raises(ValueError, match="reserved"):
            auth.create_user(name, "a-long-test-password", "Sneaky")
    assert auth.verify("platform", "a-long-test-password") is None


# ---------- metrics ----------
def test_funnel_counts_distinct_users():
    metrics.log("step_a", "u1"); metrics.log("step_a", "u1"); metrics.log("step_a", "u2")
    assert metrics.funnel(["step_a"])[0]["users"] == 2


# ---------- sandbox safety ----------
def test_stripe_refuses_live_keys():
    with pytest.raises(SandboxError):
        stripe_test.check_key("sk_live_123")


def test_stripe_demo_mode_without_key():
    res = stripe_test.charge_test_card(1000, key="")
    assert res["simulated"] and res["status"] == "succeeded"


def test_plaid_demo_mode_without_keys():
    res = plaid_sandbox.linked_accounts(client_id="", secret="")
    assert res["simulated"] and len(res["accounts"]) > 0


def test_daraja_rejects_bad_phone():
    with pytest.raises(SandboxError):
        daraja_sandbox.stk_push("0712345678", 10)


def test_daraja_accepts_only_the_sandbox_test_number():
    with pytest.raises(SandboxError, match="Only the Safaricom sandbox test number"):
        daraja_sandbox.stk_push("254712345678", 10)          # a real-looking number is refused
    res = daraja_sandbox.stk_push(daraja_sandbox.TEST_MSISDN, 10)  # demo mode (no keys in tests)
    assert res["simulated"]


def test_daraja_callback_is_read_correctly():
    ok = daraja_sandbox.parse_callback(daraja_sandbox.simulated_callback("ws_1", success=True))
    no = daraja_sandbox.parse_callback(daraja_sandbox.simulated_callback("ws_2", success=False))
    assert ok == {"checkout_id": "ws_1", "paid": True, "message": ok["message"]}
    assert no["paid"] is False
    with pytest.raises(SandboxError):
        daraja_sandbox.parse_callback({"nonsense": 1})


def test_plaid_and_daraja_refuse_non_sandbox_addresses():
    """Like the Stripe live-key check: production addresses are refused before any call."""
    with pytest.raises(SandboxError):
        plaid_sandbox.check_base_url("https://production.plaid.com")
    with pytest.raises(SandboxError):
        plaid_sandbox._post("/accounts/get", {}, base="https://production.plaid.com")
    with pytest.raises(SandboxError):
        daraja_sandbox.check_base_url("https://api.safaricom.co.ke")
    plaid_sandbox.check_base_url(plaid_sandbox.BASE)      # the real sandbox addresses pass
    daraja_sandbox.check_base_url(daraja_sandbox.BASE)


def test_sandbox_addresses_only():
    assert "sandbox" in plaid_sandbox.BASE and "sandbox" in daraja_sandbox.BASE


def test_app_files_compile():
    """Catches typos in the app's pages before you deploy them."""
    import py_compile
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    for f in ["app.py", "track.py"]:
        py_compile.compile(str(root / f), doraise=True)
