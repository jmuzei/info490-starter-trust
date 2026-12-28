"""Record product events for the metrics dashboard (week 12).

Log what people do, not who they are: events store a username and an event
name, never personal details.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

from .ledger import connect
from .settings import DATA_DIR

DB_PATH = DATA_DIR / "ledger.db"


def _init(db_path: Path = DB_PATH) -> None:
    with connect(db_path) as con:
        con.execute("""CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY, ts TEXT NOT NULL, username TEXT, event TEXT NOT NULL, props TEXT)""")


def log(event: str, username: str | None = None, db_path: Path = DB_PATH, **props) -> None:
    _init(db_path)
    with connect(db_path) as con:
        con.execute("INSERT INTO events(ts, username, event, props) VALUES (?,?,?,?)",
                    (datetime.now(timezone.utc).isoformat(timespec="seconds"), username, event,
                     json.dumps(props)))


def counts(db_path: Path = DB_PATH) -> list[dict]:
    _init(db_path)
    with connect(db_path) as con:
        rows = con.execute("""SELECT event, COUNT(*) AS n, COUNT(DISTINCT username) AS users
                              FROM events GROUP BY event ORDER BY n DESC""").fetchall()
    return [dict(r) for r in rows]


def event_props(event: str, db_path: Path = DB_PATH) -> list[dict]:
    """The extra details recorded with each event of one kind."""
    _init(db_path)
    with connect(db_path) as con:
        rows = con.execute("SELECT props FROM events WHERE event=?", (event,)).fetchall()
    return [json.loads(r["props"]) for r in rows]


def funnel(steps: list[str], db_path: Path = DB_PATH) -> list[dict]:
    """How many distinct users reached each step, in order."""
    _init(db_path)
    out = []
    with connect(db_path) as con:
        for s in steps:
            n = con.execute("SELECT COUNT(DISTINCT username) AS n FROM events WHERE event=?", (s,)).fetchone()["n"]
            out.append({"step": s, "users": n})
    return out
