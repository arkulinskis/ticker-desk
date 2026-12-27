"""Practice trading (PAPER) with $100,000 that doesn't exist. Every trade needs a written reason, and 90 days later the desk asks
whether that reason held: when the app is next opened, and through a calendar file (the desk sends nothing by itself).

A trade fills at the newest price the feed has, never at one older than what the person was shown: the browser sends back the time of the
price it showed, and when the feed has a newer one (or only an old copy) nothing is traded and the new price is shown first.
Practice trades live in paper_trades, apart from the real ledger (`trades`), and are counted with the ledger's own sums: splits,
dividends, exchange rates, the same cash in SPY."""
import datetime as dt

import anvil
import anvil.server
import anvil.tables as tables
from anvil.tables import app_tables

from . import common as C
from . import Clock, Club, Feed, Ledger, Markets, Money, Since

START = 100000.0
ASK_AFTER = 90
MAX_TRADES, MAX_SYMBOLS = 200, 25
VERDICTS = {"held": "The reason held", "wrong": "The reason was wrong", "luck": "It moved for another reason", "early": "Too early to say"}
AGAIN = 90  # "too early": asked again after this many days


def _rows(me):
    return list(app_tables.paper_trades.search(tables.order_by("created", ascending=False), owner=me))


def _as_trades(rows):
    return [{"symbol": r["symbol"], "side": r["side"], "shares": r["shares"], "price": r["price"], "fee": 0.0, "date": r["price_day"], "id": r.get_id()} for r in rows]


def _due(r, today=None):
    today = today or Clock.today().isoformat()
    return bool(r["due"]) and r["due"] <= today


def due_count(user):
    """How many trades want an answer: get_me() carries it, so the desk can say it wherever the app is opened."""
    today = Clock.today().isoformat()
    return len([1 for r in app_tables.paper_trades.search(owner=user) if _due(r, today)])


def _nice(iso):
    y, m, d = iso[:10].split("-")
    return "%d %s %s" % (int(d), Markets.Clock.MONTHS[int(m) - 1], y)


def _out(r, live):
    res = Since.shown(Since.since(r["symbol"], r["price"], r["price_day"], r["bench_price"], r["bench_day"], None, live))
    out = {"id": r.get_id(), "symbol": r["symbol"], "side": r["side"], "what": "%s %s at %s %s" % ("Bought" if r["side"] == "buy" else "Sold", Ledger._shares(r["shares"]),
           Markets.fmt_num(r["price"], Markets.places_for(r["price"])), r["ccy"] or ""), "src_s": r["price_src"] or "", "reason": r["reason"], "day": r["price_day"],
           "created": C.iso(r["created"]), "due": r["due"] or "", "due_s": _nice(r["due"]) if r["due"] else "", "asking": _due(r),
           "reviews": [dict(v, verdict_s=VERDICTS.get(v.get("verdict"), "")) for v in (r["reviews"] or [])]}
    out.update(res)
    return out


@anvil.server.callable(require_user=True)
def paper_desk():
    """Everything the practice page shows. The trades and their reasons always come back, also when the feed is down."""
    me = C.require_user()
    rows = _rows(me)
    if not rows:
        return C.ok(empty=True, trades=[], start_s=Money.money(START, "USD", 0), cash_s=Money.money(START, "USD", 0), typed=True)
    if C.rate_limited("paper", 60, 600):
        return C.fail(Markets.LIMIT)
    live = Since.quotes([r["symbol"] for r in rows] + [Since.BENCH])
    out = {"trades": [_out(r, live) for r in rows], "empty": False, "start_s": Money.money(START, "USD", 0), "index": Since.BENCH_NAME}
    rep = Ledger.report(_as_trades(rows), "USD")
    if not rep.get("ok"):
        return C.ok(sums=None, problem=rep.get("error"), **out)
    b = _book(rep)
    out["sums"] = {"worth_s": Money.money(b["worth"], "USD"), "cash_s": Money.money(b["cash"], "USD"), "total_s": rep["head"]["total_s"], "tone": rep["head"]["total_tone"],
                   "pct_s": Markets.fmt_pct(b["worth"] / START - 1, 2), "rows": rep["rows"], "curve_json": rep["curve_json"], "spy_s": rep["head"]["spy_s"], "ages": rep["ages"],
                   "warnings": rep["warnings"], "stale": rep["stale"]}
    return C.ok(problem="", **out)


def _book(rep):
    """Practice cash and worth from a ledger report in dollars: start + everything gained - what is in open positions."""
    value = sum(r["value"] for r in rep["rows"])
    gained = sum(r["total"] for r in rep["rows"])
    return {"worth": START + gained, "cash": START + gained - value, "held": {r["symbol"]: r["held"] for r in rep["rows"]}}


