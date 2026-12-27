"""Callables for the terminal's market screens. All public: anyone can look at markets, charts, headlines, run a
backtest or a risk report. Saving things (watchlist, portfolios, runs) lives in Desk.py and needs an account.

Numbers are formatted here (Python on the server is fast; the browser's Python is slow), so every reply carries both
the raw value and its display text.
"""
import bisect
import datetime as dt
import math

import anvil.server

from . import common as C
from . import Clock, Feed, Money, Quant
from . import DemoData

FEED_DOWN = "The market feed didn't answer just now. Give it a minute and try again."
COMPARE_MAX = 6
LIMIT = "That's a lot of lookups in a short time. Please wait a minute."

# The world board: (symbol, short name). Groups are shown in this order.
BOARD = [
    ("americas", "Americas", [("^GSPC", "S&P 500"), ("^DJI", "Dow Jones"), ("^IXIC", "Nasdaq Composite"), ("^RUT", "Russell 2000"),
                              ("^GSPTSE", "S&P/TSX"), ("^BVSP", "Bovespa"), ("^VIX", "VIX volatility")]),
    ("europe", "Europe", [("^STOXX50E", "Euro Stoxx 50"), ("^FTSE", "FTSE 100"), ("^GDAXI", "DAX"), ("^FCHI", "CAC 40"),
                          ("^IBEX", "IBEX 35"), ("^SSMI", "SMI")]),
    ("asia", "Asia-Pacific", [("^N225", "Nikkei 225"), ("^HSI", "Hang Seng"), ("000001.SS", "Shanghai Composite"),
                              ("^BSESN", "BSE Sensex"), ("^KS11", "KOSPI"), ("^AXJO", "S&P/ASX 200")]),
    ("rates", "US Treasury yields", [("^IRX", "13-week bill"), ("^FVX", "5-year note"), ("^TNX", "10-year note"), ("^TYX", "30-year bond")]),
    ("fx", "Currencies", [("EURUSD=X", "EUR/USD"), ("GBPUSD=X", "GBP/USD"), ("USDJPY=X", "USD/JPY"), ("USDCAD=X", "USD/CAD"),
                          ("AUDUSD=X", "AUD/USD"), ("DX-Y.NYB", "US dollar index")]),
    ("cmdty", "Commodities", [("GC=F", "Gold"), ("SI=F", "Silver"), ("CL=F", "WTI crude"), ("BZ=F", "Brent crude"),
                              ("NG=F", "Natural gas"), ("HG=F", "Copper")]),
    ("crypto", "Crypto", [("BTC-USD", "Bitcoin"), ("ETH-USD", "Ether"), ("SOL-USD", "Solana")]),
]
SECTORS = [("XLK", "Technology"), ("XLC", "Communication"), ("XLY", "Consumer discretionary"), ("XLF", "Financials"),
           ("XLV", "Health care"), ("XLI", "Industrials"), ("XLP", "Consumer staples"), ("XLE", "Energy"),
           ("XLB", "Materials"), ("XLU", "Utilities"), ("XLRE", "Real estate")]
MOVERS = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "BRK-B", "AVGO", "JPM", "LLY", "V", "XOM", "UNH", "MA",
          "COST", "HD", "PG", "JNJ", "NFLX", "ABBV", "WMT", "BAC", "CRM", "AMD", "ORCL", "KO", "PEP", "ADBE", "INTC",
          "CSCO", "DIS", "NKE", "MCD", "PFE", "BA", "CAT", "GS", "UBER", "PLTR"]
NAMES = {s: n for _k, _t, rows in BOARD for s, n in rows}
NAMES.update(dict(SECTORS))


def feed_down():
    """Why there is nothing to show, in words: Yahoo limiting the desk (with the wait), or no answer at all."""
    left = Feed.paused()
    if left:
        return ("Yahoo is limiting how often this desk may ask for prices. It asks again in about %d seconds; until then only "
                "copies it already has can be shown, and there is none for this." % max(left, 5))
    return FEED_DOWN


# ------------------------------------------------------------------------------------------------ formatting
def fmt_num(x, places=2):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    return "{:,.{p}f}".format(x, p=places)


def places_for(price, hint=None):
    if hint is not None and 0 <= hint <= 6:
        return int(hint)
    p = abs(price or 0)
    return 4 if 0 < p < 2 else 2


def fmt_pct(x, places=2, sign=True):
    if x is None:
        return "–"
    return ("{:+.{p}f}%" if sign else "{:.{p}f}%").format(x * 100, p=places)


