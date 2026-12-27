"""What members keep: a watchlist, saved portfolios (for Risk) and saved backtest runs. Model portfolios (is_model,
from DemoData) are shown to everyone as starting points. Price levels and dated notes on a ticker live here too."""
import datetime as dt

import anvil.server
from anvil.tables import app_tables
import anvil.tables as tables

from . import common as C
from . import Clock, DemoData, Feed, Markets, Money, Quant

STARTERS = ["SPY", "AAPL", "MSFT", "NVDA", "BTC-USD"]
MAX_WATCH = 40
MAX_LEVELS = 15   # each symbol with a price level costs one more (cached) history request
MAX_NOTES = 300


# ------------------------------------------------------------------------------------------------ watchlist
def _watch_rows(me):
    return list(app_tables.watchlist.search(tables.order_by("position"), owner=me))


@anvil.server.callable(require_user=True)
def get_watchlist():
    """The member's symbols with live quotes (one batched request, cached a minute)."""
    me = C.require_user()
    rows = _watch_rows(me)
    syms = [r["symbol"] for r in rows]
    if not syms:
        return C.ok(rows=[], symbols=[], fetched=None, stale=False, starters=STARTERS)
    data, fetched, stale, failed = Feed.spark(syms)
    out = []
    counts = {}
    for n in app_tables.ticker_notes.search(owner=me):
        counts[n["symbol"]] = counts.get(n["symbol"], 0) + 1
    for row in rows:
        s = row["symbol"]
        if s in data:
            q = Markets.quote_row(s, data[s]["meta"], data[s]["c"])
        else:  # keep it on the list even when the feed has no answer for it right now
            q = {"symbol": s, "name": "No quote right now", "last": None, "last_s": "–", "chg_s": "–", "pct": None,
                 "pct_s": "–", "tone": "flat", "spark": [], "ccy": "", "at": None, "age_s": "", "old": False, "src_s": "", "src_long": ""}
        q["notes"] = counts.get(s, 0)
        q["level"] = level_state(row, data.get(s))
        out.append(q)
    rates = Money.rates_now({Money.major(d["meta"].get("currency"))[0] for d in data.values()})
    relief = Markets.relief([(q, data[q["symbol"]], Money.traded(data[q["symbol"]]["meta"], rates)) for q in out if q["symbol"] in data],
                            Markets.TRADED_NOTE)
    return C.ok(rows=out, symbols=syms, fetched=fetched, stale=stale or failed > 0, starters=STARTERS, relief=relief,
                ages=Markets.ages(out), status=Clock.status())


# ------------------------------------------------------------------------------------------------ price levels
def level_state(row, spark):
    """Has the price reached the levels someone set, also while they were away? Looks at every daily high and low after the
    day it was set (New York or local exchange days), that day's close, and today's prices so far.
    None without levels, else {"above", "below", "text", "hit", "when"}."""
    above, below, since = row["above"], row["below"], row["level_set"]
    if (above is None and below is None) or since is None:
        return None
    parts = []
    if above is not None:
        parts.append("above %s" % Markets.fmt_num(above, Markets.places_for(above)))
    if below is not None:
        parts.append("below %s" % Markets.fmt_num(below, Markets.places_for(below)))
    out = {"above": above, "below": below, "want": " or ".join(parts), "hit": False, "checked": True}
    points, factor = [], (lambda d: 1.0)  # (when text, high, low)
    try:
        h, _f, _s = Feed.history(row["symbol"], since.date().isoformat())
        off = int(h["meta"].get("gmtoffset") or 0)
        day0 = (since + dt.timedelta(seconds=off)).date().isoformat()
        splits = h["split"]
        f = 1.0
        for d, x in splits:
            if d > day0:
                f *= x
        above, below = above / f if above is not None else None, below / f if below is not None else None
        for i, d in enumerate(h["d"]):
            if d > day0:
                points.append((d, h["h"][i], h["l"][i]))
            elif d == day0 and i < len(h["d"]) - 1:
                points.append((d, h["c"][i], h["c"][i]))
    except (Feed.FeedDown, Feed.NotFound):
        out["checked"] = False
    if spark:
        t0 = since.timestamp()
        for t, c in zip(spark.get("t") or [], spark["c"]):
            if t >= t0:
                points.append(("today", c, c))
        last, at = spark["meta"].get("regularMarketPrice"), spark["meta"].get("regularMarketTime")
        if last is not None and at and at >= t0:
            points.append(("today", last, last))
    else:
        out["checked"] = False
    for when, hi, lo in points:
        up, down = above is not None and hi >= above, below is not None and lo <= below
        if up or down:
            nice = "today" if when == "today" else "on %d %s" % (int(when[8:]), Clock.MONTHS[int(when[5:7]) - 1])
            level = row["above"] if up else row["below"]
            out.update(hit=True, text="Went %s %s %s" % ("above" if up else "below", Markets.fmt_num(level, Markets.places_for(level)), nice))
            return out
    out["text"] = ("Waiting for %s" if out["checked"] else "Couldn't check %s just now") % out["want"]
    return out


