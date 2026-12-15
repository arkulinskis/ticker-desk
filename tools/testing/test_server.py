"""Server tests against the strict mock of Anvil (tools/testing/mock).

    python tools/testing/test_server.py          -> prints ALL OK, or the first failure

call(name, ...) runs a server function the way the browser does: by name, with require_user enforced,
and the reply must be JSON (a datetime or a row in a reply fails here, like it would break the page).
Add tests for every new server function: the happy path, bad input, and someone who isn't allowed.
"""
import datetime as dt
import importlib
import json
import os
import pathlib
import shutil
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
_tmp = pathlib.Path(tempfile.mkdtemp())
shutil.copytree(PROJECT / "server_code", _tmp / "app")
(_tmp / "app" / "__init__.py").write_text("")
os.environ["ANVIL_APP_YAML"] = str(PROJECT / "anvil.yaml")  # the mock's tables follow the app's own schema
sys.path[:0] = [str(HERE / "mock"), str(_tmp)]
import anvil.server  # noqa: E402
import anvil.users  # noqa: E402
import anvil.secrets  # noqa: E402
anvil.secrets.SECRETS["admin_emails"] = "admin@example.com"  # the App Secret, faked
from anvil.tables import app_tables as T  # noqa: E402

M = {p.stem: importlib.import_module("app." + p.stem) for p in sorted((PROJECT / "server_code").glob("*.py"))}
now = dt.datetime.now(dt.timezone.utc)


def call(name, *args):
    r = anvil.server.call(name, *args)
    json.dumps(r)  # strict: must be JSON-able
    return r


def as_user(row):
    anvil.users.CURRENT[0] = row
    anvil.server.session.use(row.get_id() if row is not None else None)


def denied(name, *args):
    try:
        call(name, *args)
    except anvil.server.PermissionDenied:
        return True
    return False


def ok(r, msg=""):
    assert isinstance(r, dict) and r.get("ok"), (msg, r)
    return r


def bad(r, msg=""):
    assert isinstance(r, dict) and r.get("ok") is False and r.get("error"), (msg, r)
    return r


def person(email, name=None, **kw):
    return T.users.add_row(email=email, enabled=True, signed_up=now, display_name=name, **kw)


# ---------------------------------------------------------------------------------- accounts
admin = person("admin@example.com", "The Admin")
ana = person("ana@example.com", "Ana")
bob = person("bob@example.com")

as_user(None)
assert call("get_me") is None
assert denied("update_profile", "X")
as_user(admin)
assert call("get_me")["is_admin"] is True, "ADMIN_EMAILS become admins on first sign-in"
as_user(ana)
me = call("get_me")
assert me["name"] == "Ana" and me["is_admin"] is False
assert ana["last_seen"] is not None
as_user(bob)
assert call("get_me")["name"] == "Bob", "a name comes from the email when none is set"
bad(call("update_profile", " x "))
assert ok(call("update_profile", "  Bob   Stone "))["me"]["name"] == "Bob Stone"

# ---------------------------------------------------------------------------------- feedback
as_user(None)
bad(call("submit_feedback", "bug", "hi"))
ok(call("submit_feedback", "bug", "The button is broken", "guest@example.com", {"page": "#markets", "evil": "x" * 9999}))
fb = T.feedback.search()[0]
assert fb["name"] == "Guest" and fb["email"] == "guest@example.com" and "evil" not in fb["context"] and fb["status"] == "new"
for i in range(4):
    ok(call("submit_feedback", "idea", "Idea number %d" % i))
bad(call("submit_feedback", "idea", "One too many this hour"), "rate limit")
as_user(ana)
ok(call("submit_feedback", "nonsense-kind", "Signed-in feedback"))
assert T.feedback.get(message="Signed-in feedback")["kind"] == "other"
assert denied("list_feedback")
as_user(admin)
lst = call("list_feedback")
assert lst["counts"]["new"] == 6 and len(lst["items"]) == 6
fid = lst["items"][0]["id"]
ok(call("set_feedback_status", fid, "done", "Fixed it"))
assert call("list_feedback", "done")["items"][0]["note"] == "Fixed it"
bad(call("set_feedback_status", fid, "weird"))
bad(call("set_feedback_status", "nope", "done"))
ok(call("delete_feedback", fid))
assert len(call("list_feedback")["items"]) == 5

