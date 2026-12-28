"""Main page of the starter app. Run it with:  streamlit run app.py

You rarely need to change this file. Track features live in track.py, and the
app's name, wording, fees, and rules live in settings.toml.
"""
import pandas as pd
import streamlit as st

import track
from core import auth, ledger, metrics
from core.settings import get_secret, load_settings_or_stop
from settings_schema import SCHEMA

# A typo in settings.toml shows a friendly message naming the line to fix, instead of a crash.
S = load_settings_or_stop(SCHEMA)
APP = S["app"]
st.set_page_config(page_title=APP["name"], page_icon=":material/account_balance:", layout="wide")

user = auth.login_gate(APP["name"])
if not user:
    st.stop()

if not st.session_state.get("logged_signin"):
    metrics.log("signed_in", user["username"])
    st.session_state["logged_signin"] = True

SERVICES = {
    "Stripe test mode": ["STRIPE_TEST_SECRET_KEY"],
    "Plaid Sandbox": ["PLAID_CLIENT_ID", "PLAID_SANDBOX_SECRET"],
    "M-Pesa Daraja sandbox": ["DARAJA_CONSUMER_KEY", "DARAJA_CONSUMER_SECRET", "DARAJA_SHORTCODE", "DARAJA_PASSKEY"],
}


def service_status() -> list[dict]:
    return [{"service": name, "mode": "Sandbox (test keys found)" if all(get_secret(k) for k in keys)
             else "Demo (simulated responses)"} for name, keys in SERVICES.items()]


def money(cents: int) -> str:
    return f"{APP.get('currency_symbol', '$')}{cents / 100:,.2f}"


# ---------------- shared pages ----------------
def home_page():
    st.title(APP["name"])
    st.subheader(APP["tagline"])
    st.write(APP.get("welcome", ""))
    c1, c2 = st.columns(2)
    c1.metric("Your wallet", money(ledger.balance(track.wallet(user))))
    c2.metric("Signed in as", user["name"])
    st.markdown("#### What you can do here")
    for line in track.HOME_ACTIONS:
        st.markdown(f"- {line}")
    with st.expander("Connection status"):
        st.dataframe(pd.DataFrame(service_status()), hide_index=True, width="stretch")
        st.caption("Demo mode needs no keys. Add test keys in secrets to switch a service to its sandbox.")


def account_page():
    st.title("My account")
    st.metric("Wallet balance", money(ledger.balance(track.wallet(user))))
    st.markdown("#### Plaid Sandbox: linked test bank")
    if st.button("Link a test bank account"):
        from core.sandbox import plaid_sandbox
        try:
            res = plaid_sandbox.linked_accounts()
            st.session_state["plaid"] = res
            metrics.log("bank_linked", user["username"], simulated=res["simulated"])
        except Exception as e:
            st.error(f"Could not link: {e}")
    if "plaid" in st.session_state:
        res = st.session_state["plaid"]
        st.dataframe(pd.DataFrame(res["accounts"]), hide_index=True, width="stretch")
        st.caption("Simulated accounts (demo mode)." if res["simulated"] else "Accounts from the Plaid Sandbox test bank.")
    st.markdown("#### Ledger history")
    rows = ledger.history(user["username"])
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    else:
        st.info("No transactions yet.")


def metrics_page():
    st.title("Metrics")
    st.caption("Events recorded by this prototype. Use them for your week 12 metrics dashboard.")
    st.markdown("#### Funnel")
    f = pd.DataFrame(metrics.funnel(track.FUNNEL))
    st.bar_chart(f, x="step", y="users")
    st.markdown("#### All events")
    st.dataframe(pd.DataFrame(metrics.counts()), hide_index=True, width="stretch")
    st.markdown("#### Ledger check")
    tb = ledger.trial_balance()
    if tb == 0:
        st.success("Trial balance is zero: every entry balances.")
    else:
        st.error(f"Trial balance is {tb} cents. Something posted an unbalanced entry.")


def about_page():
    st.title("About this prototype")
    about = S.get("about", {})
    st.markdown("**Built by:** " + about.get("team", "Your team name"))
    st.markdown("**Who it is for:** " + about.get("for_whom", ""))
    st.markdown("#### What is real and what is simulated")
    st.markdown(about.get("real_vs_simulated", ""))
    st.markdown("#### Known limitations")
    st.markdown(about.get("limitations", ""))
    st.warning("Prototype for a University of Illinois course. Test data only: no real money and no real personal data.")


PAGES = {"Home": home_page, **track.PAGES, "My account": account_page, "Metrics": metrics_page,
         "About": about_page}

with st.sidebar:
    st.markdown(f"### {APP['name']}")
    st.caption(APP["tagline"])
    choice = st.radio("Go to", list(PAGES), label_visibility="collapsed")
    st.divider()
    st.caption(f"Signed in as {user['name']}")
    if any(s["mode"].startswith("Demo") for s in service_status()):
        st.caption(":material/science: Some services are in demo mode (simulated).")
    if st.button("Sign out"):
        st.session_state.clear()
        st.rerun()

if st.session_state.get("last_page") != choice:
    metrics.log(f"viewed_{choice.lower().replace(' ', '_')}", user["username"])
    st.session_state["last_page"] = choice

page = PAGES[choice]
if choice in track.PAGES:
    page(user, S)
else:
    page()