@anvil.server.callable(require_user=True)
def set_level(symbol, above=None, below=None):
    """A price to watch for on a watchlist symbol. Both empty = remove. Replaces the earlier levels and starts counting now."""
    me = C.require_user()
    s = Feed.clean_symbol(symbol)
    row = app_tables.watchlist.get(owner=me, symbol=s) if s else None
    if row is None:
        return C.fail("Put the symbol on your watchlist first.")
    vals = []
    for v in (above, below):
        if v is None or (isinstance(v, str) and not v.strip()):
            vals.append(None)
            continue
        try:
            x = float(str(v).replace(",", ""))
        except ValueError:
            return C.fail("A price level must be a number, like 125.50.")
        if not 0 < x < 1e9:
            return C.fail("A price level must be above 0.")
        vals.append(x)
    hi, lo = vals
    if hi is None and lo is None:
        row.update(above=None, below=None, level_set=None)
        return C.ok(removed=True)
    if row["level_set"] is None and len([r for r in _watch_rows(me) if r["level_set"]]) >= MAX_LEVELS:
        return C.fail("Up to %d symbols can have a price level." % MAX_LEVELS)
    data, _f, _st, _n = Feed.spark([s])
    last = ((data.get(s) or {}).get("meta") or {}).get("regularMarketPrice")
    if last is None:
        return C.fail(Markets.feed_down())
    if hi is not None and last >= hi:
        return C.fail("%s is already above that: it is at %s." % (s, Markets.fmt_num(last, Markets.places_for(last))))
    if lo is not None and last <= lo:
        return C.fail("%s is already below that: it is at %s." % (s, Markets.fmt_num(last, Markets.places_for(last))))
    row.update(above=hi, below=lo, level_set=C.now())
    return C.ok(removed=False)


# ------------------------------------------------------------------------------------------------ notes on a ticker
def _note(r):
    return {"id": r.get_id(), "symbol": r["symbol"], "text": r["text"], "created": C.iso(r["created"]),
            "price_s": "" if r["price"] is None else "%s %s" % (Markets.fmt_num(r["price"], Markets.places_for(r["price"])), r["ccy"] or ""),
            "src_s": r["price_src"] or ("" if r["price"] is None else "Yahoo, delay not kept")}


@anvil.server.callable(require_user=True)
def ticker_notes(symbol):
    """The member's own notes on one symbol, newest first."""
    me = C.require_user()
    s = Feed.clean_symbol(symbol)
    if not s:
        return []
    return [_note(r) for r in app_tables.ticker_notes.search(tables.order_by("created", ascending=False), owner=me, symbol=s)]


@anvil.server.callable(require_user=True)
def add_note(symbol, text):
    """Keep a thought with the date and the price of this moment, so it can be judged later."""
    me = C.require_user()
    s, t = Feed.clean_symbol(symbol), C.text(text, 1000)
    if not s:
        return C.fail("That isn't a symbol.")
    if len(t) < 2:
        return C.fail("Write a note first.")
    if C.rate_limited("add_note", 60, 3600):
        return C.fail("That's a lot of notes in one hour. Please try again later.")
    if len(app_tables.ticker_notes.search(owner=me)) >= MAX_NOTES:
        return C.fail("You can keep up to %d notes. Delete one first." % MAX_NOTES)
    data, _f, _st, _n = Feed.spark([s])  # no price right now: the note is kept without one
    m = (data.get(s) or {}).get("meta") or {}
    r = app_tables.ticker_notes.add_row(owner=me, symbol=s, text=t, price=m.get("regularMarketPrice"), ccy=m.get("currency") or "",
                                        price_src=Clock.stamp(m, s) if m.get("regularMarketPrice") is not None else None, created=C.now())
    return C.ok(note=_note(r))


