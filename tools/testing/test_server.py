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

# ---------------------------------------------------------------------------------- the clock and how old a price is
Clock, Ledger, Money = M["Clock"], M["Ledger"], M["Money"]
UTC = dt.timezone.utc
assert Clock._easter(2026) == dt.date(2026, 4, 5) and Clock._easter(2027) == dt.date(2027, 3, 28)
hol = Clock.holidays(2026)
assert len(hol) == 10 and hol[dt.date(2026, 12, 25)] == "Christmas Day" and hol[dt.date(2026, 7, 3)] == "Independence Day"
assert dt.date(2026, 4, 3) in hol and dt.date(2026, 11, 26) in hol and dt.date(2026, 5, 25) in hol
eve = dt.datetime(2026, 12, 24, 18, 0, tzinfo=UTC).timestamp()
assert Clock.trading_day(dt.date(2026, 12, 27)) == dt.date(2026, 12, 24) and Clock.trading_day(dt.date(2026, 4, 17)) == dt.date(2026, 4, 17)
wk = {"t": [0, 7 * 86400, 10 * 86400], "o": [1, 2, 5], "h": [3, 6, 5], "l": [1, 2, 4], "c": [2, 4, 5], "v": [9, 8, 3], "a": [2, 4, 5]}
one = M["Feed"]._one_last_bar({k: list(v) for k, v in wk.items()}, "1wk")
assert one == {"t": [0, 7 * 86400], "o": [1, 2], "h": [3, 6], "l": [1, 2], "c": [2, 5], "v": [9, 8], "a": [2, 5]}, "the live bar joins its week"
assert M["Feed"]._one_last_bar({k: list(v) for k, v in wk.items()}, "1d") == wk, "separate days stay apart"
gold = {"regularMarketPrice": 3646.7, "chartPreviousClose": 3646.7, "previousClose": 3646.7, "regularMarketTime": 1000}
assert abs(3646.7 / M["Feed"]._meta(dict(gold, regularMarketChangePercent=0.777))["chartPreviousClose"] - 1.00777) < 1e-6, "a rolled previous close"
q0 = M["Markets"].quote_row("^VIX", M["Feed"]._meta(dict(gold, regularMarketChangePercent=0.0)), [])
assert q0["pct"] is None and q0["pct_s"] == "–", "an unknown move is never shown as 0.00%"
assert M["Feed"]._meta(dict(gold, regularMarketTime=M["common"].now().timestamp()))["chartPreviousClose"] == 3646.7, "a real zero stays"
assert Clock.day_words([eve], dt.datetime(2026, 12, 25, 16, 0, tzinfo=UTC)) == "on 24 Dec", "a holiday never says today"
assert Clock.day_words([eve, None], dt.datetime(2026, 12, 24, 20, 0, tzinfo=UTC)) == "today" and Clock.day_words([]) == "at the last prices"
st = Clock.status(dt.datetime(2026, 12, 25, 16, 0, tzinfo=UTC))
assert not st["open"] and "Christmas" in st["label"], "a holiday isn't an open day"
assert Clock.status(dt.datetime(2026, 12, 24, 17, 59, tzinfo=UTC))["open"] and not Clock.status(dt.datetime(2026, 12, 24, 18, 0, tzinfo=UTC))["open"]
assert Clock.status(dt.datetime(2026, 7, 6, 13, 30, tzinfo=UTC))["open"], "summer time: 9:30 = 13:30 UTC"
t0 = dt.datetime(2026, 12, 23, 15, 0, tzinfo=UTC)
assert Clock.age({"regularMarketTime": t0.timestamp() - 720}, t0)["age_s"] == "12 min ago"
assert Clock.age({"regularMarketTime": t0.timestamp() - 86400, "gmtoffset": -18000}, t0) == {"at": int(t0.timestamp()) - 86400, "age_s": "22 Dec, 10:00", "old": False}
assert Clock.age({}, t0)["age_s"] == "time unknown", "no time from the feed is said, not guessed"

# ---------------------------------------------------------------------------------- the ledger: splits, dividends, currency, FIFO
def _day(k):
    return (dt.date(2024, 1, 1) + dt.timedelta(days=k)).isoformat()


DAYS = [_day(k) for k in range(0, 1090)]


def _hist(ccy, price, div=(), split=()):
    px = [price(d) for d in DAYS]
    return {"d": DAYS, "c": px, "h": px, "l": px, "a": px, "div": [list(x) for x in div], "split": [list(x) for x in split],
            "meta": {"currency": ccy, "regularMarketPrice": px[-1], "chartPreviousClose": px[-2], "gmtoffset": 0, "regularMarketTime": 1797000000}}


