"""Trust, safety, and fraud track: a wallet that adds smart friction against scams.

Pages added to the app: "Send money", "Trusted contacts", "Scam check", "Report a problem", "Safety monitor".
"""
import uuid
from datetime import datetime, timedelta, timezone

import pandas as pd
import streamlit as st

from core import ledger, metrics
from core.settings import ROOT
from core.sandbox import stripe_test
import safety_rules as sr

HOME_ACTIONS = [
    "Send money: every payment is checked for scam warning signs before it leaves.",
    "When something looks wrong, get a clear warning, a cooling-off hold, or a second look from someone you trust.",
    "Paste a suspicious text or email into Scam check to see its warning signs.",
    "Report a scam or a payment you did not make, get a reference number, and freeze your wallet.",
]
FUNNEL = ["viewed_send_money", "payment_checked", "payment_sent"]


def wallet(user) -> int:
    return ledger.account(user["username"], "Wallet", "liability")


def _settle() -> int:
    return ledger.account("platform", "Partner bank settlement", "asset")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _init():
    ledger.init()
    with ledger.connect() as con:
        con.execute("CREATE TABLE IF NOT EXISTS payees (id TEXT PRIMARY KEY, username TEXT, name TEXT, added TEXT)")
        con.execute("""CREATE TABLE IF NOT EXISTS payments (id TEXT PRIMARY KEY, username TEXT, created TEXT,
            payee TEXT, amount REAL, purpose TEXT, score INTEGER, action TEXT, status TEXT, release_at TEXT)""")
        con.execute("CREATE TABLE IF NOT EXISTS contacts (id TEXT PRIMARY KEY, username TEXT, name TEXT, relationship TEXT, level TEXT)")
        con.execute("CREATE TABLE IF NOT EXISTS alerts (id TEXT PRIMARY KEY, username TEXT, created TEXT, contact TEXT, text TEXT)")
        con.execute("""CREATE TABLE IF NOT EXISTS reports (id TEXT PRIMARY KEY, username TEXT, created TEXT,
            payment_id TEXT, kind TEXT, details TEXT, status TEXT)""")
        con.execute("CREATE TABLE IF NOT EXISTS frozen (username TEXT PRIMARY KEY, since TEXT)")


def _rows(sql, *args):
    with ledger.connect() as con:
        return [dict(r) for r in con.execute(sql, args).fetchall()]


def _exec(sql, *args):
    with ledger.connect() as con:
        con.execute(sql, args)


def _is_frozen(user) -> bool:
    return bool(_rows("SELECT 1 FROM frozen WHERE username=?", user["username"]))


def _contacts(user):
    return _rows("SELECT * FROM contacts WHERE username=?", user["username"])


def _typical(user, S) -> float:
    done = _rows("SELECT amount FROM payments WHERE username=? AND status='Sent'", user["username"])
    if len(done) >= 3:
        return sum(r["amount"] for r in done) / len(done)
    return S["safety"]["typical_amount"]


def _held_total(user) -> int:
    rows = _rows("SELECT amount FROM payments WHERE username=? AND status IN ('Held', 'Waiting for approval')", user["username"])
    return sum(ledger.to_cents(r["amount"]) for r in rows)


def _alert(user, contacts, text):
    for name in contacts:
        _exec("INSERT INTO alerts VALUES (?,?,?,?,?)", uuid.uuid4().hex[:8], user["username"],
              _now().isoformat(timespec="seconds"), name, text)


class WalletFrozen(Exception):
    pass


def _complete(user, pid):
    """Move the money for a payment and mark it sent.

    Every way of sending money (send now, send anyway, end a hold, a trusted
    contact's approval) ends here, so the freeze check lives here: a frozen
    wallet can never send money, whichever path the payment took.
    """
    _init()
    if _is_frozen(user):
        raise WalletFrozen("Your wallet is frozen, so no payments can leave it. Unfreeze it on the 'Report a problem' page.")
    p = _rows("SELECT * FROM payments WHERE id=?", pid)[0]
    cents = ledger.to_cents(p["amount"])
    ledger.post(f"Payment {pid} to {p['payee']}", [(wallet(user), cents), (_settle(), -cents)], ref=pid)
    _exec("UPDATE payments SET status='Sent' WHERE id=?", pid)
    metrics.log("payment_sent", user["username"], action=p["action"])