@anvil.server.callable(require_user=True)
def delete_note(note_id):
    me = C.require_user()
    r = C.row_by_id(app_tables.ticker_notes, note_id)
    if r is None:
        return C.ok()
    if r["owner"] != me:
        return C.fail("You can only delete your own notes.")
    r.delete()
    return C.ok()


@anvil.server.callable(require_user=True)
def watch_symbols():
    """Just the symbols (cheap): the chart page asks whether its symbol is on the list."""
    me = C.require_user()
    return [r["symbol"] for r in _watch_rows(me)]


@anvil.server.callable(require_user=True)
def add_watch(symbols):
    """Add one symbol or a list. Already-there symbols are skipped; a symbol Yahoo has never heard of is refused."""
    me = C.require_user()
    if isinstance(symbols, str):
        symbols = [symbols]
    if not isinstance(symbols, list) or not symbols:
        return C.fail("Type a symbol to add.")
    clean = []
    for x in symbols[:MAX_WATCH]:
        s = Feed.clean_symbol(x)
        if not s:
            return C.fail("%r isn't a symbol." % (str(x)[:20],))
        clean.append(s)
    if C.rate_limited("add_watch", 60, 600):
        return C.fail(Markets.LIMIT)
    rows = _watch_rows(me)
    have = {r["symbol"] for r in rows}
    new = [s for s in dict.fromkeys(clean) if s not in have]
    if len(have) + len(new) > MAX_WATCH:
        return C.fail("A watchlist holds up to %d symbols." % MAX_WATCH)
    if len(new) == 1 and new[0] not in STARTERS:  # one typed symbol: make sure it exists before keeping it
        try:
            Feed.chart(new[0], "5D")
        except Feed.NotFound:
            return C.fail("No market has a symbol %s. Type FIND and a name to look it up." % new[0])
        except Feed.FeedDown:
            pass  # the feed is down: keep it, the list shows "no quote right now"
    pos = (max([r["position"] or 0 for r in rows]) + 1) if rows else 1
    for i, s in enumerate(new):
        app_tables.watchlist.add_row(owner=me, symbol=s, added=C.now(), position=pos + i)
    return C.ok(added=new, symbols=[r["symbol"] for r in _watch_rows(me)])


@anvil.server.callable(require_user=True)
def remove_watch(symbol):
    me = C.require_user()
    s = Feed.clean_symbol(symbol)
    if not s:
        return C.fail("That isn't a symbol.")
    for r in app_tables.watchlist.search(owner=me, symbol=s):
        r.delete()
    return C.ok(symbols=[r["symbol"] for r in _watch_rows(me)])


# ------------------------------------------------------------------------------------------------ portfolios
def _portfolio(r, me):
    return {"id": r.get_id(), "name": r["name"], "holdings": r["holdings"] or [], "model": bool(r["is_model"]),
            "mine": me is not None and r["owner"] == me, "updated": C.iso(r["updated"])}


@anvil.server.callable
def list_portfolios():
    """Model portfolios for everyone + the member's own."""
    DemoData.ensure_loaded()
    me = C.me()
    models, seen = [], set()
    for r in app_tables.portfolios.search(tables.order_by("created"), is_model=True):
        if r["name"] not in seen:  # an older version could load the models twice when two people came first
            seen.add(r["name"])
            models.append(_portfolio(r, me))
    mine = [_portfolio(r, me) for r in app_tables.portfolios.search(tables.order_by("updated", ascending=False), owner=me)
            if not r["is_model"]] if me else []
    return {"models": models, "mine": mine}


