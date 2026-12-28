"""Scam and fraud protection rules, in plain Python.

Most money lost to scams is sent by the customer themselves, after someone
persuades them to pay (an "authorised push payment" scam). A password or a
one-time code cannot stop that. What can help is well-placed friction:
noticing warning signs in the payment itself, asking the right question at
the right moment, giving people time to think, and letting someone they trust
take a second look.

The rules below are deliberately simple so your team can read, test, and
change them. Every threshold and weight comes from settings.toml.

Too much friction is also a harm: people get annoyed, ignore warnings, or
leave. Your job is to find the balance, and to measure it (see the Safety
monitor page and notebooks/scam_rules_check.ipynb).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

ACTIONS = ("allow", "warn", "hold", "co_approve")

# "Late night" means late night where the users are, not on the server. Streamlit
# Community Cloud servers run on UTC, which is 5-6 hours ahead of Illinois.
LOCAL_TIMEZONE = "America/Chicago"


def local_hour(now: datetime | None = None, tz: str = LOCAL_TIMEZONE) -> int:
    """The hour (0-23) in the users' time zone. `now` is for tests; leave it out in the app."""
    now = now or datetime.now(timezone.utc)
    return now.astimezone(ZoneInfo(tz)).hour


@dataclass
class Payment:
    amount: float
    payee_is_new: bool
    typical_amount: float            # the user's usual payment size
    purpose: str                     # one of the purposes in settings.toml
    contacted_first: bool = False    # someone contacted the user and asked for this payment
    told_to_keep_secret: bool = False
    urgent: bool = False             # the user was told it must be paid right now
    hour: int = 12                   # local hour of the payment, 0-23
    flags: list[str] = field(default_factory=list)


def assess_payment(p: Payment, S: dict, has_co_approver: bool = False) -> dict:
    """Score a payment for scam warning signs and choose what the app should do.

    Returns {"score", "signals": [(name, points, explanation)], "action"}.
    action is one of: allow, warn (show a tailored warning and ask the user to confirm),
    hold (delay the payment for a cooling-off period), co_approve (a trusted contact must approve).
    """
    if p.amount <= 0:
        raise ValueError("Amount must be positive.")
    w = S["weights"]
    signals = []

    def add(name, explanation):
        signals.append((name, w[name], explanation))

    if p.payee_is_new:
        add("new_payee", "You have not paid this person or business before.")
    typical = max(p.typical_amount, 1)
    if p.amount >= S["large_multiple"] * typical:
        add("unusual_amount", f"This is much more than you usually send (about {p.amount / typical:.0f} times).")
    if p.purpose in S["high_risk_purposes"]:
        add("high_risk_purpose", f"Scammers often ask for payments for \"{p.purpose}\".")
    if p.contacted_first:
        add("contacted_first", "Someone contacted you and asked you to pay. Banks, tax offices, and police do not ask for payments this way.")
    if p.told_to_keep_secret:
        add("secrecy", "You were asked to keep this payment secret. That is a common sign of a scam.")
    if p.urgent:
        add("urgency", "You were told to pay immediately. Scammers rush people so they do not stop to check.")
    if p.hour < S["night_start_hour_end"][1] or p.hour >= S["night_start_hour_end"][0]:
        add("late_night", "Late-night payments to new payees are more often scams.")

    score = sum(pts for _, pts, _ in signals)
    if has_co_approver and p.amount >= S["co_approve_over"]:
        action = "co_approve"
    elif score >= S["hold_score"] and p.payee_is_new:
        action = "hold"
    elif score >= S["warn_score"]:
        action = "warn"
    else:
        action = "allow"
    return {"score": score, "signals": signals, "action": action}