BOOK = {"SPLT": _hist("USD", lambda d: 10.0 if d < "2025-01-01" else 20.0, div=[("2024-02-01", 0.5), ("2025-02-01", 0.1)], split=[("2024-06-10", 10.0)]),
        "LON.L": _hist("GBp", lambda d: 500.0, div=[("2024-09-01", 25.0)]),
        "GBPUSD=X": _hist("USD", lambda d: 1.2 if d < "2025-01-01" else 1.5),
        "SPY": _hist("USD", lambda d: 100.0 if d < "2025-01-01" else 110.0)}
real_history, real_spark = Feed.history, Feed.spark


def fake_history(sym, start=None):
    if sym not in BOOK:
        raise Feed.NotFound(sym)
    return BOOK[sym], C_iso, False


C_iso = now.isoformat()
Feed.history = fake_history
Feed.spark = lambda syms: ({s: {"meta": BOOK[s]["meta"], "c": BOOK[s]["c"][-3:], "t": [1, 2, 3]} for s in syms if s in BOOK}, C_iso, False, 0)
as_user(None)
near = lambda a, b: abs(a - b) < 0.01  # noqa: E731
r = ok(call("ledger_report", [{"symbol": "splt", "side": "buy", "shares": "2", "price": "100", "fee": "", "date": "2024-03-01"}], "USD"))
row = r["rows"][0]
assert row["shares_s"] == "20" and near(row["value"], 400) and near(row["total"], 202), ("10-for-1 split + one dividend after buying", row)
assert row["div_s"] == "$2.00", "the dividend before the buy doesn't count"
assert not r["warnings"], r["warnings"]
r = ok(call("ledger_report", [{"symbol": "SPLT", "side": "buy", "shares": 2, "price": 10, "date": "2024-03-01"}], "USD"))
assert any("closed at 100.00" in w for w in r["warnings"]), "a price that forgot the split is questioned"
r = ok(call("ledger_report", [{"symbol": "LON.L", "side": "buy", "shares": 100, "price": 400, "date": "2024-03-01"}], "USD"))
row, head = r["rows"][0], r["head"]
assert near(row["value"], 750) and row["price_s"] == "+$150.00" and row["fx_s"] == "+$120.00" and row["div_s"] == "$30.00", row
assert near(row["total"], 750 - 480 + 30), "value - money paid + dividends = the three parts"
r = ok(call("ledger_report", [{"symbol": "LON.L", "side": "buy", "shares": 100, "price": 400, "date": "2024-03-01"}], "GBP"))
assert r["rows"][0]["fx_s"] == "–" and near(r["rows"][0]["value"], 500), "own currency: no currency effect"
r = ok(call("ledger_report", [{"symbol": "SPLT", "side": "buy", "shares": 1, "price": 100, "date": "2024-03-01"},
                              {"symbol": "SPLT", "side": "buy", "shares": 10, "price": 12, "date": "2024-07-01"},
                              {"symbol": "SPLT", "side": "sell", "shares": 15, "price": 20, "date": "2025-01-10"},
                              {"symbol": "SPLT", "side": "sell", "shares": 50, "price": 20, "date": "2025-03-10"}], "USD"))
row = r["rows"][0]
assert row["shares_s"] == "sold" and near(row["total"], 400 - 220 + 0.5), ("FIFO, and a sell of more than held is capped", row)
assert any("held 5" in w for w in r["warnings"])
r = ok(call("ledger_report", [{"symbol": "SPLT", "side": "buy", "shares": 1, "price": 100, "date": "2024-03-01"},
                              {"symbol": "SPLT", "side": "sell", "shares": 10, "price": 12, "date": "2024-07-01"}], "USD"))