@anvil.server.callable(require_user=True)
def save_portfolio(name, holdings, portfolio_id=None):
    me = C.require_user()
    name = C.text(name, 60)
    if len(name) < 2:
        return C.fail("Give the portfolio a name (at least 2 characters).")
    _weights, err = Markets.clean_holdings(holdings)
    if err:
        return C.fail(err)
    raw = [[Feed.clean_symbol(h[0]), float(h[1])] for h in holdings]
    if C.rate_limited("save_portfolio", 30, 3600):
        return C.fail("That's a lot of saving in one hour. Please try again later.")
    if portfolio_id:
        r = C.row_by_id(app_tables.portfolios, portfolio_id)
        if r is None or r["owner"] != me or r["is_model"]:
            return C.fail("You can only change your own portfolios.")
        r.update(name=name, holdings=raw, updated=C.now())
    else:
        if len(app_tables.portfolios.search(owner=me)) >= 50:
            return C.fail("You can keep up to 50 portfolios. Delete one first.")
        r = app_tables.portfolios.add_row(owner=me, name=name, holdings=raw, created=C.now(), updated=C.now(),
                                          is_model=False, is_demo=False)
    return C.ok(portfolio=_portfolio(r, me))


@anvil.server.callable(require_user=True)
def delete_portfolio(portfolio_id):
    me = C.require_user()
    r = C.row_by_id(app_tables.portfolios, portfolio_id)
    if r is None:
        return C.ok()
    if r["owner"] != me or r["is_model"]:
        return C.fail("You can only delete your own portfolios.")
    r.delete()
    return C.ok()


# ------------------------------------------------------------------------------------------------ saved backtests
def _run(r):
    s = r["summary"] or {}
    spec = Quant.STRATEGIES.get(r["strategy"], {"name": r["strategy"]})
    return {"id": r.get_id(), "symbol": r["symbol"], "strategy": r["strategy"], "strategy_name": spec["name"],
            "a": r["a"], "b": r["b"], "years": int(r["years"] or 5), "cost": r["cost"],
            "cagr_s": Markets.fmt_pct(s.get("cagr")), "tone": Markets.tone(s.get("cagr")),
            "sharpe_s": Markets.fmt_ratio(s.get("sharpe")), "dd_s": Markets.fmt_pct(s.get("max_dd"), 1),
            "created": C.iso(r["created"])}


@anvil.server.callable(require_user=True)
def list_backtests():
    me = C.require_user()
    return [_run(r) for r in app_tables.backtests.search(tables.order_by("created", ascending=False), owner=me)][:50]


@anvil.server.callable(require_user=True)
def save_backtest(symbol, strategy, a, b, years, cost, summary):
    """Keep a run's settings and headline numbers (the run itself is repeated from the settings when opened)."""
    me = C.require_user()
    sym = Feed.clean_symbol(symbol)
    p = Quant.check_params(strategy, a, b)
    if not sym or isinstance(p, str):
        return C.fail(p if isinstance(p, str) else "That isn't a symbol.")
    try:
        years, cost = int(years), float(cost)
    except (TypeError, ValueError):
        return C.fail("Those settings don't look right.")
    if years not in (1, 3, 5, 10, 30) or not 0 <= cost <= 100:
        return C.fail("Those settings don't look right.")
    keep = {}
    if isinstance(summary, dict):
        for k in ("total", "cagr", "vol", "sharpe", "max_dd", "trades"):
            v = summary.get(k)
            if isinstance(v, (int, float)) and v == v:
                keep[k] = float(v)
    if len(app_tables.backtests.search(owner=me)) >= 200:
        return C.fail("You can keep up to 200 runs. Delete a few first.")
    if C.rate_limited("save_backtest", 60, 3600):
        return C.fail("That's a lot of saving in one hour. Please try again later.")
    r = app_tables.backtests.add_row(owner=me, symbol=sym, strategy=strategy, a=p[0], b=p[1], years=years, cost=cost,
                                     summary=keep, created=C.now(), is_demo=False)
    return C.ok(run=_run(r))


@anvil.server.callable(require_user=True)
def delete_backtest(run_id):
    me = C.require_user()
    r = C.row_by_id(app_tables.backtests, run_id)
    if r is None:
        return C.ok()
    if r["owner"] != me:
        return C.fail("You can only delete your own runs.")
    r.delete()
    return C.ok()