def _create(user, d, status, release_at=None) -> str:
    pid = "P-" + uuid.uuid4().hex[:6].upper()
    _exec("INSERT INTO payments VALUES (?,?,?,?,?,?,?,?,?,?)", pid, user["username"], _now().isoformat(timespec="seconds"),
          d["payee"], d["amount"], d["purpose"], d["result"]["score"], d["result"]["action"], status, release_at)
    if d["new_payee"]:
        _exec("INSERT INTO payees VALUES (?,?,?,?)", uuid.uuid4().hex[:8], user["username"], d["payee"],
              _now().isoformat(timespec="seconds"))
    return pid


# ------------------------------------------------------------------ pages
def send_page(user, S):
    _init()
    cur = S["app"].get("currency_symbol", "$")
    T = S["safety"]
    st.title("Send money")
    w = wallet(user)
    available = ledger.balance(w) - _held_total(user)
    c1, c2 = st.columns(2)
    c1.metric("Available", f"{cur}{available / 100:,.2f}")
    c2.metric("Held or waiting", f"{cur}{_held_total(user) / 100:,.2f}")

    with st.expander("Add money with a test card (Stripe test mode)", expanded=available <= 0):
        add = st.number_input(f"Amount ({cur})", min_value=1.0, value=500.0, step=50.0)
        if st.button("Pay with test card"):
            try:
                res = stripe_test.charge_test_card(ledger.to_cents(add), S["app"].get("currency", "usd"))
                ledger.post(f"Card top-up {res['id']}", [(_settle(), ledger.to_cents(add)), (w, -ledger.to_cents(add))])
                metrics.log("wallet_topped_up", user["username"], simulated=res["simulated"])
                st.rerun()
            except Exception as e:
                st.error(str(e))

    if _is_frozen(user):
        st.error("Your wallet is frozen, so payments are blocked. Unfreeze it on the 'Report a problem' page.")
        return

    payees = [r["name"] for r in _rows("SELECT name FROM payees WHERE username=? ORDER BY added", user["username"])]
    with st.form("pay"):
        choice = st.selectbox("Pay", ["A new person or business"] + payees)
        new_name = st.text_input("Name of the new payee (use a made-up name)")
        amount = st.number_input(f"Amount ({cur})", min_value=1.0, value=50.0, step=10.0)
        purpose = st.selectbox("What is it for?", T["purposes"])
        st.markdown("**A few quick questions** (they help us spot scams; answer honestly)")
        contacted = st.checkbox("Someone contacted me and asked me to make this payment")
        secret = st.checkbox("I was asked to keep this payment secret")
        urgent = st.checkbox("I was told it must be paid right now")
        go = st.form_submit_button("Check and continue")
    if go:
        new = choice == "A new person or business"
        payee = new_name.strip() if new else choice
        if not payee:
            st.error("Add the payee's name.")
        elif ledger.to_cents(amount) > available:
            st.error("Not enough available money in your wallet. Add money above.")
        else:
            # local_hour() uses Chicago time, not the server's clock (UTC on Streamlit Cloud).
            p = sr.Payment(amount, new, _typical(user, S), purpose, contacted, secret, urgent, sr.local_hour())
            has_co = any(c["level"] == "co_approve" for c in _contacts(user))
            result = sr.assess_payment(p, T, has_co)
            st.session_state.pop("warned", None)
            st.session_state["draft"] = {"payee": payee, "amount": amount, "purpose": purpose, "new_payee": new, "result": result}
            metrics.log("payment_checked", user["username"], action=result["action"], score=result["score"])

    d = st.session_state.get("draft")
    if d:
        _decision(user, S, d)
    _my_payments(user, S)


