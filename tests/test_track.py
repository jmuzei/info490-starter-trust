"""Tests for the scam and fraud rules. Several double as safety tests: change a rule, and these tell you what broke."""
import pytest

import safety_rules as sr
from core.settings import load_settings

T = load_settings()["safety"]


def pay(**kw):
    base = dict(amount=40, payee_is_new=False, typical_amount=60, purpose="Family or friends", hour=12)
    base.update(kw)
    return sr.Payment(**base)


def test_ordinary_payment_is_allowed():
    r = sr.assess_payment(pay(), T)
    assert r["action"] == "allow" and r["score"] == 0


def test_new_payee_alone_is_not_blocked():
    assert sr.assess_payment(pay(payee_is_new=True), T)["action"] == "allow"


def test_classic_scam_pattern_is_held():
    # new payee, large amount, "government fee", contacted first, told to keep it secret
    r = sr.assess_payment(pay(amount=900, payee_is_new=True, purpose="Tax, fine, or government fee",
                              contacted_first=True, told_to_keep_secret=True), T)
    assert r["action"] == "hold"
    names = [n for n, _, _ in r["signals"]]
    assert {"new_payee", "unusual_amount", "high_risk_purpose", "contacted_first", "secrecy"} <= set(names)


def test_warning_signs_to_known_payee_warn_but_do_not_hold():
    r = sr.assess_payment(pay(amount=500, purpose="Investment", urgent=True), T)
    assert r["action"] == "warn"


def test_co_approval_applies_to_large_payments_only_when_a_contact_is_set():
    big = pay(amount=T["co_approve_over"] + 1)
    assert sr.assess_payment(big, T, has_co_approver=True)["action"] == "co_approve"
    assert sr.assess_payment(big, T, has_co_approver=False)["action"] != "co_approve"


def test_late_night_counts():
    assert any(n == "late_night" for n, _, _ in sr.assess_payment(pay(hour=2), T)["signals"])


def test_zero_amount_refused():
    with pytest.raises(ValueError):
        sr.assess_payment(pay(amount=0), T)


def test_scan_flags_mistaken_payment_scam():
    msg = "Hello, I sent money to your M-Pesa by mistake. Please reverse the transaction immediately, it was for my child's hospital."
    r = sr.scan_message(msg, T)
    assert r["label"] == "likely scam"
    assert "payment_method" in r["found"] and "urgency" in r["found"]


def test_scan_flags_code_requests():
    r = sr.scan_message("This is your bank's fraud department. Read me the verification code we just sent.", T)
    assert "credentials" in r["found"] and r["label"] == "likely scam"


def test_scan_ordinary_message_is_clean():
    r = sr.scan_message("Hi mum, I'll be home for dinner on Sunday. Love you.", T)
    assert r["score"] == 0 and r["label"] == "no common warning signs"


def test_alerts_go_to_alert_and_co_approve_contacts():
    contacts = [{"name": "Amina", "level": "alert"}, {"name": "Joe", "level": "view"}, {"name": "Wanjiru", "level": "co_approve"}]
    assert sr.who_to_alert(contacts, "warn", 50, T) == ["Amina", "Wanjiru"]
    assert sr.who_to_alert(contacts, "allow", 10, T) == []


# ---------------- regression tests ----------------
def test_late_night_uses_chicago_time_not_server_utc():
    """Bug fix: 'late night' used the server clock (UTC on Streamlit Cloud)."""
    from datetime import datetime, timezone
    five_am_utc = datetime(2027, 1, 15, 5, 0, tzinfo=timezone.utc)      # 11 pm in Chicago (winter)
    assert sr.local_hour(five_am_utc) == 23
    assert any(n == "late_night" for n, _, _ in sr.assess_payment(pay(hour=sr.local_hour(five_am_utc)), T)["signals"])
    six_pm_utc = datetime(2027, 7, 15, 18, 0, tzinfo=timezone.utc)      # 1 pm in Chicago (summer)
    assert sr.local_hour(six_pm_utc) == 13


def test_frozen_wallet_cannot_send_by_any_path():
    """Bug fix: a frozen wallet could still send money through a trusted contact's co-approval."""
    pytest.importorskip("streamlit")  # track.py needs Streamlit installed (pip install -r requirements.txt)
    import track
    from core import ledger

    user = {"username": "frozen_tester", "name": "Frozen Tester"}
    track._init()
    ledger.post("Top-up", [(track._settle(), 50000), (track.wallet(user), -50000)])
    draft = {"payee": "Stranger", "amount": 400.0, "purpose": "Other", "new_payee": True,
             "result": {"score": 0, "action": "co_approve"}}
    pid = track._create(user, draft, "Waiting for approval")
    track._exec("INSERT OR REPLACE INTO frozen VALUES (?,?)", user["username"], "2027-01-01T00:00:00")

    with pytest.raises(track.WalletFrozen):
        track._complete(user, pid)                    # the co-approval path calls this
    assert ledger.balance(track.wallet(user)) == 50000   # no money left the wallet
    assert track._rows("SELECT status FROM payments WHERE id=?", pid)[0]["status"] == "Waiting for approval"

    track._exec("DELETE FROM frozen WHERE username=?", user["username"])
    track._complete(user, pid)                        # after unfreezing it goes through
    assert ledger.balance(track.wallet(user)) == 10000