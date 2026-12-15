"""What members keep: a watchlist, saved portfolios (for Risk) and saved backtest runs. Model portfolios (is_model,
from DemoData) are shown to everyone as starting points."""
import anvil.server
from anvil.tables import app_tables
import anvil.tables as tables

from . import common as C
from . import DemoData, Feed, Markets, Quant

STARTERS = ["SPY", "AAPL", "MSFT", "NVDA", "BTC-USD"]
MAX_WATCH = 40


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
    for s in syms:
        if s in data:
            out.append(Markets.quote_row(s, data[s]["meta"], data[s]["c"]))
        else:  # keep it on the list even when the feed has no answer for it right now
            out.append({"symbol": s, "name": "No quote right now", "last": None, "last_s": "–", "chg_s": "–", "pct": None,
                        "pct_s": "–", "tone": "flat", "spark": [], "ccy": ""})
    return C.ok(rows=out, symbols=syms, fetched=fetched, stale=stale or failed > 0, starters=STARTERS)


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
    models = [_portfolio(r, me) for r in app_tables.portfolios.search(tables.order_by("created"), is_model=True)]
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
