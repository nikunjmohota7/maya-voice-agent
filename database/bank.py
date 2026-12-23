"""Every read and write to the bank's database happens in this file.

The model never sees this file or writes a query. It can only use the tools in agent/tools.py.
"""
import random
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from settings import DATA_DIR

FOLDER = Path(__file__).parent
DATABASE = DATA_DIR / "database" / "bank.db"


def connect():
    DATABASE.parent.mkdir(exist_ok=True)
    is_new = not DATABASE.exists()
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row  # lets us write row["name"] instead of row[0]
    if is_new:
        connection.executescript((FOLDER / "bank.sql").read_text(encoding="utf-8"))
    return connection


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def all_cards():
    with closing(connect()) as db:
        return [dict(row) for row in db.execute("SELECT * FROM cards ORDER BY annual_fee, min_cibil DESC")]


# The ? marks keep the customer's words as plain data, so they can never run as a command.

def add_lead(full_name, mobile, intent, callback_time, language):
    # No 0/O or 1/I, because they are easy to confuse when read aloud.
    reference = "LUM-" + "".join(random.choices("ABCDEFGHJKLMNPQRSTUVWXYZ23456789", k=6))
    with closing(connect()) as db, db:
        db.execute("INSERT INTO leads VALUES (?, ?, ?, ?, ?, ?, ?)",
                   (reference, now(), full_name, mobile, intent, callback_time, language))
    return reference


def add_dropped_call(mobile, language, reason):
    with closing(connect()) as db, db:
        db.execute("INSERT INTO dropped_calls (created_at, mobile, language, reason) VALUES (?, ?, ?, ?)",
                   (now(), mobile, language, reason))