def fmt_big(x):
    if x is None:
        return "–"
    a = abs(x)
    for size, unit in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= size:
            return "%.2f%s" % (x / size, unit)
    return "%d" % x


def fmt_ratio(x):
    return "–" if x is None else "%.2f" % x


def tone(x):
    if x is None or abs(x) < 0.00005:
        return "flat"
    return "up" if x > 0 else "down"


def day_prev(sym, meta, closes=None):
    """Yesterday's close. Yahoo's chartPreviousClose is the close before the range starts, so for any range longer than
    a day ask the (cached) 1D chart; failing that, the bar before the last one."""
    try:
        d1, _f, _s = Feed.chart(sym, "1D")
        prev = d1["meta"].get("chartPreviousClose") or d1["meta"].get("previousClose")
        if prev:
            return prev
    except (Feed.FeedDown, Feed.NotFound):
        pass
    return closes[-2] if closes and len(closes) > 1 else meta.get("previousClose")


def quote_row(sym, meta, closes, name=None):
    """One line of the board: raw numbers + display text + a few spark points."""
    last = meta.get("regularMarketPrice")
    prev = meta.get("chartPreviousClose") if meta.get("chartPreviousClose") is not None else meta.get("previousClose")
    chg = (last - prev) if (last is not None and prev) else None
    pct = (chg / prev) if (chg is not None and prev) else None
    pl = places_for(last, meta.get("priceHint"))
    pts = closes[-40:] if closes else []
    when, src = Clock.age(meta), Clock.delay(meta, sym)
    return {"symbol": sym, "src_s": src["src_s"], "src_long": src["src_long"], "delay": src["delay"], "at": when["at"], "age_s": when["age_s"], "old": when["old"], "name": name or NAMES.get(sym) or meta.get("shortName") or meta.get("longName") or sym,
            "last": last, "last_s": fmt_num(last, pl), "chg_s": ("–" if chg is None else "{:+,.{p}f}".format(chg, p=pl)),
            "pct": pct, "pct_s": fmt_pct(pct), "tone": tone(pct), "spark": [prev] + pts if prev and pts else pts,
            "ccy": meta.get("currency") or ""}


def ages(rows):
    """'Newest price 2 min ago, oldest 24 Dec, 16:00': the line above a list of quotes."""
    timed = [r for r in rows if r.get("at")]
    if not timed:
        return ""
    new, old = max(timed, key=lambda r: r["at"]), min(timed, key=lambda r: r["at"])
    if new["age_s"] == old["age_s"]:
        return "Prices from %s" % new["age_s"]
    return "Newest price %s, oldest %s" % (new["age_s"], old["age_s"])