@anvil.server.callable(require_user=True)
def paper_quote(symbol):
    """The price a practice trade would fill at now, with its time: shown before anything is traded."""
    C.require_user()
    s = Feed.clean_symbol(symbol)
    if not s:
        return C.fail("Type a symbol, like NVDA.")
    if C.rate_limited("paper_quote", 60, 600):
        return C.fail(Markets.LIMIT)
    q = Since.quotes([s]).get(s)
    if q is None:
        return C.fail(Markets.feed_down() if Feed.paused() else "No price for %s right now. Check the symbol, or type FIND and a name." % s)
    if q["old"]:
        return C.fail("The last price of %s is more than five days old (%s). A practice trade needs a current one." % (s, q["src"]))
    if q["stale"]:
        return C.fail("The feed only gives an older copy of this price (%s). Try again in a minute." % q["src"])
    return C.ok(symbol=s, name=q["meta"].get("longName") or q["meta"].get("shortName") or s, price=q["price"], price_s="%s %s" % (q["price_s"], q["ccy"]), at=q["at"],
                src_s=q["src"], unit=Money.UNIT_NAMES.get(q["ccy"], ""))


@anvil.server.callable(require_user=True)
def paper_trade(symbol, side, shares, reason, shown_at):
    """shown_at = the time (epoch) of the price the person saw. A newer price means: look first, then trade."""
    return Club._answer(_trade, symbol, side, shares, reason, shown_at)


def _trade(symbol, side, shares, reason, shown_at):
    me = C.require_user()
    why = C.text(reason, 1500, multiline=True)
    s = Feed.clean_symbol(symbol)
    if not s:
        raise Club.Refused("Type a symbol, like NVDA.")
    if side not in ("buy", "sell"):
        raise Club.Refused("A trade is a buy or a sell.")
    try:
        n = Ledger._num(shares)
    except ValueError:
        n = None
    if n is None or not 0 < n <= 1e8:
        raise Club.Refused("How many shares? A number above 0.")
    if len(why) < 15 or len(why.split()) < 3:
        raise Club.Refused("Write your reason in a sentence. In %d days the desk shows it to you again and asks if it held." % ASK_AFTER)
    if C.rate_limited("paper_trade", 40, 3600):
        raise Club.Refused("That's a lot of trades in one hour. Please try again later.")
    q = paper_quote(s)
    if not q.get("ok"):
        return q
    if not isinstance(shown_at, (int, float)) or int(shown_at) != q["at"]:
        return dict(C.fail("The price moved on while you were writing: it is %s now (%s). Look again, then trade." % (q["price_s"], q["src_s"])), quote=q)
    rows = _rows(me)
    if len(rows) >= MAX_TRADES:
        raise Club.Refused("A practice portfolio holds up to %d trades. Start again to clear it." % MAX_TRADES)
    syms = {r["symbol"] for r in rows}
    if s not in syms and len(syms) >= MAX_SYMBOLS:
        raise Club.Refused("Up to %d different symbols." % MAX_SYMBOLS)
    live = Since.quotes([s, Since.BENCH])
    price, bench = live.get(s), live.get(Since.BENCH)
    if price is None or price["at"] != q["at"]:
        raise Club.Refused("The price just changed. Look again, then trade.")
    ccy, unit = Money.major(price["ccy"])
    rate = Money.rates_now({ccy}).get(ccy)
    if rate is None:
        raise Club.Refused("No exchange rate for %s right now. Try again in a minute." % ccy)
    cash, held = START, 0.0
    if rows:
        rep = Ledger.report(_as_trades(rows), "USD")
        if not rep.get("ok"):
            raise Club.Refused(str(rep.get("error")))
        if any("left out of every total" in w for w in rep["warnings"]):
            raise Club.Refused("Some of your symbols have no price right now, so your practice cash can't be worked out. Try again in a minute.")
        b = _book(rep)
        cash, held = b["cash"], b["held"].get(s, 0.0)
    if side == "sell" and n > held + 1e-6:
        raise Club.Refused("You hold %s of %s, so you can't sell %s." % (Ledger._shares(held) if held > 1e-9 else "none", s, Ledger._shares(n)))
    cost = n * price["price"] / unit * rate
    if side == "buy" and cost > cash + 0.005:
        raise Club.Refused("That costs %s and you have %s of practice cash left." % (Money.money(cost, "USD"), Money.money(cash, "USD")))
    row = {"symbol": s, "side": side, "shares": n, "price": float(price["price"]), "ccy": price["ccy"], "price_day": price["day"], "price_src": price["src"],
           "bench_price": float(bench["price"]) if bench else None, "bench_day": bench["day"] if bench else None, "reason": why,
           "due": (Clock.today() + dt.timedelta(days=ASK_AFTER)).isoformat(), "reviews": []}
    return _keep(me, row, len(rows))