# ---------------------------------------------------------------------------------- admin
as_user(ana)
for fn, args in [("admin_overview", ()), ("list_users", ()), ("set_admin", (bob.get_id(), True)), ("demo_load", ()), ("demo_remove", ())]:
    assert denied(fn, *args), fn
as_user(admin)
ov = call("admin_overview")
assert ov["users"] == 3 and ov["admins"] == 1 and ov["feedback_new"] == 5
assert len(call("list_users")["users"]) == 3 and len(call("list_users", "bob")["users"]) == 1
ok(call("set_admin", bob.get_id(), True))
assert bob["is_admin"] is True
bad(call("set_admin", admin.get_id(), False), "can't remove your own admin")
ok(call("set_enabled", bob.get_id(), False))
assert bob["enabled"] is False
bad(call("set_enabled", admin.get_id(), False))
ok(call("set_enabled", bob.get_id(), True))
ok(call("set_admin", bob.get_id(), False))
assert bob["is_admin"] is False

# ---------------------------------------------------------------------------------- fake Yahoo (no network in tests)
import math  # noqa: E402
import random as _random  # noqa: E402
import anvil.http as H  # noqa: E402
from urllib.parse import unquote, urlparse, parse_qs  # noqa: E402

FEED = {"down": False, "calls": 0}
DAY = 86400


def _walk(sym, n, step):
    """A deterministic price path per symbol: geometric random walk, start 100, slight upward drift."""
    rnd = _random.Random(sym)
    px, out = 100.0, []
    for _ in range(n):
        px *= math.exp(rnd.gauss(0.0004, 0.018))
        out.append(round(px, 4))
    return out


def _chart_reply(url, method, data):
    FEED["calls"] += 1
    if FEED["down"]:
        return H.HttpError(503, "down")
    u = urlparse(url)
    sym = unquote(u.path.rsplit("/", 1)[1])
    if sym.startswith("ZZZ"):
        return H.HttpError(404, '{"chart":{"result":null,"error":{"code":"Not Found"}}}')
    qs = parse_qs(u.query)
    rng, interval = qs["range"][0], qs["interval"][0]
    n = {"1d": 78, "5d": 130, "1mo": 150, "6mo": 126, "ytd": 240, "1y": 252, "2y": 504, "5y": 1260, "10y": 2520, "max": 5000}[rng]
    if interval == "1wk":
        n = 260
    if interval == "1mo":
        n = 240
    step = {"5m": 300, "15m": 900, "60m": 3600, "1d": DAY, "1wk": 7 * DAY, "1mo": 30 * DAY}[interval]
    c = _walk(sym, n, step)
    t0 = 1797000000 - n * step
    ts = [t0 + i * step for i in range(n)]
    meta = {"symbol": sym, "currency": "USD", "regularMarketPrice": c[-1], "chartPreviousClose": c[-2], "previousClose": c[-2],
            "longName": sym + " Corporation", "fullExchangeName": "NasdaqGS", "instrumentType": "EQUITY", "gmtoffset": -18000,
            "regularMarketDayHigh": c[-1] * 1.01, "regularMarketDayLow": c[-1] * 0.99, "regularMarketVolume": 12345678,
            "fiftyTwoWeekHigh": max(c), "fiftyTwoWeekLow": min(c), "priceHint": 2}
    quote = {"open": [x * 0.998 for x in c], "high": [x * 1.01 for x in c], "low": [x * 0.99 for x in c], "close": c,
             "volume": [1000000 + i for i in range(n)]}
    quote["close"][3] = None  # Yahoo leaves gaps: they must be skipped
    return {"chart": {"result": [{"meta": meta, "timestamp": ts, "indicators": {"quote": [quote], "adjclose": [{"adjclose": c}]}}], "error": None}}