assert r["rows"][0]["shares_s"] == "sold" and r["head"]["year_s"] == "", "money at work for four months gets no yearly rate"
r = ok(call("ledger_report", [{"symbol": "SPLT", "shares": 1, "date": "2024-03-01"}, {"symbol": "GONE", "shares": 1, "date": "2024-03-01"}], "USD"))
assert len(r["rows"]) == 1 and "GONE" in r["warnings"][0], "a symbol without prices is named, not guessed"
bad(call("ledger_report", [{"symbol": "SPLT", "shares": 1, "date": "03/04/2024"}], "USD"), "an ambiguous date is refused")
bad(call("ledger_report", [], "USD"))
bad(call("ledger_report", "x", "USD"))
assert Ledger._num("1,234.50") == 1234.5 and Ledger._num("12,5") == 12.5 and Ledger._num("1.234,5") == 1234.5 and Ledger._num("1,000") == 1000
yahoo = "Symbol,Current Price,Date,Trade Date,Purchase Price,Quantity,Commission,Transaction Type\nSPLT,20,2026/12/24,20240301,100,2,1,BUY\nBAD,1,,,,,,\n"
r = ok(call("read_trades_csv", yahoo))
assert r["trades"] == [{"symbol": "SPLT", "side": "buy", "shares": 2.0, "price": 100.0, "fee": 1.0, "date": "2024-03-01"}] and len(r["problems"]) == 1
bad(call("read_trades_csv", "foo,bar\n1,2"))
assert denied("my_ledger") and denied("my_trades", "SPLT") and denied("add_trades", []) and denied("delete_trade", "x")
as_user(ana)
assert ok(call("my_ledger"))["empty"]
ok(call("add_trades", r["trades"]))
bad(call("add_trades", [{"symbol": "NOPE", "shares": 1, "date": "2024-03-01"}]))
bad(call("add_trades", r["trades"] + [{"symbol": "SPLT", "shares": -1, "date": "2024-03-01"}]), "all or nothing")
mine2 = ok(call("my_ledger", "GBP"))
assert len(mine2["trades"]) == 1 and mine2["csv"].splitlines()[1] == "2024-03-01,buy,SPLT,2,100,1"
assert [t["side"] for t in call("my_trades", "splt")] == ["buy"] and call("my_trades", "AAPL") == [], "one symbol only"
as_user(bob)
assert call("my_trades", "SPLT") == [], "never someone else's trades"
bad(call("delete_trade", mine2["trades"][0]["id"]), "someone else's trade")
as_user(ana)
ok(call("delete_trade", mine2["trades"][0]["id"]))
assert ok(call("my_ledger"))["empty"]

# ---------------------------------------------------------------------------------- price levels and notes
wl = T.watchlist.get(owner=ana, symbol="NVDA")
wl["symbol"] = "SPLT"
bad(call("set_level", "SPLT", "15", ""), "already above")
bad(call("set_level", "SPLT", "abc", ""))
bad(call("set_level", "KO", "15", ""), "not on the list")
ok(call("set_level", "SPLT", "25", "15"))
lv = M["Desk"].level_state(wl, Feed.spark(["SPLT"])[0]["SPLT"])
assert not lv["hit"] and lv["text"].startswith("Waiting for above 25.00 or below 15.00"), lv
wl.update(level_set=dt.datetime(2024, 8, 1, tzinfo=UTC), above=15.0, below=None)
lv = M["Desk"].level_state(wl, None)
assert lv["hit"] and lv["text"] == "Went above 15.00 on 1 Jan", ("a cross while away is still reported", lv)
wl.update(level_set=dt.datetime(2024, 5, 1, tzinfo=UTC), above=150.0, below=None)
assert M["Desk"].level_state(wl, None)["hit"], "a level set before a 10-for-1 split is compared at 15.00"
ok(call("set_level", "SPLT", "", ""))
assert M["Desk"].level_state(wl, None) is None
wl["symbol"] = "NVDA"
n = ok(call("add_note", "SPLT", "Bought the story, not the price"))["note"]
assert n["price_s"] == "20.00 USD" and len(call("ticker_notes", "SPLT")) == 1
as_user(bob)
assert call("ticker_notes", "SPLT") == []
bad(call("delete_note", n["id"]))
as_user(ana)
ok(call("delete_note", n["id"]))
Feed.history, Feed.spark = real_history, real_spark

# ---------------------------------------------------------------------------------- comparing, the relief, a feed that limits us
as_user(None)
c = ok(call("get_compare", ["NVDA", "amd", "SPY"], "1Y"))
lj = json.loads(c["lines_json"])
assert [len(y) for y in lj["y"]] == [len(lj["t"])] * 3 and all(y[0] == 0 for y in lj["y"]) and len(c["rows"]) == 3
bad(call("get_compare", ["NVDA"], "1Y"))
bad(call("get_compare", ["A", "B", "C", "D", "E", "F", "G"], "1Y"))
rl = json.loads(call("get_relief")["relief"])
assert len(rl["tiles"]) == 40 and all(len(t["r"]) for t in rl["tiles"])
H.REPLIES["https://query1.finance.yahoo.com/v8/finance/chart/"] = lambda u, m, d: H.HttpError(429, "Too Many Requests")
msg = bad(call("get_chart", "LIMITED", "1Y"))["error"]
assert "limiting" in msg and Feed.paused() > 100, msg
before = FEED["calls"]
T.market_cache.add_row(key="feed:pause", data={}, fetched=now)
assert Feed.paused() > 0 and len(T.market_cache.search(key="feed:pause")) == 1, "two rows for one key heal themselves"
bad(call("get_chart", "OTHER", "1Y"))
assert FEED["calls"] == before, "no requests during the pause"
T.market_cache.get(key="feed:pause").delete()
H.REPLIES["https://query1.finance.yahoo.com/v8/finance/chart/"] = _chart_reply