@tables.in_transaction
def _keep(me, row, expect):
    """The person's own row is the lock: two trades sent in the same second can't both spend the same cash."""
    me = app_tables.users.get_by_id(me.get_id())
    if me is None:
        raise Club.Refused("Sign in again to go on.")
    me["last_seen"] = C.now()
    if len(app_tables.paper_trades.search(owner=me)) != expect:
        raise Club.Refused("Another practice trade was made at the same moment. Look at your cash, then try again.")
    app_tables.paper_trades.add_row(owner=me, created=C.now(), **row)
    return C.ok(due=_nice(row["due"]))


@anvil.server.callable(require_user=True)
def paper_review(trade_id, verdict, text):
    """The answer after 90 days, kept with the numbers of that moment. The reason itself can't be changed afterwards."""
    def go():
        me = C.require_user()
        r = C.row_by_id(app_tables.paper_trades, trade_id)
        if r is None or r["owner"] != me:
            raise Club.Refused("That trade is gone.")
        if verdict not in VERDICTS:
            raise Club.Refused("Pick one of the four answers.")
        if not _due(r):
            raise Club.Refused("This one isn't due yet: the desk asks on %s." % (_nice(r["due"]) if r["due"] else "a later day"))
        t = C.text(text, 1000, multiline=True)
        if verdict in ("held", "wrong", "luck") and len(t) < 5:
            raise Club.Refused("Add a few words: what happened?")
        res = Since.shown(Since.since(r["symbol"], r["price"], r["price_day"], r["bench_price"], r["bench_day"], None, Since.quotes([r["symbol"], Since.BENCH])))
        return _review_tx(trade_id, {"verdict": verdict, "text": t, "when": Clock.today().isoformat(), "ret_s": res["ret_s"], "bench_s": res["bench_s"]})
    return Club._answer(go)


@tables.in_transaction
def _review_tx(trade_id, entry):
    r = app_tables.paper_trades.get_by_id(trade_id)
    if r is None or not _due(r):
        return C.ok(already=True)
    r.update(reviews=(r["reviews"] or []) + [entry], due=(Clock.today() + dt.timedelta(days=AGAIN)).isoformat() if entry["verdict"] == "early" else None)
    return C.ok(already=False)


@anvil.server.callable(require_user=True)
def paper_reset():
    me = C.require_user()
    for r in _rows(me):
        r.delete()
    return C.ok()


@anvil.server.callable(require_user=True)
def paper_calendar():
    """The days on which the desk will ask, as a calendar file."""
    rows = [r for r in _rows(C.require_user()) if r["due"]]
    if not rows:
        return C.fail("Nothing to ask about yet. Make a practice trade first.")
    today = Clock.today().isoformat()
    ev = [("p" + r.get_id(), max(r["due"], today), "Did your reason for %s hold?" % r["symbol"], "Practice trade of %s: %s %s at %s %s.\nYour reason: %s\nAnswer it in Ticker Desk, page PAPER. Practice money, not advice." % (
        r["price_day"], "bought" if r["side"] == "buy" else "sold", Ledger._shares(r["shares"]), Markets.fmt_num(r["price"]), r["ccy"], r["reason"])) for r in rows]
    return anvil.BlobMedia("text/calendar", Since.ics(ev, "Practice trades to look back on").encode("utf-8"), name="practice-reviews.ics")


@anvil.server.callable(require_user=True)
def paper_export():
    """The practice trades with their reasons and answers, as a CSV."""
    import csv
    import io
    rows = _rows(C.require_user())
    if not rows:
        return C.fail("No practice trades yet.")
    live = Since.quotes([r["symbol"] for r in rows] + [Since.BENCH])
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\r\n")
    w.writerow(["PRACTICE MONEY", "day of the price", "side", "symbol", "shares", "price", "currency", "price time, source, delay", "reason", "since (dividends included)", "index since", "answers"])
    for r in rows:
        x = _out(r, live)
        w.writerow([Since.cell(v) for v in ["practice", r["price_day"], r["side"], r["symbol"], r["shares"], r["price"], r["ccy"], r["price_src"], r["reason"], x["ret_s"], x["bench_s"],
                                            " | ".join("%s: %s. %s" % (v["when"], v["verdict_s"], v["text"]) for v in x["reviews"])]])
    return anvil.BlobMedia("text/csv", ("\ufeff" + out.getvalue()).encode("utf-8"), name="ticker-desk-practice.csv")