def _spark_reply(url, method, data):
    FEED["calls"] += 1
    if FEED["down"]:
        return H.HttpError(503, "down")
    syms = unquote(parse_qs(urlparse(url).query)["symbols"][0]).split(",")
    assert len(syms) <= 20, "Yahoo refuses more than 20 symbols per spark request"
    res = []
    for sym in syms:
        if sym.startswith("ZZZ"):
            continue
        c = _walk(sym, 27, 900)
        res.append({"symbol": sym, "response": [{"meta": {"symbol": sym, "regularMarketPrice": c[-1], "chartPreviousClose": c[0],
                                                           "shortName": sym + " Inc", "currency": "USD"},
                                                  "timestamp": list(range(27)), "indicators": {"quote": [{"close": c}]}}]})
    return {"spark": {"result": res, "error": None}}


RSS = """<?xml version="1.0"?><rss version="2.0"><channel>
<item><title>Chipmaker beats estimates &amp; raises outlook</title><link>https://example.com/a</link>
<pubDate>Tue, 15 Dec 2026 15:09:41 +0000</pubDate><description>Shares rose after the &lt;b&gt;report&lt;/b&gt;.</description></item>
<item><title>Chipmaker beats estimates &amp; raises outlook</title><link>https://example.com/dup</link></item>
<item><title>Markets slip as yields climb - Example Wire</title><link>https://news.google.com/rss/articles/x</link>
<source url="https://wire.example">Example Wire</source><pubDate>Tue, 15 Dec 2026 16:00:00 +0000</pubDate></item>
<item><title>No link here</title></item>
</channel></rss>"""


def _rss_reply(url, method, data):
    FEED["calls"] += 1
    return H.HttpError(503, "down") if FEED["down"] else RSS


def _search_reply(url, method, data):
    FEED["calls"] += 1
    return {"quotes": [{"symbol": "NVDA", "longname": "NVIDIA Corporation", "exchDisp": "NASDAQ", "typeDisp": "Equity"},
                       {"shortname": "no symbol"}]}


H.REPLIES.update({"https://query1.finance.yahoo.com/v8/finance/chart/": _chart_reply,
                  "https://query1.finance.yahoo.com/v7/finance/spark": _spark_reply,
                  "https://query1.finance.yahoo.com/v1/finance/search": _search_reply,
                  "https://feeds.finance.yahoo.com/": _rss_reply, "https://news.google.com/": _rss_reply})
Feed, Quant, Markets = M["Feed"], M["Quant"], M["Markets"]

# ---------------------------------------------------------------------------------- symbols + formatting
assert Feed.clean_symbol(" nvda us equity ") == "NVDA" and Feed.clean_symbol("^gspc") == "^GSPC"
assert Feed.clean_symbol("EURUSD=X") == "EURUSD=X" and Feed.clean_symbol("BRK-B") == "BRK-B"
assert Feed.clean_symbol("<script>") is None and Feed.clean_symbol("") is None and Feed.clean_symbol(None) is None
assert Markets.fmt_pct(0.01234) == "+1.23%" and Markets.fmt_big(70936888) == "70.94M" and Markets.fmt_num(1234.5) == "1,234.50"
assert Markets.heat(-0.03) == "hn3" and Markets.heat(0.0) == "h0" and Markets.heat(0.015) == "h2"

