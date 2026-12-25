"""Demo content: the model portfolios everyone sees on the Risk page (the market data itself is live).
Loaded automatically the first time anyone opens the app (ensure_loaded), removed or reloaded from Admin -> Demo data.
Removing it is remembered: it doesn't come back.

The demo owner has is_demo=True and an @example.com email; it can't sign in (no password). Every demo row is flagged
is_demo=True, so remove() deletes exactly what load() added. Portfolios are well-known allocation ideas, not advice.
"""
import datetime as dt

import anvil.tables as tables
from anvil.tables import app_tables

from . import common as C

DEMO_USERS = [("Ticker Desk models", "models.demo@example.com")]
MODEL_PORTFOLIOS = [
    ("Classic 60/40", [["SPY", 60], ["AGG", 40]]),
    ("Big Tech seven", [["AAPL", 1], ["MSFT", 1], ["NVDA", 1], ["AMZN", 1], ["GOOGL", 1], ["META", 1], ["TSLA", 1]]),
    ("All-weather style", [["SPY", 30], ["TLT", 40], ["IEF", 15], ["GLD", 7.5], ["DBC", 7.5]]),
    ("Global equity", [["VTI", 60], ["VXUS", 40]]),
    ("Dividend tilt", [["SCHD", 40], ["VIG", 30], ["JNJ", 10], ["PG", 10], ["KO", 10]]),
    ("Equities + a bitcoin sleeve", [["SPY", 90], ["BTC-USD", 10]]),
]
# Tables that hold demo rows (each has an is_demo column). Children before parents.
DEMO_TABLES = ["portfolios"]


def state():
    return C.get_setting("demo", "never")  # "never" | "loaded" | "removed"


def ensure_loaded():
    """Call from the app's main data callables: loads the demo once, unless an admin removed it."""
    if state() == "never":
        _load_once()


@tables.in_transaction
def _load_once():
    """Two first visitors in the same second must not load the models twice: the second one's transaction is retried
    and then finds the mark."""
    if state() == "never":
        load()


def load():
    remove(remember=False)
    users = []
    for name, email in DEMO_USERS:
        u = app_tables.users.get(email=email) or app_tables.users.add_row(email=email, enabled=False)
        u.update(display_name=name, is_demo=True, signed_up=C.now() - dt.timedelta(days=30))
        users.append(u)
    for i, (name, holdings) in enumerate(MODEL_PORTFOLIOS):
        stamp = C.now() - dt.timedelta(minutes=len(MODEL_PORTFOLIOS) - i)
        app_tables.portfolios.add_row(owner=users[0], name=name, holdings=holdings, created=stamp, updated=stamp,
                                      is_model=True, is_demo=True)
    C.set_setting("demo", "loaded")
    return counts()


def remove(remember=True):
    for name in DEMO_TABLES:
        for r in getattr(app_tables, name).search(is_demo=True):
            r.delete()
    for u in app_tables.users.search(is_demo=True):
        u.delete()
    if remember:
        C.set_setting("demo", "removed")
    return counts()


def counts():
    out = {"users": len(app_tables.users.search(is_demo=True))}
    for name in DEMO_TABLES:
        out[name] = len(getattr(app_tables, name).search(is_demo=True))
    return out