def _decision(user, S, d):
    cur = S["app"].get("currency_symbol", "$")
    T = S["safety"]
    r = d["result"]
    contacts = _contacts(user)
    st.markdown(f"#### {cur}{d['amount']:,.2f} to {d['payee']}")
    if r["signals"]:
        st.dataframe(pd.DataFrame([{"warning sign": n.replace("_", " "), "points": p, "why it matters": e}
                                   for n, p, e in r["signals"]]), hide_index=True, width="stretch")
    st.caption(f"Risk score {r['score']} (warning at {T['warn_score']}, hold at {T['hold_score']} for new payees).")

    if r["action"] == "allow":
        st.success("No strong warning signs.")
        if st.button("Send now"):
            pid = _create(user, d, "Checking")
            _complete(user, pid)
            _alert(user, sr.who_to_alert(contacts, "allow", d["amount"], T), f"{d['payee']} was paid {cur}{d['amount']:,.2f}.")
            st.session_state.pop("draft")
            st.rerun()
    elif r["action"] == "warn":
        metrics.log("warning_shown", user["username"]) if not st.session_state.get("warned") else None
        st.session_state["warned"] = True
        st.warning("**Stop and check.** This payment has signs of a scam. Once the money leaves, it may be impossible to get back. "
                   "If someone is pressuring you, hang up and contact the organisation yourself using a number you trust.")
        sure = st.checkbox("I have checked, and I know and trust this payee")
        a, b = st.columns(2)
        if a.button("Cancel payment", type="primary"):
            metrics.log("cancelled_after_warning", user["username"])
            st.session_state.pop("draft"); st.session_state.pop("warned", None)
            st.rerun()
        if b.button("Send anyway", disabled=not sure):
            pid = _create(user, d, "Checking")
            _complete(user, pid)
            metrics.log("sent_after_warning", user["username"])
            _alert(user, sr.who_to_alert(contacts, "warn", d["amount"], T),
                   f"{d['payee']} was paid {cur}{d['amount']:,.2f} after a scam warning.")
            st.session_state.pop("draft"); st.session_state.pop("warned", None)
            st.rerun()
    elif r["action"] == "hold":
        st.error(f"**We recommend waiting.** This payment to a new payee has several warning signs, so it will be held for "
                 f"{T['hold_hours']} hours before it is sent. You can cancel it at any time during the hold. Use the time to "
                 "talk to someone you trust.")
        a, b = st.columns(2)
        if a.button("Cancel payment", type="primary"):
            metrics.log("cancelled_before_hold", user["username"])
            st.session_state.pop("draft"); st.rerun()
        if b.button(f"Hold for {T['hold_hours']} hours, then send"):
            release = (_now() + timedelta(hours=T["hold_hours"])).isoformat(timespec="minutes")
            pid = _create(user, d, "Held", release)
            metrics.log("hold_started", user["username"])
            _alert(user, sr.who_to_alert(contacts, "hold", d["amount"], T),
                   f"A payment of {cur}{d['amount']:,.2f} to {d['payee']} is on hold ({pid}).")
            st.session_state.pop("draft"); st.rerun()
    else:
        approver = next(c["name"] for c in contacts if c["level"] == "co_approve")
        st.info(f"Payments of {cur}{T['co_approve_over']:,.0f} or more need approval from **{approver}**, your trusted contact.")
        a, b = st.columns(2)
        if a.button("Cancel payment"):
            st.session_state.pop("draft"); st.rerun()
        if b.button(f"Ask {approver} to approve", type="primary"):
            pid = _create(user, d, "Waiting for approval")
            metrics.log("co_approval_requested", user["username"])
            _alert(user, [approver], f"Please approve or decline {pid}: {cur}{d['amount']:,.2f} to {d['payee']}.")
            st.session_state.pop("draft"); st.rerun()


def _my_payments(user, S):
    rows = _rows("SELECT id, created, payee, amount, purpose, score, action, status, release_at FROM payments "
                 "WHERE username=? ORDER BY created DESC", user["username"])
    if not rows:
        return
    st.markdown("#### My payments")
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    held = [r for r in rows if r["status"] == "Held"]
    if held:
        pid = st.selectbox("Held payment", [r["id"] for r in held])
        a, b = st.columns(2)
        if a.button("Cancel held payment", type="primary"):
            _exec("UPDATE payments SET status='Cancelled during hold' WHERE id=?", pid)
            metrics.log("held_cancelled", user["username"]); st.rerun()
        if b.button("End the hold now (simulates the time passing)"):
            try:
                _complete(user, pid)
                metrics.log("held_released", user["username"]); st.rerun()
            except WalletFrozen as e:
                st.error(str(e))