# ------------------------------------------------------------------------------------------------ the 3D relief
def relief(items, size_note, size_text=Money.big_usd):
    """JSON for theme/assets/td-relief.js. items = [(quote row, spark dict or None, size or None)]: tile size = money,
    height above or below the ground = today's change, "r" = the day so far as [time, change] for the replay."""
    out = []
    for q, sp, size in items:
        if q.get("pct") is None:
            continue
        prev = q["last"] / (1 + q["pct"]) if q["last"] else None
        pts = list(zip((sp or {}).get("t") or [], (sp or {}).get("c") or [])) if prev else []
        step = max(1, len(pts) // 32)
        out.append({"s": q["symbol"], "n": q["name"], "z": size, "z_s": size_text(size) if size else "", "p": round(q["pct"], 5), "l": q["last_s"],
                    "c": q["ccy"], "a": "%s, %s" % (q["age_s"], q.get("src_s") or "Yahoo"), "r": [[t, round(c / prev - 1, 5)] for t, c in pts[::step]]})
    return Feed.dumps({"tiles": out, "note": size_note}) if out else ""


TRADED_NOTE = "Bigger tile = more money changed hands"


# ------------------------------------------------------------------------------------------------ the board
@anvil.server.callable
def get_markets():
    """Everything the Markets page shows, from batched quotes (one Yahoo request per 20 symbols, cached a minute)."""
    if C.rate_limited("markets", 40, 600):
        return C.fail(LIMIT)
    DemoData.ensure_loaded()
    syms = [s for _k, _t, rows in BOARD for s, _n in rows] + [s for s, _n in SECTORS] + MOVERS
    data, fetched, stale, failed = Feed.spark(syms)
    if not data:
        return C.fail(feed_down())
    groups = []
    for key, title, rows in BOARD:
        items = [quote_row(s, data[s]["meta"], data[s]["c"], n) for s, n in rows if s in data]
        groups.append({"key": key, "title": title, "rows": items})
    sectors = []
    for s, n in SECTORS:
        if s in data:
            q = quote_row(s, data[s]["meta"], data[s]["c"], n)
            q["heat"] = heat(q["pct"])
            sectors.append(q)
    movers = [quote_row(s, data[s]["meta"], data[s]["c"]) for s in MOVERS if s in data]
    movers = [m for m in movers if m["pct"] is not None]
    rows = [q for g in groups for q in g["rows"]] + sectors + movers
    relief_json = relief([(m, data[m["symbol"]], Money.traded(data[m["symbol"]]["meta"], {"USD": 1.0})) for m in movers], TRADED_NOTE)
    movers.sort(key=lambda m: m["pct"], reverse=True)
    return C.ok(groups=groups, sectors=sectors, gainers=[m for m in movers if m["pct"] > 0][:5],
                losers=[m for m in reversed(movers) if m["pct"] < 0][:5], day=Clock.day_words([m["at"] for m in movers]),
                fetched=fetched, stale=stale, partial=failed > 0, status=Clock.status(), ages=ages(rows), relief=relief_json,
                paused=Feed.paused())


@anvil.server.callable
def get_relief():
    """The landing page's relief: the 40 large US companies, real quotes. None when the feed has nothing (the page says so)."""
    if C.rate_limited("relief", 40, 600):
        return None
    data, _fetched, stale, _failed = Feed.spark(MOVERS)
    rows = [quote_row(s, data[s]["meta"], data[s]["c"]) for s in MOVERS if s in data]
    j = relief([(q, data[q["symbol"]], Money.traded(data[q["symbol"]]["meta"], {"USD": 1.0})) for q in rows], TRADED_NOTE)
    return {"relief": j, "ages": ages(rows), "stale": stale} if j else None


def heat(pct):
    """Bucket for the sector heat map's colour (h-3 .. h3)."""
    if pct is None:
        return "h0"
    p = pct * 100
    for edge, name in ((-2, "hn3"), (-1, "hn2"), (-0.25, "hn1"), (0.25, "h0"), (1, "h1"), (2, "h2")):
        if p < edge:
            return name
    return "h3"


@anvil.server.callable
def get_quotes(symbols):
    """Quotes for a short list of symbols (a watchlist, the landing hero). Unknown ones are left out."""
    if not isinstance(symbols, list):
        return C.fail("Give a list of symbols.")
    syms = [s for s in (Feed.clean_symbol(x) for x in symbols[:40]) if s]
    if not syms:
        return C.ok(rows=[], fetched=None, stale=False)
    if C.rate_limited("quotes", 60, 600):
        return C.fail(LIMIT)
    data, fetched, stale, failed = Feed.spark(syms)
    if not data and failed:
        return C.fail(feed_down())
    return C.ok(rows=[quote_row(s, data[s]["meta"], data[s]["c"]) for s in syms if s in data], fetched=fetched, stale=stale)


# ------------------------------------------------------------------------------------------------ one security
@anvil.server.callable
def get_chart(symbol, rng="1Y"):
    """Candles for the chart + the quote header. rng is one of Feed.RANGES."""
    sym = Feed.clean_symbol(symbol)
    if not sym:
        return C.fail("That isn't a symbol. Try something like NVDA, ^GSPC or EURUSD=X.")
    if rng not in Feed.RANGES:
        return C.fail("Pick a range: " + ", ".join(Feed.RANGES))
    if C.rate_limited("chart", 90, 600):
        return C.fail(LIMIT)
    try:
        d, fetched, stale = Feed.chart(sym, rng)
    except Feed.NotFound:
        return C.fail("No prices for %s. Check the symbol, or type FIND and a company name." % sym)
    except Feed.FeedDown:
        return C.fail(feed_down())
    m = d["meta"]
    head = quote_row(sym, m, [])
    if rng != "1D" and d["c"]:  # the header shows today's move, whatever the range
        head = quote_row(sym, dict(m, chartPreviousClose=day_prev(sym, m, d["c"] if not rng in ("5D", "1M") else None)), [])
    first = d["c"][0] if d["c"] else None
    period = (d["c"][-1] / first - 1) if first else None
    return C.ok(symbol=sym, range=rng, intraday=rng in ("1D", "5D", "1M"), head=head,
                name=m.get("longName") or m.get("shortName") or NAMES.get(sym) or sym,
                exchange=m.get("fullExchangeName") or m.get("exchangeName") or "", kind=(m.get("instrumentType") or "").title(),
                ccy=m.get("currency") or "", places=places_for(m.get("regularMarketPrice"), m.get("priceHint")),
                period_pct=period, period_s=fmt_pct(period), period_tone=tone(period),
                series_json=Feed.dumps({"t": d["t"], "o": d["o"], "h": d["h"], "l": d["l"], "c": d["c"], "v": d["v"]}),
                gmtoffset=m.get("gmtoffset") or 0, fetched=fetched, stale=stale)


@anvil.server.callable
def get_compare(symbols, rng="1Y"):
    """Two to six symbols as % change from the same moment: the first one at which ALL of them have a price. Each in its own
    currency. {lines_json: {t, y: [[...]]}, rows: the table, start}."""
    syms = [Feed.clean_symbol(x) for x in symbols[:COMPARE_MAX + 1]] if isinstance(symbols, list) else []
    if len(syms) < 2 or None in syms:
        return C.fail("Compare needs two or more symbols, like NVDA VS AMD VS INTC.")
    syms = list(dict.fromkeys(syms))
    if len(syms) > COMPARE_MAX:
        return C.fail("Up to %d symbols on one chart." % COMPARE_MAX)
    if rng not in Feed.RANGES:
        return C.fail("Pick a range: " + ", ".join(Feed.RANGES))
    if C.rate_limited("compare", 60, 600):
        return C.fail(LIMIT)
    got, missing, stale = {}, [], False
    for s in syms:
        try:
            got[s], _f, st = Feed.chart(s, rng)
            stale = stale or st
        except Feed.NotFound:
            missing.append(s)
        except Feed.FeedDown:
            return C.fail(feed_down())
    if len(got) < 2:
        return C.fail("No prices for %s." % ", ".join(missing or syms))
    start = max(d["t"][0] for d in got.values())
    times = sorted({t for d in got.values() for t in d["t"] if t >= start})
    if len(times) < 2:
        return C.fail("These symbols share no trading time in this range. Try a longer one.")
    step = max(1, len(times) // 420)
    grid = times[::step] + ([times[-1]] if times[::step][-1] != times[-1] else [])
    late = max(got, key=lambda s: got[s]["t"][0])
    lines, rows = [], []
    for i, (s, d) in enumerate(got.items()):
        k, y = 0, []
        base, base_a = float(d["c"][0]), float(d["a"][0])
        while k < len(d["t"]) and d["t"][k] <= start:
            base, base_a = d["c"][k], d["a"][k]
            k += 1
        cur, peak, worst = base, base, 0.0
        for t in grid:
            while k < len(d["t"]) and d["t"][k] <= t:
                cur = d["c"][k]
                peak = max(peak, cur)
                worst = min(worst, cur / peak - 1)
                k += 1
            y.append(round(cur / base - 1, 5))
        m = d["meta"]
        ret, tot = d["c"][-1] / base - 1, d["a"][-1] / base_a - 1
        same = rng in ("1D", "5D", "1M")
        rows.append({"i": i, "symbol": s, "name": m.get("longName") or m.get("shortName") or NAMES.get(s) or s, "ret": ret,
                     "ret_s": fmt_pct(ret, 1), "tone": tone(ret), "div_s": "–" if same else fmt_pct(tot, 1), "drop_s": fmt_pct(worst, 1),
                     "ccy": m.get("currency") or "", "age_s": Clock.stamp(m, s), "main": i == 0})
        lines.append(y)
    off = got[syms[0]]["meta"].get("gmtoffset") if syms[0] in got else 0
    d0 = dt.datetime.fromtimestamp(start + int(off or 0), dt.timezone.utc)
    note = ""
    if rng not in ("1D", "5D", "1M") and start - min(d["t"][0] for d in got.values()) > 40 * 86400:
        note = "Measured from %d %s %d, when %s starts: before that there is nothing fair to compare." % (
            d0.day, Clock.MONTHS[d0.month - 1], d0.year, late)
    if missing:
        note = ("No prices for %s. " % ", ".join(missing)) + note
    if len({r["ccy"] for r in rows}) > 1:
        note = (note + " " if note else "") + "Each line is in its own currency, exchange rates are not included."
    return C.ok(symbols=list(got), rows=sorted(rows, key=lambda r: -r["ret"]), note=note, stale=stale, range=rng,
                lines_json=Feed.dumps({"t": grid, "y": lines, "s": list(got), "off": int(off or 0), "range": rng,
                                       "intraday": rng in ("1D", "5D", "1M")}))


@anvil.server.callable
def get_stats(symbol):
    """Key numbers for the chart page's side panel: today's ranges + one year of risk (vs the S&P 500)."""
    sym = Feed.clean_symbol(symbol)
    if not sym:
        return C.fail("That isn't a symbol.")
    if C.rate_limited("stats", 90, 600):
        return C.fail(LIMIT)
    try:
        d, _f, _s = Feed.daily(sym, 1)
        spy, _f2, _s2 = Feed.daily("^GSPC", 1)
    except Feed.NotFound:
        return C.fail("No prices for %s." % sym)
    except Feed.FeedDown:
        return C.fail(feed_down())
    m = d["meta"]
    pl = places_for(m.get("regularMarketPrice"), m.get("priceHint"))
    days, prices = d["d"], d["p"]
    rets = Quant.returns(prices)
    s = Quant.summary(days, Quant._growth(rets), rets) if len(prices) > 20 else {}
    beta = None
    if sym != "^GSPC" and len(prices) > 60:
        _days, px = Quant.align({"x": (days, prices), "b": (spy["d"], spy["p"])})
        rx, rb = Quant.returns(px["x"]), Quant.returns(px["b"])
        vb = Quant.cov(rb, rb)
        beta = Quant.cov(rx, rb) / vb if vb else None
    elif sym == "^GSPC":
        beta = 1.0
    ytd = [p for dd, p in zip(days, prices) if dd >= "%d-01-01" % C.now().year]
    ytd_ret = (prices[-1] / ytd[0] - 1) if ytd and len(prices) > 1 else None
    r = Quant.rsi(prices, 14)
    rsi_now = r[-1] if r else None
    year = prices[-252:] if len(prices) >= 252 else prices
    rows = [
        ("Price from", Clock.age(m)["age_s"], "warn" if Clock.age(m)["old"] else ""),
        ("Source and delay", Clock.delay(m, sym)["src_s"], ""),
        ("Previous close", fmt_num(day_prev(sym, m, prices), pl), ""),
        ("Day range", "%s to %s" % (fmt_num(m.get("regularMarketDayLow"), pl), fmt_num(m.get("regularMarketDayHigh"), pl)), ""),
        ("52-week range", "%s to %s" % (fmt_num(m.get("fiftyTwoWeekLow") or (min(year) if year else None), pl),
                                       fmt_num(m.get("fiftyTwoWeekHigh") or (max(year) if year else None), pl)), ""),
        ("Volume", fmt_big(m.get("regularMarketVolume")) if m.get("regularMarketVolume") else "–", ""),
        ("Return, 1 year", fmt_pct(s.get("total")), tone(s.get("total"))),
        ("Return, year to date", fmt_pct(ytd_ret), tone(ytd_ret)),
        ("Volatility, 1 year", fmt_pct(s.get("vol"), 1, False), ""),
        ("Beta to S&P 500", fmt_ratio(beta), ""),
        ("Max drawdown, 1 year", fmt_pct(s.get("max_dd"), 1), "down" if s.get("max_dd") else ""),
        ("Sharpe ratio, 1 year", fmt_ratio(s.get("sharpe")), ""),
        ("RSI (14 days)", "–" if rsi_now is None else "%.0f" % rsi_now, "warn" if rsi_now and (rsi_now > 70 or rsi_now < 30) else ""),
    ]
    return C.ok(symbol=sym, rows=[{"k": k, "v": v, "tone": t} for k, v, t in rows])


@anvil.server.callable
def get_news(symbol=None):
    """Headlines for a symbol (Yahoo Finance + Google News), or market-wide ones when symbol is empty."""
    sym = Feed.clean_symbol(symbol) if symbol else None
    if symbol and not sym:
        return C.fail("That isn't a symbol.")
    if C.rate_limited("news", 40, 600):
        return C.fail(LIMIT)
    try:
        items, fetched, stale = Feed.news(sym)
    except Feed.FeedDown:
        return C.fail("The news feeds didn't answer just now. Try again in a minute.")
    return C.ok(symbol=sym, items=items, fetched=fetched, stale=stale)


@anvil.server.callable
def find_symbols(query):
    """Company or fund name -> matching symbols (Yahoo's search)."""
    q = C.text(query, 60)
    if len(q) < 2:
        return C.fail("Type at least two letters to search.")
    if C.rate_limited("find", 30, 600):
        return C.fail(LIMIT)
    try:
        rows, _f, _s = Feed.search(q)
    except (Feed.FeedDown, Feed.NotFound):
        return C.fail("The symbol search didn't answer just now. Try again in a minute.")
    return C.ok(query=q, rows=rows)


@anvil.server.callable
def get_hero():
    """The landing page's live mini-terminal: NVDA over six months (closes only). Quiet: None if the feed is down."""
    try:
        d, fetched, _stale = Feed.chart("NVDA", "6M")
    except (Feed.FeedDown, Feed.NotFound):
        return None
    head = quote_row("NVDA", d["meta"], [])
    six = (d["c"][-1] / d["c"][0] - 1) if d["c"] and d["c"][0] else None
    return {"symbol": "NVDA", "c": d["c"][-130:], "last_s": head["last_s"], "pct_s": "6M " + fmt_pct(six), "tone": tone(six), "src_s": head["src_s"], "age_s": head["age_s"],
            "fetched": fetched}


# ------------------------------------------------------------------------------------------------ backtest
@anvil.server.callable
def run_backtest(symbol, strategy, a, b, years, cost_bps):
    sym = Feed.clean_symbol(symbol)
    if not sym:
        return C.fail("Type a symbol to test, like NVDA or SPY.")
    p = Quant.check_params(strategy, a, b)
    if isinstance(p, str):
        return C.fail(p)
    try:
        years = int(years)
        cost = float(cost_bps)
    except (TypeError, ValueError):
        return C.fail("Costs must be a number of basis points (0 to 100).")
    if years not in (1, 3, 5, 10, 30) or not 0 <= cost <= 100:
        return C.fail("Pick a period, and costs between 0 and 100 basis points.")
    if C.rate_limited("backtest", 30, 600):
        return C.fail(LIMIT)
    try:
        d, fetched, stale = Feed.daily(sym, years)
    except Feed.NotFound:
        return C.fail("No price history for %s." % sym)
    except Feed.FeedDown:
        return C.fail(feed_down())
    days, prices = _last_years(d["d"], d["p"], years)
    if len(prices) < 60:
        return C.fail("%s has too little history for a backtest (%d days)." % (sym, len(prices)))
    r = Quant.backtest(days, prices, strategy, p[0], p[1], cost)
    spec = Quant.STRATEGIES[strategy]
    honest = _honesty(sym, days, prices, strategy, p, cost, years, r)
    rule = str(spec["rule"]).format(a=_n(p[0]), b=_n(p[1]), b10=_n(p[1] / 10.0))
    return C.ok(symbol=sym, name=d["meta"].get("longName") or d["meta"].get("shortName") or sym, strategy=strategy,
                strategy_name=spec["name"], rule=rule, a=p[0], b=p[1], years=years, cost=cost,
                start=days[0], end=days[-1], in_market=r["in_market"], curve_json=Feed.dumps(r["curve"]),
                table=compare_table(r["strategy"], r["bench"], extra=True), raw=_raw(r["strategy"]),
                trades=[_trade(t) for t in reversed(r["trades"][-60:])], trade_count=len(r["trades"]),
                honest=honest, fetched=fetched, stale=stale)


INDEX = "SPY"  # a fund on the S&P 500: with adjusted closes its dividends are in, which the bare index leaves out


def _honesty(sym, days, prices, strategy, p, cost, years, r):
    """The rows beside every backtest: what costs took, how few trades it was, the index over the same days, the longest time below an
    earlier high, and the same rule acting a day later. Each row = {"k", "v", "tone", "note"}."""
    total = r["strategy"]["total"]
    free = Quant.backtest(days, prices, strategy, p[0], p[1], 0)["strategy"]["total"]
    late = Quant.backtest(days, prices, strategy, p[0], p[1], cost, lag=1)["strategy"]["total"]
    spy, why = None, ""
    try:
        d, _f, _s = Feed.daily(INDEX, years)
        i, j = bisect.bisect_right(d["d"], days[0]) - 1, bisect.bisect_right(d["d"], days[-1]) - 1
        if i >= 0 and j > i:
            spy = d["p"][j] / d["p"][i] - 1
        else:
            why = "SPY only trades since %s, so there is no fair comparison over these days." % d["d"][0]
    except (Feed.FeedDown, Feed.NotFound):
        why = "The feed had no index prices just now."
    n, closed, w, bw = len(r["trades"]), len([t for t in r["trades"] if not t.get("open")]), r["water"], r["bench_water"]

    def pts(x):
        return "{:+.1f} points".format(x * 100)
    if n == 0:
        few = "The rule never bought anything, so there is nothing to judge."
    elif closed < 30:
        few = "Fewer than 30 finished trades: luck and skill look the same with so few."
    else:
        few = "%d of them finished. More trades say more, but only about this one symbol and period." % closed
    rows = [
        {"k": "Buying the index instead", "v": fmt_pct(spy, 1), "tone": tone(spy), "note": why or "SPY, dividends included, same first and last day. The rule made %s, so it is %s %s." % (
            fmt_pct(total, 1), pts(total - spy).lstrip("+-"), "ahead" if total > spy else "behind")},
        {"k": "What costs took", "v": pts(total - free) if r["moves"] and cost else "0.0 points", "tone": "down" if total - free < -0.0005 else "flat",
         "note": "%d buys and sells at %g basis points each. Without costs the rule made %s. Taxes and the gap between bid and ask are not in here." % (r["moves"], cost, fmt_pct(free, 1))},
        {"k": "Trades", "v": "%d" % n, "tone": "warn" if closed < 30 else "", "note": few},
        {"k": "Longest time under water", "v": _span(w["days"]) if w["days"] else "none", "tone": "", "note": ("From %s to %s%s. Holding %s: %s%s." % (
            w["from"], w["to"], ", and still not back" if w["open"] else "", sym, _span(bw["days"]) if bw["days"] else "none", ", still not back" if bw["open"] else "")) if w["days"]
         else "The rule was never below an earlier high in this period."},
        {"k": "Acting one day later", "v": fmt_pct(late, 1), "tone": tone(late), "note": "The test buys at the very close that gives the signal. In real life you may only manage the next one: then it made this, against %s." % fmt_pct(total, 1)},
    ]
    return rows


def _span(n):
    if n < 60:
        return "%d days" % n
    return "%d months" % round(n / 30.44) if n < 730 else "%.1f years" % (n / 365.25)


def _n(x):
    return ("%g" % round(x, 2))


def _last_years(days, prices, years):
    if years >= 30 or not days:
        return days, prices
    y, m, dd = days[-1].split("-")
    cut = "%04d-%s-%s" % (int(y) - years, m, dd)
    i = next((k for k, d in enumerate(days) if d >= cut), 0)
    return days[i:], prices[i:]


def _raw(s):
    return {k: (round(v, 6) if isinstance(v, float) else v) for k, v in s.items()}


def _trade(t):
    return {"in": t["in"], "out": t["out"], "in_px": fmt_num(t["in_px"]), "out_px": fmt_num(t["out_px"]),
            "ret_s": fmt_pct(t["ret"]), "tone": tone(t["ret"]), "days": t["days"], "open": bool(t.get("open"))}


def compare_table(s, b, extra=False, labels=("Strategy", "Buy and hold")):
    """Rows of (metric, strategy text, benchmark text, which one is better)."""
    def row(k, label, f, higher_better=True):
        x, y = s.get(k), b.get(k)
        better = ""
        if x is not None and y is not None and x != y:
            better = "s" if (x > y) == higher_better else "b"
        return {"k": label, "s": f(x), "b": f(y), "better": better}
    rows = [row("total", "Total return", fmt_pct), row("cagr", "Yearly return (CAGR)", fmt_pct),
            row("vol", "Volatility (yearly)", lambda v: fmt_pct(v, 1, False), False),
            row("sharpe", "Sharpe ratio", fmt_ratio), row("sortino", "Sortino ratio", fmt_ratio),
            row("max_dd", "Max drawdown", lambda v: fmt_pct(v, 1)), row("calmar", "Calmar ratio", fmt_ratio),
            row("worst_day", "Worst day", fmt_pct)]
    if extra:
        rows += [{"k": "Trades", "s": "%d" % s.get("trades", 0), "b": "1", "better": ""},
                 {"k": "Winning trades", "s": fmt_pct(s.get("win_rate"), 0, False), "b": "–", "better": ""},
                 {"k": "Average trade", "s": fmt_pct(s.get("avg_trade")), "b": "–", "better": ""},
                 {"k": "Time in the market", "s": fmt_pct(s.get("exposure"), 0, False), "b": "100%", "better": ""}]
    return rows


# ------------------------------------------------------------------------------------------------ portfolio risk
def clean_holdings(holdings):
    """[[sym, weight], ...] from the browser -> ({sym: fraction}, None) or (None, error sentence)."""
    if not isinstance(holdings, list) or not holdings:
        return None, "Add at least one holding."
    if len(holdings) > 12:
        return None, "Up to 12 holdings at a time."
    out = {}
    for h in holdings:
        if not isinstance(h, (list, tuple)) or len(h) != 2:
            return None, "Each holding needs a symbol and a weight."
        sym = Feed.clean_symbol(h[0])
        if not sym:
            return None, "%r isn't a symbol." % (str(h[0])[:20],)
        try:
            w = float(h[1])
        except (TypeError, ValueError):
            return None, "The weight for %s must be a number." % sym
        if not w > 0 or w > 1e6:
            return None, "The weight for %s must be more than 0." % sym
        out[sym] = out.get(sym, 0) + w
    total = sum(out.values())
    return {k: v / total for k, v in out.items()}, None


@anvil.server.callable
def run_risk(holdings, years, notional):
    weights, err = clean_holdings(holdings)
    if err:
        return C.fail(err)
    try:
        years = int(years)
        notional = float(notional)
    except (TypeError, ValueError):
        return C.fail("The portfolio value must be a number.")
    if years not in (1, 3, 5) or not 0 < notional <= 1e12:
        return C.fail("Pick 1, 3 or 5 years, and a portfolio value above 0.")
    if C.rate_limited("risk", 20, 600):
        return C.fail(LIMIT)
    bench = "^GSPC"
    series, stale, fetched = {}, False, None
    for sym in list(weights) + [bench]:
        try:
            d, f, st = Feed.daily(sym, years)
        except Feed.NotFound:
            return C.fail("No price history for %s." % sym)
        except Feed.FeedDown:
            return C.fail(feed_down())
        days, prices = _last_years(d["d"], d["p"], years)
        series[sym] = (days, prices)
        stale = stale or st
        fetched = f if fetched is None or f < fetched else fetched
    r = Quant.risk(series, weights, bench, notional)
    if r is None:
        return C.fail("These holdings share too few trading days to measure.")
    p = r["port"]
    cards = [("Yearly return", fmt_pct(p.get("cagr")), tone(p.get("cagr"))),
             ("Volatility", fmt_pct(p.get("vol"), 1, False), ""),
             ("Sharpe ratio", fmt_ratio(p.get("sharpe")), ""),
             ("Max drawdown", fmt_pct(p.get("max_dd"), 1), "down"),
             ("Beta to S&P 500", fmt_ratio(p.get("beta")), ""),
             ("Correlation to S&P 500", fmt_ratio(p.get("corr_bench")), ""),
             ("1-day VaR, 95%", "$" + fmt_num(p.get("var95_cash"), 0), "", ),
             ("1-day VaR, 99%", "$" + fmt_num(p.get("var99_cash"), 0), ""),
             ("Expected shortfall, 95%", "$" + fmt_num(p.get("cvar95_cash"), 0), "")]
    notes = {"1-day VaR, 95%": fmt_pct(p.get("var95"), 2, False) + " of the portfolio",
             "1-day VaR, 99%": fmt_pct(p.get("var99"), 2, False) + " of the portfolio",
             "Expected shortfall, 95%": "average of the worst 5% of days",
             "Max drawdown": "%s to %s" % (p.get("dd_from", ""), p.get("dd_to", ""))}
    holdings_out = []
    for h in r["holdings"]:
        c = h["contrib"]
        holdings_out.append({"symbol": h["symbol"], "weight_s": fmt_pct(h["weight"], 1, False), "ret_s": fmt_pct(h["ann_ret"]),
                             "ret_tone": tone(h["ann_ret"]), "vol_s": fmt_pct(h["vol"], 1, False), "beta_s": fmt_ratio(h["beta"]),
                             "contrib": c, "contrib_s": fmt_pct(c, 1, False), "bar": max(0, min(100, round((c or 0) * 100, 1)))})
    holdings_out.sort(key=lambda h: -(h["contrib"] or 0))
    return C.ok(cards=[{"k": k, "v": v, "tone": t, "note": notes.get(k, "")} for k, v, t in cards],
                table=compare_table(p, r["bench"], labels=("Portfolio", "S&P 500")), holdings=holdings_out,
                corr={"labels": r["symbols"], "m": r["corr"]}, curve_json=Feed.dumps(r["curve"]),
                worst=[{"date": w["date"], "port_s": fmt_pct(w["port"]), "bench_s": fmt_pct(w["bench"]), "tone": "down"} for w in r["worst"]],
                scenarios=[{"name": s["name"], "range": "%s to %s" % (s["from"], s["to"]), "port_s": fmt_pct(s["port"]),
                            "bench_s": fmt_pct(s["bench"]), "tone": tone(s["port"])} for s in r["scenarios"]],
                start=r["from"], end=r["to"], days=r["days"], notional_s="$" + fmt_num(notional, 0),
                weights=[[k, round(v, 6)] for k, v in weights.items()], fetched=fetched, stale=stale)