# ---------------------------------------------------------------------------------- source and delay beside every price
assert Clock.delay({"exchangeName": "NMS", "fullExchangeName": "NasdaqGS"}, "AAPL")["src_s"] == "Yahoo, real-time"
assert Clock.delay({"exchangeName": "LSE"}, "SHEL.L")["delay"] == 20 and Clock.delay({"exchangeName": "CMX"}, "GC=F")["delay"] == 30
nyse = Clock.delay({"exchangeName": "NYQ", "fullExchangeName": "NYSE"}, "JPM")
assert nyse["delay"] is None and "unknown" in nyse["src_s"] and "NYSE" in nyse["src_long"], "Yahoo states no delay for NYSE shares: unknown, not guessed"

# ---------------------------------------------------------------------------------- the honesty panel, against a hand calculation
hd = ["2026-01-%02d" % (i + 1) for i in range(8)]
hp = [100.0, 110.0, 99.0, 108.9, 98.01, 98.01, 120.0, 118.0]
real_signals = Quant.signals
Quant.signals = lambda *a: [1, 1, 0, 0, 1, 1, 1, 1]  # long from close 1 to close 3, and from close 5 to the end
h0 = Quant.backtest(hd, hp, "x", 1, 1, 0)
by_hand = (99.0 / 100.0) * (118.0 / 98.01)
assert abs(h0["strategy"]["total"] - (by_hand - 1)) < 1e-9, h0["strategy"]["total"]
h1 = Quant.backtest(hd, hp, "x", 1, 1, 100)  # 1% each time: day 2 (buy), day 4 (sell), day 6 (buy)
by_hand = (1 + .10 - .01) * (99 / 110.0) * (1 - .01) * (1 + 0 - .01) * (120 / 98.01) * (118 / 120.0)
assert h1["moves"] == 3 and abs(h1["strategy"]["total"] - (by_hand - 1)) < 1e-9, (h1["strategy"]["total"], by_hand - 1)
h2 = Quant.backtest(hd, hp, "x", 1, 1, 0, lag=1)  # a day later: close 2 to close 4, close 6 to the end
assert abs(h2["strategy"]["total"] - ((108.9 / 110.0) * (118.0 / 98.01) - 1)) < 1e-9
Quant.signals = real_signals
w = Quant.under_water(["2026-01-01", "2026-01-05", "2026-01-10", "2026-02-10", "2026-02-11", "2026-04-01"], [1, 2, 1.5, 2, 1.9, 1.8])
assert w == {"days": 50, "from": "2026-02-10", "to": "2026-04-01", "open": True}, w
w = Quant.under_water(["2026-01-01", "2026-01-05", "2026-01-10", "2026-03-10", "2026-03-11"], [1, 2, 1.5, 2, 1.9])
assert w["days"] == 64 and w["from"] == "2026-01-05" and w["to"] == "2026-03-10" and not w["open"], w
assert Quant.under_water(["2026-01-01", "2026-01-02"], [1, 2])["days"] == 0

# ---------------------------------------------------------------------------------- since: splits, dividends, the index
Since, Club, Dates, Filings, Paper = M["Since"], M["Club"], M["Dates"], M["Filings"], M["Paper"]
def _adj(b, div):  # adjusted closes for a flat book with one dividend: earlier prices shrink by the payout
    b = dict(b)
    b["a"] = [c * ((1 - div[1] / 100.0) if d < div[0] else 1) for d, c in zip(b["d"], b["c"])]
    return b
TODAY = Clock.today()
RD = [(TODAY - dt.timedelta(days=k)).isoformat() for k in range(500, -1, -1)]
def _live(ccy, price, split=(), div=None, name="NMS"):
    px = [price(d) for d in RD]
    b = {"d": RD, "c": px, "h": px, "l": px, "a": px, "div": [], "split": [list(x) for x in split],
         "meta": {"currency": ccy, "exchangeName": name, "regularMarketPrice": px[-1], "chartPreviousClose": px[-2], "gmtoffset": 0,
                  "regularMarketTime": int(M["common"].now().timestamp()) - 60}}
    return _adj(b, div) if div else b