def contacts_page(user, S):
    _init()
    cur = S["app"].get("currency_symbol", "$")
    st.title("Trusted contacts")
    st.write("A trusted contact is someone you choose, such as an adult child, a friend, or a caregiver, who can help you "
             "spot scams. You decide how much they can do, and you can change or remove them at any time.")
    st.table(pd.DataFrame([{"level": k.replace("_", "-"), "what they can do": v} for k, v in sr.LEVELS.items()]))
    with st.form("contact"):
        name = st.text_input("Name (use a made-up name)")
        rel = st.text_input("Relationship", value="Adult child")
        level = st.selectbox("Level", list(sr.LEVELS), format_func=lambda k: k.replace("_", "-"))
        if st.form_submit_button("Add trusted contact"):
            if name.strip():
                _exec("INSERT INTO contacts VALUES (?,?,?,?,?)", uuid.uuid4().hex[:8], user["username"], name.strip(), rel, level)
                metrics.log("contact_added", user["username"], level=level); st.rerun()
            else:
                st.error("Add a name.")
    contacts = _contacts(user)
    if contacts:
        st.dataframe(pd.DataFrame(contacts).drop(columns=["username", "id"]), hide_index=True, width="stretch")
        rm = st.selectbox("Remove a contact", ["(none)"] + [c["name"] for c in contacts])
        if rm != "(none)" and st.button(f"Remove {rm}"):
            _exec("DELETE FROM contacts WHERE username=? AND name=?", user["username"], rm); st.rerun()

    waiting = _rows("SELECT * FROM payments WHERE username=? AND status='Waiting for approval'", user["username"])
    if waiting:
        st.markdown("#### Waiting for approval")
        approver = next((c["name"] for c in contacts if c["level"] == "co_approve"), "your trusted contact")
        for p in waiting:
            st.write(f"{p['id']}: {cur}{p['amount']:,.2f} to {p['payee']} ({p['purpose']})")
            a, b = st.columns(2)
            if a.button(f"Approve as {approver} (simulated)", key="a" + p["id"]):
                try:
                    _complete(user, p["id"]); metrics.log("co_approval_approved", user["username"]); st.rerun()
                except WalletFrozen as e:  # the freeze also blocks payments a trusted contact approves
                    st.error(str(e))
            if b.button(f"Decline as {approver} (simulated)", key="d" + p["id"]):
                _exec("UPDATE payments SET status='Declined by trusted contact' WHERE id=?", p["id"])
                metrics.log("co_approval_declined", user["username"]); st.rerun()
    alerts = _rows("SELECT created, contact, text FROM alerts WHERE username=? ORDER BY created DESC", user["username"])
    if alerts:
        st.markdown("#### Alerts sent to trusted contacts (simulated)")
        st.dataframe(pd.DataFrame(alerts), hide_index=True, width="stretch")
    st.caption("Design question for your team: how do you protect someone from scams without taking away their independence? "
               "Who could misuse a trusted-contact role, and how would you notice?")


def scam_check_page(user, S):
    st.title("Scam check")
    st.write("Paste a text message, email, or chat message you are unsure about. We look for common warning signs. "
             "This is a simple rule-based check: a message with no warning signs can still be a scam.")
    samples = pd.read_csv(ROOT / "data" / "synthetic_messages.csv")
    pick = st.selectbox("Or try an example from the course data", ["(type your own)"] + samples["text"].head(12).tolist())
    text = st.text_area("Message", value="" if pick == "(type your own)" else pick, height=120)
    if st.button("Check this message") and text.strip():
        res = sr.scan_message(text, S["safety"])
        metrics.log("message_checked", user["username"], label=res["label"])
        {"likely scam": st.error, "be careful": st.warning}.get(res["label"], st.success)(
            f"**{res['label'].capitalize()}** (score {res['score']})")
        for cat, hits in res["found"].items():
            st.markdown(f"- **{cat.replace('_', ' ')}** (found: {', '.join(hits)}): {sr.ADVICE[cat]}")
    st.caption("Code route: test these rules against data/synthetic_messages.csv in notebooks/scam_rules_check.ipynb, "
               "or compare them with an AI classifier. Never paste real people's messages into an AI tool.")


