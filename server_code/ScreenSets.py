"""Saved layouts (SAVE name, then just the name): a named set of up to six panes that open together. A pane is one of
    {"k": "chart", "s": "NVDA", "r": "1Y", "o": "line,sma50"}     a price chart with its studies
    {"k": "vs", "s": "NVDA,AMD", "r": "1Y"}                      a comparison
    {"k": "news", "s": "NVDA"}                                   headlines ("" = the whole market)
    {"k": "list", "s": "JPM,BAC,GS"}                             quotes
    {"k": "board", "s": "fx"}                                    one part of the world board
Only market screens can be in one. Holdings, practice trades, notes and club rooms have no pane kind, so a shared link can't carry them:
the link holds exactly these fields and the layout's name."""
import re

import anvil.server
import anvil.tables as tables
from anvil.tables import app_tables

from . import common as C
from . import Feed, Markets

MAX_PANES, MAX_LAYOUTS = 6, 30
STUDIES = ("candle", "line", "sma20", "sma50", "sma200", "bb", "rsi", "vol")
BOARDS = {k: (t, rows) for k, t, rows in Markets.BOARD}
NAME = re.compile(r"^[A-Z][A-Z0-9 ]{1,23}$")


def clean_pane(p):
    """One pane as it may be stored, or None."""
    if not isinstance(p, dict):
        return None
    k, s = p.get("k"), str(p.get("s") or "")[:160]
    syms = [Feed.clean_symbol(x) for x in s.split(",") if x.strip()]
    if k == "board":
        return {"k": "board", "s": s} if s in BOARDS else None
    if k == "news" and not syms:
        return {"k": "news", "s": ""}
    if not syms or None in syms:
        return None
    rng = p.get("r") if p.get("r") in Feed.RANGES else "1Y"
    if k == "chart":
        opts = [x for x in str(p.get("o") or "").split(",") if x in STUDIES]
        return {"k": "chart", "s": syms[0], "r": rng, "o": ",".join(dict.fromkeys(opts))}
    if k == "vs" and 2 <= len(dict.fromkeys(syms)) <= Markets.COMPARE_MAX:
        return {"k": "vs", "s": ",".join(dict.fromkeys(syms)), "r": rng}
    if k == "news":
        return {"k": "news", "s": syms[0]}
    if k == "list":
        return {"k": "list", "s": ",".join(list(dict.fromkeys(syms))[:20])}
    return None


def clean_panes(panes):
    if not isinstance(panes, list):
        return []
    return [p for p in (clean_pane(x) for x in panes[:MAX_PANES]) if p]


def clean_name(name):
    n = re.sub(r"\s+", " ", C.text(name, 40)).upper()
    return n if NAME.match(n) else None


def _open(p):
    if p["k"] == "chart":
        return Markets.get_chart(p["s"], p["r"])
    if p["k"] == "vs":
        return Markets.get_compare(p["s"].split(","), p["r"])
    if p["k"] == "news":
        r = Markets.get_news(p["s"] or None)
        return dict(r, items=r["items"][:6]) if r.get("ok") else r
    if p["k"] == "list":
        return Markets.get_quotes(p["s"].split(","))
    title, rows = BOARDS[p["s"]]
    data, fetched, stale, _n = Feed.spark([s for s, _x in rows])
    if not data:
        return C.fail(Markets.feed_down())
    return C.ok(title=title, stale=stale, fetched=fetched, rows=[Markets.quote_row(s, data[s]["meta"], data[s]["c"], n) for s, n in rows if s in data])


@anvil.server.callable
def open_panes(panes):
    """The content of a layout's panes, in order. Anyone may ask: everything in it is a public market screen."""
    good = clean_panes(panes)
    if not good:
        return C.fail("There is no screen in this layout.")
    if C.rate_limited("panes", 40, 600):
        return C.fail(Markets.LIMIT)
    return C.ok(panes=[dict(p, d=_open(p)) for p in good], dropped=max(0, len(panes) - len(good)))


def _out(r):
    return {"name": r["name"], "panes": clean_panes(r["panes"])}


def names_of(user):
    return [r["name"] for r in app_tables.layouts.search(tables.order_by("name"), owner=user)]


@anvil.server.callable(require_user=True)
def my_layouts():
    seen, out = set(), []
    for r in app_tables.layouts.search(tables.order_by("updated", ascending=False), owner=C.require_user()):
        if r["name"] not in seen:
            seen.add(r["name"])
            out.append(_out(r))
    return sorted(out, key=lambda x: x["name"])


@anvil.server.callable(require_user=True)
def save_layout(name, panes):
    me = C.require_user()
    n, good = clean_name(name), clean_panes(panes)
    if not n:
        return C.fail("A layout's name has 2 to 24 letters or digits and starts with a letter, like MORNING.")
    if not good:
        return C.fail("There is no market screen to save. Charts, comparisons, headlines, quote lists and boards can be in a layout.")
    if C.rate_limited("save_layout", 60, 3600):
        return C.fail("That's a lot of saving in one hour. Please try again later.")
    return _save_tx(me.get_id(), n, good)


@tables.in_transaction
def _save_tx(user_id, name, panes):
    me = app_tables.users.get_by_id(user_id)
    rows = list(app_tables.layouts.search(owner=me, name=name))
    if not rows and len(app_tables.layouts.search(owner=me)) >= MAX_LAYOUTS:
        return C.fail("You can keep up to %d layouts. Delete one first." % MAX_LAYOUTS)
    for extra in rows[1:]:
        extra.delete()
    if rows:
        rows[0].update(panes=panes, updated=C.now())
    else:
        app_tables.layouts.add_row(owner=me, name=name, panes=panes, updated=C.now())
    return C.ok(name=name)


@anvil.server.callable(require_user=True)
def add_screen(name, pane):
    """One more screen for the layout with this name (a new layout when there is none). Read and written in one step: two quick SAVEs keep both."""
    me = C.require_user()
    n, good = clean_name(name), clean_pane(pane)
    if not n:
        return C.fail("A layout's name has 2 to 24 letters or digits and starts with a letter, like MORNING.")
    if not good:
        return C.fail("This screen can't be in a layout. Charts, comparisons, headlines, your watchlist and the markets board can.")
    if C.rate_limited("save_layout", 60, 3600):
        return C.fail("That's a lot of saving in one hour. Please try again later.")
    return _add_tx(me.get_id(), n, good)


@tables.in_transaction
def _add_tx(user_id, name, pane):
    me = app_tables.users.get_by_id(user_id)
    if me is None:
        return C.fail("Sign in again to go on.")
    me["last_seen"] = C.now()  # two first SAVEs of one name at the same moment meet on this row: one of them runs again
    rows = list(app_tables.layouts.search(owner=me, name=name))
    if not rows and len(app_tables.layouts.search(owner=me)) >= MAX_LAYOUTS:
        return C.fail("You can keep up to %d layouts. Delete one first." % MAX_LAYOUTS)
    have = clean_panes(rows[0]["panes"]) if rows else []
    if pane in have:
        return C.ok(name=name, count=len(have), added=False)
    if len(have) >= MAX_PANES:
        return C.fail("%s already has six screens. Remove one first, or pick a new name." % name)
    if rows:
        rows[0].update(panes=have + [pane], updated=C.now())
    else:
        app_tables.layouts.add_row(owner=me, name=name, panes=[pane], updated=C.now())
    return C.ok(name=name, count=len(have) + 1, added=True)


@anvil.server.callable(require_user=True)
def delete_layout(name):
    for r in app_tables.layouts.search(owner=C.require_user(), name=clean_name(name) or ""):
        r.delete()
    return C.ok()
