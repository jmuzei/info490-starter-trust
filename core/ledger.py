"""A mock double-entry ledger.

Every movement of money is an *entry* made of two or more *lines*. Each line
moves money into (debit, positive) or out of (credit, negative) an account,
and the lines of an entry always add up to zero. That rule is how real
financial systems make sure money is never created or lost by mistake.

Amounts are stored in cents (whole numbers) to avoid rounding errors.

Account types:
  asset      something the business holds (bank settlement account, loans it made)
  liability  something the business owes (customer wallet balances)
  income     money the business earned (fees, premiums, interest)
  expense    money the business spent (claims paid, losses)
"""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .settings import DATA_DIR

DB_PATH = DATA_DIR / "ledger.db"
TYPES = {"asset", "liability", "income", "expense", "equity"}


class LedgerError(Exception):
    pass


@contextmanager
def connect(db_path: Path = DB_PATH):
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally:
        con.close()


def init(db_path: Path = DB_PATH) -> None:
    with connect(db_path) as con:
        con.executescript(
            """
            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY, owner TEXT NOT NULL, name TEXT NOT NULL,
                type TEXT NOT NULL, currency TEXT NOT NULL, UNIQUE(owner, name));
            CREATE TABLE IF NOT EXISTS entries (
                id INTEGER PRIMARY KEY, ts TEXT NOT NULL, description TEXT NOT NULL, ref TEXT);
            CREATE TABLE IF NOT EXISTS lines (
                entry_id INTEGER NOT NULL REFERENCES entries(id),
                account_id INTEGER NOT NULL REFERENCES accounts(id),
                amount_cents INTEGER NOT NULL);
            """
        )


def account(owner: str, name: str, type_: str, currency: str = "USD", db_path: Path = DB_PATH) -> int:
    """Return the id of an account, creating it if needed."""
    if type_ not in TYPES:
        raise LedgerError(f"Unknown account type {type_!r}")
    init(db_path)
    with connect(db_path) as con:
        row = con.execute("SELECT id FROM accounts WHERE owner=? AND name=?", (owner, name)).fetchone()
        if row:
            return row["id"]
        cur = con.execute("INSERT INTO accounts(owner, name, type, currency) VALUES (?,?,?,?)",
                          (owner, name, type_, currency))
        return cur.lastrowid


def post(description: str, lines: list[tuple[int, int]], ref: str | None = None, db_path: Path = DB_PATH) -> int:
    """Record an entry. `lines` is a list of (account_id, amount_cents).

    Debits are positive, credits negative, and they must add up to zero.
    """
    if len(lines) < 2:
        raise LedgerError("An entry needs at least two lines.")
    if sum(a for _, a in lines) != 0:
        raise LedgerError("Entry does not balance: debits and credits must add up to zero.")
    if any(a == 0 for _, a in lines):
        raise LedgerError("Lines cannot be zero.")
    init(db_path)
    with connect(db_path) as con:
        cur = con.execute("INSERT INTO entries(ts, description, ref) VALUES (?,?,?)",
                          (datetime.now(timezone.utc).isoformat(timespec="seconds"), description, ref))
        entry_id = cur.lastrowid
        con.executemany("INSERT INTO lines(entry_id, account_id, amount_cents) VALUES (?,?,?)",
                        [(entry_id, acc, amt) for acc, amt in lines])
        return entry_id


def transfer(description: str, from_account: int, to_account: int, amount_cents: int,
             ref: str | None = None, db_path: Path = DB_PATH) -> int:
    """Move money: debit `to_account`, credit `from_account`."""
    if amount_cents <= 0:
        raise LedgerError("Amount must be positive.")
    return post(description, [(to_account, amount_cents), (from_account, -amount_cents)], ref, db_path)


def raw_balance(account_id: int, db_path: Path = DB_PATH) -> int:
    init(db_path)
    with connect(db_path) as con:
        row = con.execute("SELECT COALESCE(SUM(amount_cents),0) AS s FROM lines WHERE account_id=?",
                          (account_id,)).fetchone()
        return row["s"]


def balance(account_id: int, db_path: Path = DB_PATH) -> int:
    """Balance as a person would read it: positive for a funded wallet or a loan owed."""
    init(db_path)
    with connect(db_path) as con:
        t = con.execute("SELECT type FROM accounts WHERE id=?", (account_id,)).fetchone()["type"]
    raw = raw_balance(account_id, db_path)
    return -raw if t in {"liability", "income", "equity"} else raw


def history(owner: str, db_path: Path = DB_PATH) -> list[dict]:
    """All entries touching an owner's accounts, newest first."""
    init(db_path)
    with connect(db_path) as con:
        rows = con.execute(
            """SELECT e.id, e.ts, e.description, a.name AS account, l.amount_cents, a.type
               FROM lines l JOIN entries e ON e.id=l.entry_id JOIN accounts a ON a.id=l.account_id
               WHERE a.owner=? ORDER BY e.id DESC""", (owner,)).fetchall()
    out = []
    for r in rows:
        signed = -r["amount_cents"] if r["type"] in {"liability", "income", "equity"} else r["amount_cents"]
        out.append({"entry": r["id"], "time (UTC)": r["ts"], "description": r["description"],
                    "account": r["account"], "change": signed / 100})
    return out


def trial_balance(db_path: Path = DB_PATH) -> int:
    """Sum of every line in the ledger. Must always be zero."""
    init(db_path)
    with connect(db_path) as con:
        return con.execute("SELECT COALESCE(SUM(amount_cents),0) AS s FROM lines").fetchone()["s"]


def to_cents(amount: float) -> int:
    return int(round(amount * 100))