D100, D50 = RD[-101], RD[-51]
BOOK.clear()
Feed.history = fake_history
Feed.spark = lambda syms: ({s: {"meta": BOOK[s]["meta"], "c": BOOK[s]["c"][-3:], "t": [1, 2, 3]} for s in syms if s in BOOK}, C_iso, False, 0)
BOOK.update({"SPY": _live("USD", lambda d: 100.0 if d < D50 else 110.0), "GROW": _live("USD", lambda d: 50.0 if d < D50 else 60.0),
             "HALF": _live("USD", lambda d: 20.0, split=[(D50, 4.0)]), "PAYS": _live("USD", lambda d: 100.0, div=(D50, 2.0)),
             "LON.L": _live("GBp", lambda d: 500.0, name="LSE"), "GBPUSD=X": _live("USD", lambda d: 1.25)})
r = Since.since("GROW", 50.0, D100, 100.0, D100)
assert abs(r["ret"] - .2) < 1e-9 and abs(r["bench"] - .1) < 1e-9 and Since.shown(r)["diff_s"] == "+10.0 points", r
assert abs(Since.since("HALF", 80.0, D100, 100.0, D100)["ret"]) < 1e-9, "80 before a 4-for-1 split is 20 after it"
assert abs(Since.since("PAYS", 100.0, D100, 100.0, D100)["ret"] - (1 / .98 - 1)) < 1e-9, "dividends count"
assert Since.close_on("HALF", D100)["price"] == 80.0, "an old pitch shows the price as it traded that day"
assert Since.since("GROW", 55.0, RD[-1], 110.0, RD[-1])["ret"] - (60 / 55.0 - 1) < 1e-9
cal = Since.ics([("a[1]", "2027-01-31", "Did it hold; really, now?", "x" * 200 + "é" * 60)], "N")
assert "DTSTART;VALUE=DATE:20270131" in cal and "DTEND;VALUE=DATE:20270201" in cal and "hold\\; really\\, now" in cal
assert all(len(x.encode()) <= 75 for x in cal.split("\r\n")) and Since.cell("=1+1") == "'=1+1" and Since.cell("-3.5%") == "-3.5%"

# ---------------------------------------------------------------------------------- club rooms: a stranger, a member, a removed member, another room
eve = person("eve.secret@example.com")
as_user(None)
for fn, args in [("club_list", ()), ("club_create", ("A", "B")), ("club_room", ("x",)), ("club_join", ("x", "y")), ("club_export", ("x",)), ("paper_desk", ()), ("my_dates", ())]:
    assert denied(fn, *args), fn
as_user(ana)
bad(call("club_create", "Uni club", "ana@example.com"), "an email is refused as a name")
cid = ok(call("club_create", "Uni club", "Ana P"))["id"]
room = ok(call("club_room", cid))
code = room["code"]
assert room["role"] == "lead" and len(code) == 11
ok(call("club_watch_add", cid, "GROW LON.L"))
bad(call("club_watch_add", cid, "NOPE"))
n1 = ok(call("club_note_save", cid, "GROW", "First thought on this one"))["note"]
bad(call("club_pitch_add", cid, "GROW", "buy", "short"), "the reason is required")
p1 = ok(call("club_pitch_add", cid, "GROW", "buy", "Sales grow and nobody looks at it yet.", D100))["pitch"]
assert p1["price_s"] == "50.00 USD" and p1["late"] and "close of" in p1["src_s"]
p2 = ok(call("club_pitch_add", cid, "HALF", "avoid", "The split hides that nothing grows here."))["pitch"]
assert not p2["late"] and "Yahoo, real-time" in p2["src_s"]
bad(call("club_pitch_add", cid, "GROW", "buy", "A reason that is long enough", "2999-01-01"))
as_user(eve)
assert call("club_list")["my_name"] == "", "a name is never offered from the email"
for fn, args in [("club_room", (cid,)), ("club_export", (cid,)), ("club_note_save", (cid, "GROW", "let me in please")), ("club_note_save", (cid, "GROW", "changed by a stranger", n1["id"], 1)),
                 ("club_note_delete", (cid, n1["id"])), ("club_watch_add", (cid, "SPY")), ("club_watch_remove", (cid, "GROW")), ("club_pitch_add", (cid, "GROW", "buy", "Long enough reason here")),
                 ("club_pitch_close", (cid, p1["id"], "stolen lesson")), ("club_pitch_delete", (cid, p1["id"])), ("club_member_set", (cid, "x", "lead", "")), ("club_claim", (cid,)),
                 ("club_code_new", (cid,)), ("club_delete", (cid, "Uni club")), ("club_leave", (cid,)), ("filing_pin", ("GROW", "https://www.sec.gov/Archives/x.htm", "A quote that is long", "p. 3", "", cid)),
                 ("date_add", ("GROW", "2027-01-20", "", "", cid))]:
    assert bad(call(fn, *args), fn)["error"] == Club.PRIVATE, fn