# ------------------------------------------------------------------ message scanner
PATTERNS = {
    "urgency": [r"\burgent", r"\bimmediately\b", r"within (24|48) hours", r"\bact now\b", r"\btoday only\b", r"\bfinal (notice|warning)\b"],
    "authority": [r"\birs\b", r"\bkra\b", r"\bpolice\b", r"\bcustomer care\b", r"\bsocial security\b", r"\bsafaricom\b", r"\byour bank\b", r"\bfraud department\b"],
    "secrecy": [r"don'?t tell", r"keep (this|it) (between us|secret|confidential)", r"do not (discuss|share) this"],
    "payment_method": [r"gift ?cards?", r"\bcrypto", r"\bbitcoin\b", r"\busdt\b", r"\bwire (the )?money\b", r"\bby mistake\b", r"\bin error\b", r"\bwrongly sent\b", r"\b(send|return) it back\b", r"\breverse (the )?(transaction|payment)\b"],
    "advance_fee": [r"\b(processing|registration|release|clearance) fee\b", r"\bfee first\b", r"\bpay a small\b"],
    "threat": [r"\barrest", r"\bprosecut", r"\bbail\b", r"\bsuspended\b", r"\bwill be blocked\b", r"\bblocked\b"],
    "changed_details": [r"\bnew (phone )?number\b", r"\blost my phone\b", r"\bnew agent\b", r"\binstead\b"],
    "too_good": [r"you(?: have|'ve) won", r"guaranteed (returns?|profit)", r"double your", r"\bclaim your prize\b", r"\bloan approved\b.*\bfee\b", r"\binvestment opportunity\b"],
    "credentials": [r"\bpin\b", r"\bpassword\b", r"one[- ]time (code|password)", r"\botp\b", r"verification code"],
    "link": [r"https?://", r"\bbit\.ly\b", r"\btinyurl\b", r"click (the|this) link"],
}
ADVICE = {
    "urgency": "Pressure to act fast is a warning sign. Real organisations give you time.",
    "authority": "It claims to be from an official body or company. Contact them yourself, using a number you already trust.",
    "secrecy": "Being told to keep it secret is a classic sign of a scam. Talk to someone you trust.",
    "payment_method": "It asks for gift cards, crypto, wires, or to \"reverse\" money sent by mistake. Check your own balance first; do not send money back to a stranger.",
    "too_good": "Prizes, guaranteed profits, or deals that look too good are almost always scams.",
    "advance_fee": "Paying a fee to receive a loan, prize, or refund is a classic scam. Real lenders take fees from the loan, not before it.",
    "threat": "Threats of arrest, suspension, or blocking are used to frighten people into paying. Hang up and check independently.",
    "changed_details": "A \"new number\" or new account for someone you know is a common trick. Call them on the number you already have before paying.",
    "credentials": "Never share your PIN, password, or one-time code with anyone, including people who say they work for your bank or mobile money provider.",
    "link": "Do not tap links in unexpected messages. Go to the app or website yourself.",
}


def scan_message(text: str, S: dict) -> dict:
    """Look for common scam signs in a message. Returns score, matched categories, advice, and a label."""
    t = (text or "").lower()
    found = {}
    for cat, pats in PATTERNS.items():
        hits = [m.group(0) for p in pats for m in [re.search(p, t)] if m]
        if hits:
            found[cat] = hits
    score = sum(S["message_weights"][c] for c in found)
    label = "likely scam" if score >= S["message_scam_score"] else ("be careful" if score > 0 else "no common warning signs")
    return {"score": score, "found": found, "advice": [ADVICE[c] for c in found], "label": label}


# ------------------------------------------------------------------ trusted contacts
LEVELS = {
    "view": "Can see balances and payments. Cannot move money or stop payments.",
    "alert": "Gets an alert for warned, held, or large payments.",
    "co_approve": "Must approve payments above the co-approval limit before they go.",
}


def who_to_alert(contacts: list[dict], action: str, amount: float, S: dict) -> list[str]:
    """Names of trusted contacts to alert about a payment."""
    if action == "allow" and amount < S["alert_over"]:
        return []
    return [c["name"] for c in contacts if c["level"] in ("alert", "co_approve")]
