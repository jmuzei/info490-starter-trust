"""A simple login for prototypes.

Passwords are stored as salted hashes (PBKDF2), never as plain text. Even so,
this is a teaching login: use only test accounts, never real people's
passwords. A real product would use a proven identity provider with
multi-factor authentication.
"""
import hashlib
import hmac
import json
import re
import secrets as pysecrets
from pathlib import Path

from .settings import DATA_DIR

USERS_FILE = DATA_DIR / "users.json"
ITERATIONS = 200_000
DEMO_USER = ("demo", "fintech-490-demo", "Demo Student")  # test account, shown on the login page
# Names the app uses for its own ledger accounts (for example the "platform" accounts that
# collect fees from everyone). Nobody may sign up with them: a user called "platform" would
# otherwise see the platform's ledger history, which touches every customer's transactions.
RESERVED_USERNAMES = {"platform", "admin", "administrator", "root", "system", "group"}


def _hash(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), ITERATIONS).hex()


def _load(path: Path = USERS_FILE) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def _save(users: dict, path: Path = USERS_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(users, indent=2), encoding="utf-8")


def create_user(username: str, password: str, display_name: str, path: Path = USERS_FILE) -> None:
    username = username.strip().lower()
    if not re.fullmatch(r"[a-z0-9_.-]{3,30}", username):
        raise ValueError("Username: 3-30 letters, numbers, dots, dashes, or underscores.")
    if username in RESERVED_USERNAMES:
        raise ValueError("That username is reserved for the app itself. Please choose another.")
    if len(password) < 10:
        raise ValueError("Password must be at least 10 characters.")
    users = _load(path)
    if username in users:
        raise ValueError("That username is taken.")
    salt = pysecrets.token_hex(16)
    users[username] = {"salt": salt, "hash": _hash(password, salt), "name": display_name.strip() or username}
    _save(users, path)


def verify(username: str, password: str, path: Path = USERS_FILE) -> dict | None:
    if username.strip().lower() in RESERVED_USERNAMES:
        return None  # reserved names can never sign in, even if one was created before this check existed
    user = _load(path).get(username.strip().lower())
    if not user:
        return None
    if hmac.compare_digest(user["hash"], _hash(password, user["salt"])):
        return {"username": username.strip().lower(), "name": user["name"]}
    return None


def ensure_demo_user(path: Path = USERS_FILE) -> None:
    if DEMO_USER[0] not in _load(path):
        create_user(*DEMO_USER, path=path)


def login_gate(app_name: str) -> dict | None:
    """Show the login and sign-up form. Returns the signed-in user, or None."""
    import streamlit as st

    if st.session_state.get("user"):
        return st.session_state["user"]

    ensure_demo_user()
    st.title(app_name)
    st.caption("Prototype built in INFO 490. Test accounts only: never use a real password.")
    tab_in, tab_up = st.tabs(["Sign in", "Create a test account"])
    with tab_in:
        with st.form("signin"):
            u = st.text_input("Username")
            p = st.text_input("Password", type="password")
            if st.form_submit_button("Sign in"):
                user = verify(u, p)
                if user:
                    st.session_state["user"] = user
                    st.rerun()
                st.error("Username or password not recognized.")
        st.info(f"Try the demo account: username **{DEMO_USER[0]}**, password **{DEMO_USER[1]}**")
    with tab_up:
        with st.form("signup"):
            n = st.text_input("Display name")
            u2 = st.text_input("Choose a username")
            p2 = st.text_input("Choose a password (10+ characters, not one you use anywhere else)", type="password")
            if st.form_submit_button("Create test account"):
                try:
                    create_user(u2, p2, n)
                    st.success("Account created. Sign in on the first tab.")
                except ValueError as e:
                    st.error(str(e))
    return None