bad(call("club_peek", "AAAAA-AAAAA"))
pk = ok(call("club_peek", code.lower()))
assert pk == {"ok": True, "name": "Uni club", "people": 1, "my_name": "", "inside": None}, pk
bad(call("club_join", code, "Ana P"), "names in a room are different")
ok(call("club_join", code, "Eve"))
assert ok(call("club_join", code, "Eve"))["already"]
r = ok(call("club_room", cid))
assert r["code"] == "" and not r["lead"] and "eve.secret" not in json.dumps(r) and "@" not in json.dumps(r), "no email, no code for members"
# two people edit the same note: both texts stay
ok(call("club_note_save", cid, "GROW", "Eve's version", n1["id"], 1))
as_user(ana)
k = ok(call("club_note_save", cid, "GROW", "Ana's version, started from the old text", n1["id"], 1))
assert k["kept_both"] and {n["text"] for n in ok(call("club_room", cid))["notes"]} == {"Eve's version", "Ana's version, started from the old text"}
# pitches measured against the index; closing freezes them
r = ok(call("club_room", cid))
pp = {p["symbol"]: p for p in r["pitches"]}
assert pp["GROW"]["ret_s"] == "+20.0%" and pp["GROW"]["bench_s"] == "+10.0%" and pp["GROW"]["diff_s"] == "+10.0 points", pp["GROW"]
ok(call("club_pitch_close", cid, p1["id"], "Growth came as we thought."))
as_user(eve)
assert ok(call("club_pitch_close", cid, p1["id"], "Eve's lesson at the same time"))["kept_both"]
bad(call("club_pitch_delete", cid, p2["id"]), "only its writer or a lead")
lesson = [p for p in ok(call("club_room", cid))["pitches"] if p["symbol"] == "GROW"][0]
assert "as we thought" in lesson["lesson"] and "Eve's lesson" in lesson["lesson"] and lesson["ret_s"] == "+20.0%"
# results dates and filing quotes in the room
soon, past = (TODAY + dt.timedelta(days=9)).isoformat(), D50
ok(call("date_add", "GROW", soon, "after", "https://investor.example.com/x", cid))
ok(call("date_add", "GROW", past, "before", "", cid))
bad(call("date_add", "GROW", soon, "after", "", cid), "the same date twice")
bad(call("date_add", "GROW", soon, "after", "http://x.com"))
bad(call("date_confirm", ok(call("club_room", cid))["dates"][0]["id"]), "somebody else checks it")
bad(call("filing_pin", "GROW", "https://sec.gov.evil.com/Archives/a.htm", "A quote that is long", "Item 1A"), "a look-alike host")
bad(call("filing_pin", "GROW", "https://user:pw@www.sec.gov/a.htm", "A quote that is long", "Item 1A"))
bad(call("filing_pin", "GROW", "https://www.sec.gov/Archives/a.htm", "A quote that is long", ""), "the place is required")
bad(call("filing_pin", "GROW", "https://www.sec.gov/Archives/a.htm", "x" * 601, "p 1"), "no copy of the document")
ok(call("filing_pin", "GROW", "https://www.sec.gov/ix?doc=/Archives/edgar/data/1/a.htm#item1a", "Our growth may not last for ever - and more", "Item 1A, page 14", "10-K 2026", cid))
as_user(ana)
r = ok(call("club_room", cid))
assert r["dates"][0]["by"] == "Eve" and "+20.0% from the close of" in r["dates"][0]["react"] and "+10.0%" in r["dates"][0]["react"], r["dates"][0]
ok(call("date_confirm", r["dates"][0]["id"]))
assert ok(call("club_room", cid))["dates"][0]["confirmed_by"].startswith("Ana P on ")
f0 = r["quotes"][0]
assert f0["open"].startswith("https://www.sec.gov/Archives/edgar/data/1/a.htm#item1a:~:text=") and "%2D" in f0["open"] and f0["place"] == "Item 1A, page 14"
assert len(call("filing_quotes", "GROW")) == 1 and ok(call("my_dates"))["ahead"][0]["room"] == "Uni club"
# another room sees nothing of it, also with ids of this one
as_user(bob)
other = ok(call("club_create", "Rival club", "Bob"))["id"]
note_id = r["notes"][0]["id"]
bad(call("club_note_save", other, "GROW", "Written over from another room", note_id, 1))
ok(call("club_note_delete", other, note_id)); ok(call("club_pitch_delete", other, p2["id"]))
bad(call("club_pitch_close", other, p2["id"], "wrong room lesson"))
bad(call("date_confirm", r["dates"][0]["id"])); bad(call("date_delete", r["dates"][0]["id"])); bad(call("filing_unpin", f0["id"]))
assert call("filing_quotes", "GROW") == [] and ok(call("my_dates"))["ahead"] == []
as_user(ana)
assert len(ok(call("club_room", cid))["notes"]) == 2 and len(ok(call("club_room", cid))["pitches"]) == 2
# the room outlives its people
people = {m["name"]: m["id"] for m in ok(call("club_room", cid))["people"]}
bad(call("club_leave", cid), "the only lead can't just go")
bad(call("club_member_set", cid, people["Ana P"], "member", ""), "a room always has a lead")
bad(call("club_delete", cid, "Uni club"), "not while others are here")
as_user(eve)
bad(call("club_claim", cid)); bad(call("club_member_set", cid, people["Eve"], "lead", ""))
for m in T.club_members.search(club=T.clubs.get(name="Uni club"), name="Ana P"):
    m["seen"] = now - dt.timedelta(days=200)