# ---------------------------------------------------------------------------------- the maths
xs = [float(i) for i in range(1, 31)]
assert Quant.sma(xs, 5)[4] == 3.0 and Quant.sma(xs, 5)[3] is None
assert Quant.rsi(xs, 14)[-1] == 100.0, "only gains = RSI 100"
assert abs(Quant.percentile([1, 2, 3, 4], 50) - 2.5) < 1e-9
assert Quant.drawdowns([1, 2, 1, 3])[2] == -0.5
assert Quant._ordinal("2024-03-01") - Quant._ordinal("2024-02-28") == 2, "leap years count"
assert isinstance(Quant.check_params("sma_cross", "abc", 200), str), "typed numbers are rejected, never defaulted"
assert isinstance(Quant.check_params("sma_cross", 200, 50), str) and Quant.check_params("sma_cross", 50, 200) == (50.0, 200.0)
assert isinstance(Quant.check_params("nope", 1, 2), str)
days = ["2025-%02d-%02d" % (1 + i // 28, 1 + i % 28) for i in range(300)]
up = [100 * 1.001 ** i for i in range(300)]
bt = Quant.backtest(days, up, "sma_cross", 10, 30, 0)
assert bt["strategy"]["trades"] == 1 and bt["in_market"], "a steady rise: one entry, still invested"
assert bt["bench"]["total"] > bt["strategy"]["total"] > 0, "late entry earns less than buy and hold"
sig = Quant.signals("sma_cross", up, 10, 30)
assert sig[28] == 0 and sig[29] == 1, "the signal exists from the slow average's first day"
for strat in Quant.STRATEGIES:
    spec = Quant.STRATEGIES[strat]
    r = Quant.backtest(days, _walk(strat, 300, DAY), strat, spec["a"][1], spec["b"][1], 5)
    assert len(r["curve"]["d"]) == len(r["curve"]["s"]) == len(r["curve"]["dd"]), strat
risk = Quant.risk({"A": (days, _walk("A", 300, DAY)), "B": (days, _walk("B", 300, DAY)), "^GSPC": (days, _walk("S", 300, DAY))},
                  {"A": 0.5, "B": 0.5}, "^GSPC", 100000)
assert abs(sum(h["contrib"] for h in risk["holdings"]) - 1) < 1e-6, "risk contributions add up to 100%"
assert risk["corr"][0][0] == 1.0 and risk["port"]["var99"] >= risk["port"]["var95"] > 0

# ---------------------------------------------------------------------------------- market screens (anyone)
as_user(None)
mk = ok(call("get_markets"))
assert M["DemoData"].state() == "loaded", "demo loads on first visit"
assert [g["key"] for g in mk["groups"]][:3] == ["americas", "europe", "asia"] and len(mk["sectors"]) == 11
assert len(mk["gainers"]) == 5 and mk["gainers"][0]["pct"] >= mk["gainers"][-1]["pct"] and mk["losers"][0]["pct"] <= mk["losers"][-1]["pct"]
spx = mk["groups"][0]["rows"][0]
assert spx["symbol"] == "^GSPC" and spx["name"] == "S&P 500" and spx["last_s"] and spx["tone"] in ("up", "down", "flat")
calls = FEED["calls"]
ok(call("get_markets"))
assert FEED["calls"] == calls, "a second look within a minute comes from the cache"

ch = ok(call("get_chart", "nvda", "1Y"))
assert ch["symbol"] == "NVDA" and len(json.loads(ch["series_json"])["t"]) == 251, "gaps in Yahoo's closes are skipped"
assert ch["head"]["last_s"] and ch["name"] == "NVDA Corporation" and not ch["stale"]
for rng in ("1D", "5D", "1M", "6M", "YTD", "5Y", "MAX"):
    ok(call("get_chart", "NVDA", rng), rng)
bad(call("get_chart", "NVDA", "2W"), "unknown range")
bad(call("get_chart", "<b>", "1Y"), "not a symbol")
bad(call("get_chart", "ZZZZ", "1Y"), "unknown symbol")
st = ok(call("get_stats", "NVDA"))
assert any(r["k"] == "Beta to S&P 500" and r["v"] != "–" for r in st["rows"])
nw = ok(call("get_news", "NVDA"))
titles = [i["title"] for i in nw["items"]]
assert titles.count("Chipmaker beats estimates & raises outlook") == 1, "duplicates go, entities decode"
assert "Markets slip as yields climb" in titles, "Google's ' - Source' suffix is cut"
assert all(i["link"].startswith("http") for i in nw["items"]) and nw["items"][0]["published"]
ok(call("get_news", None))
bad(call("get_news", "<x>"))
f = ok(call("find_symbols", "nvidia"))
assert f["rows"] == [{"symbol": "NVDA", "name": "NVIDIA Corporation", "exchange": "NASDAQ", "type": "Equity"}]
bad(call("find_symbols", "n"))
q = ok(call("get_quotes", ["aapl", "msft", "<bad>"]))
assert [r["symbol"] for r in q["rows"]] == ["AAPL", "MSFT"]
bad(call("get_quotes", "AAPL"))
hero = call("get_hero")
assert hero and hero["symbol"] == "NVDA" and len(hero["c"]) > 50

# the feed goes down: earlier copies are served and marked stale; without a copy the page gets a clear message
FEED["down"] = True
for r in T.market_cache.search():
    r["fetched"] = now - dt.timedelta(days=1)
assert ok(call("get_chart", "NVDA", "1Y"))["stale"] is True
assert ok(call("get_markets"))["stale"] is True
assert "didn't answer" in bad(call("get_chart", "AMZN", "1Y"))["error"]
assert call("get_hero")["symbol"] == "NVDA"
FEED["down"] = False

# backtests and risk
bt = ok(call("run_backtest", "NVDA", "sma_cross", 50, 200, 5, 5))
assert bt["symbol"] == "NVDA" and bt["table"][0]["k"] == "Total return" and "50-day" in bt["rule"]
assert len(json.loads(bt["curve_json"])["d"]) <= 521 and bt["start"] < bt["end"]
for strat, spec in Quant.STRATEGIES.items():
    ok(call("run_backtest", "SPY", strat, spec["a"][1], spec["b"][1], 3, 0), strat)
ok(call("run_backtest", "SPY", "momentum", 126, 21, 30, 10))
bad(call("run_backtest", "NVDA", "sma_cross", "fifty", 200, 5, 5), "typed text is not a number")
bad(call("run_backtest", "NVDA", "sma_cross", 50, 200, 7, 5), "unknown period")
bad(call("run_backtest", "NVDA", "sma_cross", 50, 200, 5, 500), "costs out of range")
bad(call("run_backtest", "ZZZZ", "sma_cross", 50, 200, 5, 5))
rk = ok(call("run_risk", [["SPY", 60], ["agg", 40]], 3, 100000))
assert [c["k"] for c in rk["cards"]][0] == "Yearly return" and len(rk["holdings"]) == 2 and rk["corr"]["labels"] == ["SPY", "AGG"]
assert rk["weights"] == [["SPY", 0.6], ["AGG", 0.4]] and rk["notional_s"] == "$100,000"
bad(call("run_risk", [], 3, 100000))
bad(call("run_risk", [["SPY", "lots"]], 3, 100000), "typed weights are rejected")
bad(call("run_risk", [["SPY", -5]], 3, 100000))
bad(call("run_risk", [["SPY", 1]] * 13, 3, 100000))
bad(call("run_risk", [["SPY", 1]], 2, 100000))
bad(call("run_risk", [["SPY", 1]], 3, "a lot"))

# ---------------------------------------------------------------------------------- members: watchlist, portfolios, runs
pf = call("list_portfolios")
assert len(pf["models"]) == len(M["DemoData"].MODEL_PORTFOLIOS) and pf["mine"] == []
for fn, args in [("get_watchlist", ()), ("add_watch", ("AAPL",)), ("save_portfolio", ("x", [["SPY", 1]])),
                 ("list_backtests", ()), ("save_backtest", ("SPY", "sma_cross", 50, 200, 5, 5, {}))]:
    assert denied(fn, *args), fn
as_user(ana)
w = ok(call("get_watchlist"))
assert w["rows"] == [] and w["starters"]
ok(call("add_watch", w["starters"]))
ok(call("add_watch", "aapl"))
assert call("watch_symbols") == ["SPY", "AAPL", "MSFT", "NVDA", "BTC-USD"], "no duplicates, order kept"
ok(call("add_watch", "AMD"))
bad(call("add_watch", "ZZZZ"), "a symbol no market has is refused")
bad(call("add_watch", "<x>"))
wl = ok(call("get_watchlist"))
assert [r["symbol"] for r in wl["rows"]][-1] == "AMD" and wl["rows"][0]["last_s"]
ok(call("remove_watch", "AMD"))
assert "AMD" not in call("watch_symbols")
as_user(bob)
assert call("watch_symbols") == [], "watchlists are private"

as_user(ana)
mine = ok(call("save_portfolio", "My core", [["VTI", 70], ["BND", 30]]))["portfolio"]
bad(call("save_portfolio", "x", [["VTI", 1]]), "name too short")
bad(call("save_portfolio", "Bad weights", [["VTI", "seventy"]]))
model_id = call("list_portfolios")["models"][0]["id"]
bad(call("save_portfolio", "Hijack", [["SPY", 1]], model_id), "model portfolios can't be overwritten")
bad(call("delete_portfolio", model_id))
ok(call("save_portfolio", "My core v2", [["VTI", 80], ["BND", 20]], mine["id"]))
assert call("list_portfolios")["mine"][0]["name"] == "My core v2"
as_user(bob)
bad(call("delete_portfolio", mine["id"]), "can't delete someone else's portfolio")
assert call("list_portfolios")["mine"] == []
as_user(ana)
run = ok(call("save_backtest", "nvda", "sma_cross", 50, 200, 5, 5, {"cagr": 0.12, "sharpe": 0.9, "evil": "x"}))["run"]
assert run["symbol"] == "NVDA" and run["cagr_s"] == "+12.00%"
bad(call("save_backtest", "NVDA", "sma_cross", 200, 50, 5, 5, {}))
assert len(call("list_backtests")) == 1
as_user(bob)
bad(call("delete_backtest", run["id"]))
as_user(ana)
ok(call("delete_backtest", run["id"]))
ok(call("delete_portfolio", mine["id"]))

# ---------------------------------------------------------------------------------- demo data + admin tools
as_user(ana)
assert denied("clear_market_cache")
as_user(admin)
ov = call("admin_overview")
assert ov["cache"] > 0 and ov["watching"] == 5
assert ok(call("clear_market_cache"))["cleared"] > 0 and len(T.market_cache.search()) == 0
ok(call("demo_remove"))
assert M["DemoData"].state() == "removed" and call("list_portfolios")["models"] == []
as_user(None)
call("get_markets")
assert M["DemoData"].state() == "removed", "removed demo data doesn't come back by itself"
as_user(admin)
ok(call("demo_load"))
ok(call("demo_load"))
assert len(call("list_portfolios")["models"]) == len(M["DemoData"].MODEL_PORTFOLIOS), "reloading replaces the demo"

# ---------------------------------------------------------------------------------- Privacy & Terms
if "legal_server" in M:
    as_user(ana)
    st = call("legal_state")
    assert st["signedIn"] and st["accepted_version"] is None
    ok(call("legal_accept", st["version"], "signup"))
    assert ana["legal_source"] == "signup" and call("legal_state")["accepted_version"] == st["version"]

# ---------------------------------------------------------------------------------- schema check (App Board): names only, never data
r = anvil.server.ENDPOINTS["/schema-check"](tables="users, watchlist,no_such_table")
json.dumps(r)
assert "email" in r["tables"]["users"] and "symbol" in r["tables"]["watchlist"] and r["tables"]["no_such_table"] is None, r

# ---------------------------------------------------------------------------------- every callable is covered by a permission check
# A callable that changes data without require_user / a C.require_* check is a security hole. List the public ones here.
PUBLIC = {"log_client_error", "get_me", "session_ping", "submit_feedback", "get_markets", "get_quotes", "get_chart", "get_stats", "get_news", "find_symbols", "get_hero", "run_backtest", "run_risk", "list_portfolios", "legal_state", "legal_accept", "lifetime_status", "lifetime_confirm", "subscription_status", "subscription_confirm", "items_status", "items_checkout", "items_confirm"}
for name, (f, need) in sorted(anvil.server.CALLABLES.items()):
    if name in PUBLIC:
        continue
    assert need, "%s is callable by anyone: add require_user=True (or list it in PUBLIC in test_server.py)" % name

print("ALL OK (%d server functions)" % len(anvil.server.CALLABLES))