def report_page(user, S):
    _init()
    st.title("Report a problem")
    frozen = _is_frozen(user)
    if frozen:
        st.error("Your wallet is frozen: no payments can leave it.")
        if st.button("Unfreeze my wallet"):
            _exec("DELETE FROM frozen WHERE username=?", user["username"]); metrics.log("wallet_unfrozen", user["username"]); st.rerun()
    else:
        st.write("If you think someone has access to your account, or you are being pressured to pay, freeze your wallet first.")
        if st.button("Freeze my wallet now", type="primary"):
            _exec("INSERT OR REPLACE INTO frozen VALUES (?,?)", user["username"], _now().isoformat(timespec="seconds"))
            metrics.log("wallet_frozen", user["username"]); st.rerun()
    mine = _rows("SELECT id, payee, amount, status FROM payments WHERE username=? ORDER BY created DESC", user["username"])
    with st.form("report"):
        pid = st.selectbox("Which payment?", ["Not about one payment"] + [f"{m['id']} ({m['payee']}, {m['status']})" for m in mine])
        kind = st.selectbox("What happened?", ["I was tricked into paying (scam)", "A payment I did not make",
                                               "Wrong payee or amount", "Someone is pressuring me to pay", "Something else"])
        details = st.text_area("Tell us more (never include passwords, PINs, or codes)")
        sent = st.form_submit_button("Submit report")
    if sent:
        ref = "R-" + uuid.uuid4().hex[:6].upper()
        _exec("INSERT INTO reports VALUES (?,?,?,?,?,?,?)", ref, user["username"], _now().isoformat(timespec="seconds"),
              pid.split(" ")[0], kind, details, "Under review")
        metrics.log("report_filed", user["username"], kind=kind)
        st.success(f"Reference {ref}. We will reply within {S['app'].get('reply_days', 2)} business days.")
        if "scam" in kind or "did not make" in kind:
            st.info("Next steps for a real scam: contact your bank or mobile money provider through its official number, "
                    "and in the US report it at ReportFraud.ftc.gov. Do not pay anyone who offers to recover your money for a fee.")


def monitor_page(user, S):
    st.title("Safety monitor")
    st.caption("How the safety features are working, from events in this prototype. Use it in your fairness report and metrics dashboard.")
    c = {r["event"]: r["n"] for r in metrics.counts()}
    checked = c.get("payment_checked", 0)
    warned, held = c.get("warning_shown", 0), c.get("hold_started", 0)
    m = st.columns(4)
    m[0].metric("Payments checked", checked)
    m[1].metric("Warnings shown", warned)
    m[2].metric("Holds", held)
    m[3].metric("Reports filed", c.get("report_filed", 0))
    rows = [
        ("Warned payments the user cancelled", c.get("cancelled_after_warning", 0), warned),
        ("Warned payments sent anyway", c.get("sent_after_warning", 0), warned),
        ("Held payments cancelled during the hold", c.get("held_cancelled", 0), held),
        ("Co-approval requests declined", c.get("co_approval_declined", 0), c.get("co_approval_requested", 0)),
    ]
    st.dataframe(pd.DataFrame([{"measure": a, "count": n, "out of": d, "share": f"{n / d:.0%}" if d else "-"} for a, n, d in rows]),
                 hide_index=True, width="stretch")
    acts = pd.DataFrame(metrics.event_props("payment_checked"))
    if not acts.empty:
        st.markdown("#### What the rules decided")
        st.bar_chart(acts["action"].value_counts())
    st.caption("A warning that is always ignored protects no one, and a warning on every payment trains people to ignore it. "
               "Without knowing which payments were real scams you cannot measure false alarms: link reports to payments, "
               "and test with scripted scam scenarios.")


PAGES = {"Send money": send_page, "Trusted contacts": contacts_page, "Scam check": scam_check_page,
         "Report a problem": report_page, "Safety monitor": monitor_page}