assert ok(call("club_room", cid))["can_claim"]
ok(call("club_claim", cid))
assert ok(call("club_room", cid))["lead"]
as_user(ana)
ok(call("club_leave", cid, True))
assert bad(call("club_room", cid))["error"] == Club.PRIVATE
as_user(eve)
r = ok(call("club_room", cid))
assert "Ana P" not in json.dumps(r) and len(r["pitches"]) == 2, "her name goes, her work stays"
import io, zipfile  # noqa: E402
z = zipfile.ZipFile(io.BytesIO(anvil.server.call("club_export", cid).get_bytes()))
assert len(z.namelist()) == 8 and "Sales grow" in z.read("pitches.csv").decode() and "Yahoo" in z.read("watchlist.csv").decode()
assert not any(b"@example.com" in z.read(n) for n in z.namelist()), "no email in the export"
# a removed member: out at once, and the old code is dead
ok_code = T.clubs.get(name="Uni club")["code"]
as_user(bob)
ok(call("club_join", ok_code, "Bob S"))
as_user(eve)
ok(call("club_member_remove", cid, [m["id"] for m in ok(call("club_room", cid))["people"] if m["name"] == "Bob S"][0]))
as_user(bob)
assert bad(call("club_room", cid))["error"] == Club.PRIVATE and bad(call("club_export", cid))["error"] == Club.PRIVATE
bad(call("club_join", ok_code, "Bob S"), "the code changed with it")
as_user(eve)
bad(call("club_delete", cid, "Uni")); ok(call("club_delete", cid, "uni club"))
assert not T.club_notes.search() and not T.club_pitches.search() and len(T.clubs.search()) == 1

# ---------------------------------------------------------------------------------- practice trades
q = ok(call("paper_quote", "GROW"))
why = "I think the market has not seen the growth yet."
bad(call("paper_trade", "GROW", "buy", 10, "why not", q["at"]), "a reason is required")
r = bad(call("paper_trade", "GROW", "buy", 10, why, q["at"] - 60))
assert r["quote"]["at"] == q["at"], "a newer price is shown first"
bad(call("paper_trade", "GROW", "buy", 10, why, None))
bad(call("paper_trade", "GROW", "buy", 100000, why, q["at"]), "more than the practice cash")
bad(call("paper_trade", "GROW", "sell", 1, why, q["at"]), "nothing to sell")
ok(call("paper_trade", "GROW", "buy", 100, why, q["at"]))
ql = ok(call("paper_quote", "LON.L"))
ok(call("paper_trade", "LON.L", "buy", 1000, "Pence, not pounds: this is cheap.", ql["at"]))
d = ok(call("paper_desk"))
assert d["sums"]["cash_s"] == "$87,750.00" and d["sums"]["worth_s"] == "$100,000.00", d["sums"]
assert call("my_ledger")["empty"], "practice trades never touch the real holdings"
t = [x for x in d["trades"] if x["symbol"] == "GROW"][0]
bad(call("paper_review", t["id"], "held", "It did what I thought"), "not before 90 days")
assert call("my_marks")["paper_due"] == 0
row = T.paper_trades.get(symbol="GROW")
row["due"] = TODAY.isoformat()
assert call("my_marks")["paper_due"] == 1
bad(call("paper_review", t["id"], "held", "")); bad(call("paper_review", t["id"], "great", "It did what I thought"))
as_user(bob)
bad(call("paper_review", t["id"], "held", "not mine")); assert ok(call("paper_desk"))["empty"]
as_user(eve)
ok(call("paper_review", t["id"], "early", ""))
assert row["due"] == (TODAY + dt.timedelta(days=90)).isoformat() and call("my_marks")["paper_due"] == 0
assert b"Did your reason for GROW hold" in anvil.server.call("paper_calendar").get_bytes().replace(b"\r\n ", b"")
assert "Yahoo" in anvil.server.call("paper_export").get_bytes().decode("utf-8")
Feed.spark, keep = (lambda syms: ({s: {"meta": BOOK[s]["meta"], "c": [1, 2], "t": [1, 2]} for s in syms if s in BOOK}, C_iso, True, 0)), Feed.spark
bad(call("paper_trade", "GROW", "buy", 1, why, q["at"]), "never at an older copy")
Feed.spark = keep
ok(call("paper_reset"))

# ---------------------------------------------------------------------------------- layouts: only market screens, never anything private
P = M["ScreenSets"].clean_pane
assert P({"k": "chart", "s": "nvda", "r": "9X", "o": "line,evil,rsi", "note": "secret"}) == {"k": "chart", "s": "NVDA", "r": "1Y", "o": "line,rsi"}
assert P({"k": "holdings", "s": "NVDA"}) is None and P({"k": "vs", "s": "NVDA"}) is None and P({"k": "board", "s": "x"}) is None and P("x") is None
bad(call("save_layout", "1x", [{"k": "board", "s": "fx"}])); bad(call("save_layout", "BANKS", [{"k": "notes", "s": "JPM"}]))
ok(call("save_layout", "banks", [{"k": "list", "s": "jpm,bac"}, {"k": "board", "s": "fx"}]))
ok(call("save_layout", "BANKS", [{"k": "news", "s": ""}]))
assert call("my_layouts") == [{"name": "BANKS", "panes": [{"k": "news", "s": ""}]}] and call("my_marks")["layouts"] == ["BANKS"]
as_user(bob)
assert call("my_layouts") == []
r = ok(call("add_screen", "early", {"k": "news", "s": "jpm"})); assert r["count"] == 1 and r["added"]
assert ok(call("add_screen", "EARLY", {"k": "board", "s": "fx"}))["count"] == 2 and not ok(call("add_screen", "EARLY", {"k": "news", "s": "JPM"}))["added"]
bad(call("add_screen", "EARLY", {"k": "notes", "s": "JPM"})); bad(call("add_screen", "1", {"k": "board", "s": "fx"}))
for x in ("A", "B", "C", "D"):
    ok(call("add_screen", "EARLY", {"k": "news", "s": x}))
bad(call("add_screen", "EARLY", {"k": "news", "s": "E"}), "six screens at most")
assert len(call("my_layouts")[0]["panes"]) == 6
ok(call("delete_layout", "EARLY"))
ok(call("delete_layout", "BANKS"))
as_user(eve)
assert len(call("my_layouts")) == 1
Feed.history, Feed.spark = real_history, real_spark
as_user(None)
op = ok(call("open_panes", [{"k": "chart", "s": "NVDA", "r": "6M", "o": ""}, {"k": "board", "s": "fx"}, {"k": "holdings", "s": "x"}]))
assert op["dropped"] == 1 and op["panes"][0]["d"]["ok"] and len(op["panes"][1]["d"]["rows"]) == 6
bad(call("open_panes", []))
bt = ok(call("run_backtest", "NVDA", "sma_cross", 50, 200, 5, 5))
assert [h["k"] for h in bt["honest"]] == ["Buying the index instead", "What costs took", "Trades", "Longest time under water", "Acting one day later"]
assert ok(call("club_example"))["pitches"]
as_user(ana)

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
PUBLIC = {"open_panes", "club_example", "get_relief", "get_compare", "ledger_report", "ledger_example", "check_trades", "read_trades_csv", "log_client_error", "get_me", "session_ping", "submit_feedback", "get_markets", "get_quotes", "get_chart", "get_stats", "get_news", "find_symbols", "get_hero", "run_backtest", "run_risk", "list_portfolios", "legal_state", "legal_accept", "lifetime_status", "lifetime_confirm", "subscription_status", "subscription_confirm", "items_status", "items_checkout", "items_confirm"}
for name, (f, need) in sorted(anvil.server.CALLABLES.items()):
    if name in PUBLIC:
        continue
    assert need, "%s is callable by anyone: add require_user=True (or list it in PUBLIC in test_server.py)" % name

print("ALL OK (%d server functions)" % len(anvil.server.CALLABLES))
