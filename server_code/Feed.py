"""Market data from Yahoo Finance's public endpoints (no key), with a cache table so the app stays quick and polite.

    chart(sym, rng, interval)  -> {"meta": {...}, "t": [epoch], "o","h","l","c","v","a" (adjusted close)}
    spark(symbols)             -> {sym: {"meta": {...}, "c": [closes today], "t": [their times]}}   (batches of 20, Yahoo's limit)
    history(sym, start)        -> {"d","c","h","l","a","div": [[date, per share]],"split": [[date, factor]],"meta"}  (daily; Ledger, levels)
    news(sym or None)          -> [{"title","link","source","published","summary"}]
    search(q)                  -> [{"symbol","name","exchange","type"}]

Every answer goes through _cached(): a fresh copy within its time-to-live comes from the market_cache table; when Yahoo
doesn't answer, an older copy is served with stale=True (the page says so: nothing is written or trusted because of it);
with no copy at all FeedDown is raised and the page shows "the feed didn't answer". An unknown symbol raises NotFound.
When Yahoo says "too many requests" (429) every fetch pauses for PAUSE seconds, so the desk never hammers a feed that is
limiting it; paused() tells the pages, which say so.
"""
import datetime as dt
import json
import random
import re
import email.utils
import xml.etree.ElementTree as ET
from urllib.parse import quote

import anvil.http
from anvil.tables import app_tables

from . import common as C

BASE = "https://query1.finance.yahoo.com"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                         "Chrome/131.0 Safari/537.36", "Accept": "application/json,text/xml,*/*"}
SYMBOL = re.compile(r"^[A-Z0-9^][A-Z0-9^=.\-]{0,14}$")

# chart ranges the app offers: label -> (Yahoo range, interval, seconds a copy stays fresh)
RANGES = {
    "1D": ("1d", "5m", 60), "5D": ("5d", "15m", 120), "1M": ("1mo", "60m", 600), "6M": ("6mo", "1d", 900),
    "YTD": ("ytd", "1d", 900), "1Y": ("1y", "1d", 900), "5Y": ("5y", "1wk", 3600), "MAX": ("max", "1mo", 6 * 3600),
}


PAUSE = 120  # seconds without requests after Yahoo answered "too many requests"


class FeedDown(Exception):
    """Yahoo didn't answer and there is no earlier copy to show."""


class NotFound(Exception):
    """Yahoo knows no such symbol (or has no prices for it)."""


def clean_symbol(value):
    """'nvda us equity' -> 'NVDA'; None when it can't be a symbol (symbols come from the browser)."""
    s = C.text(value, 40).upper()
    s = re.sub(r"\s+(US\s+)?(EQUITY|EQ|INDEX|CURNCY|COMDTY)$", "", s).replace(" US", "").strip()
    return s if SYMBOL.match(s) else None


# ------------------------------------------------------------------------------------------------ the cache
def _row(key):
    """The cache row of a key. Two visitors at the same second can both add one: keep the newest and drop the rest, because
    table.get() refuses to answer when there are two."""
    rows = sorted(app_tables.market_cache.search(key=key), key=lambda r: r["fetched"] or C.now(), reverse=True)
    for extra in rows[1:]:
        extra.delete()
    return rows[0] if rows else None


def paused():
    """Seconds left of the pause after a 429, or 0."""
    row = _row("feed:pause")
    if row is None or row["fetched"] is None:
        return 0
    return max(0, int(PAUSE - (C.now() - row["fetched"]).total_seconds()))


def _pause():
    row = _row("feed:pause")
    if row is None:
        app_tables.market_cache.add_row(key="feed:pause", data={"why": "429"}, fetched=C.now())
    else:
        row["fetched"] = C.now()


def _cached(key, ttl, fetch):
    """(data, fetched ISO, stale) for a cache key: fresh copy, new fetch, or (feed down) the last copy."""
    row = _row(key)
    if row is not None and row["fetched"] is not None and (C.now() - row["fetched"]).total_seconds() < ttl:
        return row["data"], C.iso(row["fetched"]), False
    try:
        if paused():
            raise FeedDown("paused after too many requests")
        data = fetch()
    except NotFound:
        raise
    except Exception as e:  # network, Yahoo throttling, a changed reply: serve the last copy if there is one
        if row is not None:
            return row["data"], C.iso(row["fetched"]), True
        raise FeedDown(str(e)[:200])
    stamp = C.now()
    if row is None:
        app_tables.market_cache.add_row(key=key, data=data, fetched=stamp)
    else:
        row.update(data=data, fetched=stamp)
    if random.random() < 0.02:
        _prune()
    return data, C.iso(stamp), False


def _prune(days=10):
    """Drop copies nobody asked for in a while (the table only ever holds what was looked at)."""
    cutoff = C.now() - dt.timedelta(days=days)
    for r in app_tables.market_cache.search():
        if r["fetched"] is None or r["fetched"] < cutoff:
            r.delete()


def _get_json(url):
    try:
        return anvil.http.request(url, headers=HEADERS, json=True, timeout=15)
    except anvil.http.HttpError as e:
        if getattr(e, "status", None) in (400, 404):
            raise NotFound(url)
        if getattr(e, "status", None) == 429:
            _pause()
        raise


def _get_text(url):
    r = anvil.http.request(url, headers=HEADERS, timeout=15)
    raw = r.get_bytes() if hasattr(r, "get_bytes") else r
    return raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw)


def _r(x, nd=4):
    return None if x is None else round(float(x), nd)


def _meta(m):
    keep = ["symbol", "currency", "exchangeName", "fullExchangeName", "instrumentType", "regularMarketPrice",
            "regularMarketTime", "chartPreviousClose", "previousClose", "regularMarketDayHigh", "regularMarketDayLow",
            "regularMarketVolume", "fiftyTwoWeekHigh", "fiftyTwoWeekLow", "longName", "shortName", "exchangeTimezoneName",
            "gmtoffset", "priceHint"]
    return _true_prev({k: m.get(k) for k in keep if m.get(k) is not None}, m.get("regularMarketChangePercent"))


def _true_prev(meta, pct):
    """Once a session is over Yahoo rolls the "previous close" of futures, yields and some indices forward to the last
    price, so the day's move reads 0.00% (gold on 24 Dec 2026: really +0.78%). Yahoo's own percentage, when it sends one,
    gives the real previous close back. When that is 0 too and the last trade is over 90 minutes old, the move is unknown
    and the desk shows no change instead of a zero."""
    last, prev = meta.get("regularMarketPrice"), meta.get("chartPreviousClose")
    if not last or prev != last:
        return meta
    old = C.now().timestamp() - (meta.get("regularMarketTime") or 0) > 5400
    if pct:
        meta["chartPreviousClose"] = meta["previousClose"] = _r(last / (1 + pct / 100), 6)
    elif old:
        meta.pop("chartPreviousClose", None)
        meta.pop("previousClose", None)
    return meta


# ------------------------------------------------------------------------------------------------ prices
def _fetch_chart(sym, rng, interval):
    url = "%s/v8/finance/chart/%s?range=%s&interval=%s&includePrePost=false&events=div%%2Csplits" % (
        BASE, quote(sym, safe=""), rng, interval)
    d = _get_json(url)
    chart = (d or {}).get("chart") or {}
    if chart.get("error") or not chart.get("result"):
        raise NotFound(sym)
    res = chart["result"][0]
    ts = res.get("timestamp") or []
    q = ((res.get("indicators") or {}).get("quote") or [{}])[0]
    adj = (((res.get("indicators") or {}).get("adjclose") or [{}])[0] or {}).get("adjclose")
    out: dict = {"meta": _meta(res.get("meta") or {}), "t": [], "o": [], "h": [], "l": [], "c": [], "v": [], "a": []}
    for i, t in enumerate(ts):
        c = (q.get("close") or [None] * len(ts))[i]
        if c is None:
            continue
        o, h, lo = [(q.get(k) or [None] * len(ts))[i] for k in ("open", "high", "low")]
        out["t"].append(int(t))
        out["c"].append(_r(c))
        out["o"].append(_r(o if o is not None else c))
        out["h"].append(_r(h if h is not None else c))
        out["l"].append(_r(lo if lo is not None else c))
        out["v"].append(int((q.get("volume") or [0] * len(ts))[i] or 0))
        out["a"].append(_r(adj[i]) if adj and i < len(adj) and adj[i] is not None else _r(c))
    if not out["t"]:
        raise NotFound(sym)
    return _one_last_bar(out, interval)


def _one_last_bar(out, interval):
    """Yahoo adds the latest price as an extra bar beside the unfinished day, week or month, so the last change read 0.00%.
    Two bars closer together than one interval are the same bar: make them one."""
    gap = {"1d": 0.5, "1wk": 6, "1mo": 27}.get(interval)
    t = out["t"]
    if gap and len(t) > 1 and t[-1] - t[-2] < gap * 86400:
        for k, join in (("t", lambda a, b: a), ("o", lambda a, b: a), ("h", max), ("l", min), ("c", lambda a, b: b),
                        ("v", max), ("a", lambda a, b: b)):
            out[k][-2:] = [join(*out[k][-2:])]
    return out


def chart(sym, rng="1Y"):
    """Prices for one symbol over one of RANGES (label). (data, fetched, stale)."""
    yr, interval, ttl = RANGES[rng]
    return _cached("chart:%s:%s" % (sym, rng), ttl, lambda: _fetch_chart(sym, yr, interval))


def daily(sym, years=5):
    """Daily dates + adjusted closes for backtests and risk: {"d": ["2024-01-02", ...], "p": [...], "meta": {...}}."""
    yr = "1y" if years <= 1 else "2y" if years <= 2 else "5y" if years <= 5 else "10y" if years <= 10 else "max"

    def fetch():
        raw = _fetch_chart(sym, yr, "1d")
        off = int(raw["meta"].get("gmtoffset") or 0)
        days, prices = [], []
        for t, a in zip(raw["t"], raw["a"]):
            d = dt.datetime.fromtimestamp(t + off, dt.timezone.utc).date().isoformat()
            if days and days[-1] == d:  # Yahoo sometimes repeats today's bar
                prices[-1] = a
                continue
            days.append(d)
            prices.append(a)
        return {"d": days, "p": prices, "meta": raw["meta"]}
    return _cached("daily:%s:%s" % (sym, yr), 6 * 3600 if yr in ("10y", "max") else 1800, fetch)


def _fetch_history(sym, rng):
    """Daily bars as they traded (split-adjusted, NOT dividend-adjusted) + the dividends and splits themselves."""
    d = _get_json("%s/v8/finance/chart/%s?range=%s&interval=1d&includePrePost=false&events=div%%2Csplits" % (
        BASE, quote(sym, safe=""), rng))
    ch = (d or {}).get("chart") or {}
    if ch.get("error") or not ch.get("result"):
        raise NotFound(sym)
    res = ch["result"][0]
    meta = _meta(res.get("meta") or {})
    off = int(meta.get("gmtoffset") or 0)

    def day(t):
        return dt.datetime.fromtimestamp(int(t) + off, dt.timezone.utc).date().isoformat()
    ind = res.get("indicators") or {}
    q = (ind.get("quote") or [{}])[0]
    adj = ((ind.get("adjclose") or [{}])[0] or {}).get("adjclose") or []
    closes, highs, lows = q.get("close") or [], q.get("high") or [], q.get("low") or []
    out: dict = {"d": [], "c": [], "h": [], "l": [], "a": [], "div": [], "split": [], "meta": meta}
    for i, t in enumerate(res.get("timestamp") or []):
        c = closes[i] if i < len(closes) else None
        if c is None:
            continue
        hi = highs[i] if i < len(highs) and highs[i] is not None else c
        lo = lows[i] if i < len(lows) and lows[i] is not None else c
        a = adj[i] if i < len(adj) and adj[i] is not None else c
        dd = day(t)
        if out["d"] and out["d"][-1] == dd:  # Yahoo sometimes repeats today's bar
            for k in ("d", "c", "h", "l", "a"):
                out[k].pop()
        for k, v in (("d", dd), ("c", _r(c)), ("h", _r(hi)), ("l", _r(lo)), ("a", _r(a))):
            out[k].append(v)
    if not out["d"]:
        raise NotFound(sym)
    ev = res.get("events") or {}
    out["div"] = sorted([day(x["date"]), _r(x["amount"], 6)] for x in (ev.get("dividends") or {}).values() if x.get("amount"))
    out["split"] = sorted([day(x["date"]), float(x["numerator"]) / float(x["denominator"])]
                          for x in (ev.get("splits") or {}).values() if x.get("numerator") and x.get("denominator"))
    return out


def history(sym, start=None):
    """Daily history that reaches back to `start` (ISO date; None = a year). (data, fetched, stale)."""
    days = (C.now().date() - dt.date.fromisoformat(start)).days if start else 0
    rng = "1y" if days < 355 else "2y" if days < 720 else "5y" if days < 1815 else "10y" if days < 3640 else "max"
    return _cached("hist:%s:%s" % (sym, rng), 3 * 3600, lambda: _fetch_history(sym, rng))


def _fetch_spark(symbols):
    url = "%s/v7/finance/spark?symbols=%s&range=1d&interval=15m" % (BASE, ",".join(quote(s, safe="") for s in symbols))
    d = _get_json(url)
    out = {}
    for item in ((d or {}).get("spark") or {}).get("result") or []:
        resp = (item.get("response") or [None])[0]
        if not resp:
            continue
        raw = ((resp.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
        times = resp.get("timestamp") or []
        pts = [(int(t), _r(c)) for t, c in zip(times, raw) if c is not None]
        out[item.get("symbol")] = {"meta": _meta(resp.get("meta") or {}), "c": [c for _t, c in pts], "t": [t for t, _c in pts]}
    return out


def spark(symbols):
    """Today's quote + intraday closes for many symbols (cached per batch of 20 for a minute).
    Returns ({sym: {...}}, oldest fetched ISO, any stale, failed batches)."""
    out, stamps, stale, failed = {}, [], False, 0
    for i in range(0, len(symbols), 20):
        batch = symbols[i:i + 20]
        try:
            data, fetched, st = _cached("spark3:" + ",".join(batch), 60, lambda b=batch: _fetch_spark(b))
        except (FeedDown, NotFound):
            failed += 1
            continue
        out.update(data)
        stamps.append(fetched)
        stale = stale or st
    return out, (min(stamps) if stamps else None), stale, failed


# ------------------------------------------------------------------------------------------------ headlines
def _strip(html_text):
    s = re.sub(r"<[^>]+>", " ", html_text or "")
    s = s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&quot;", '"').replace("&#39;", "'")
    return re.sub(r"\s+", " ", s).strip()


def parse_rss(xml_text, default_source):
    """RSS 2.0 items -> plain dicts (Yahoo and Google News share the shape; Google adds <source>)."""
    items = []
    try:
        root = ET.fromstring(xml_text.encode("utf-8") if isinstance(xml_text, str) else xml_text)
    except ET.ParseError:
        return items
    for it in root.iter("item"):
        title = _strip(it.findtext("title") or "")
        link = (it.findtext("link") or "").strip()
        if not title or not link.startswith("http"):
            continue
        src_el = it.find("source")
        source = (src_el.text or "").strip() if src_el is not None and src_el.text else default_source
        if source and title.endswith(" - " + source):
            title = title[: -len(" - " + source)]
        when = None
        pub = it.findtext("pubDate")
        if pub:
            try:
                when = C.iso(email.utils.parsedate_to_datetime(pub))
            except (TypeError, ValueError):
                when = None
        summary = _strip(it.findtext("description") or "")
        if summary.startswith(title) or "news.google.com" in link:
            summary = ""  # Google's description repeats the title as a link
        items.append({"title": title[:220], "link": link[:600], "source": source[:60], "published": when,
                      "summary": summary[:320]})
    return items


def _fetch_news(sym):
    found = []
    if sym:
        y = "https://feeds.finance.yahoo.com/rss/2.0/headline?s=%s&region=US&lang=en-US" % quote(sym, safe="")
        g = "https://news.google.com/rss/search?q=%s&hl=en-US&gl=US&ceid=US:en" % quote('"%s" stock' % sym.split(".")[0].lstrip("^"))
    else:
        y = "https://feeds.finance.yahoo.com/rss/2.0/headline?s=%5EGSPC,%5EDJI,%5EIXIC&region=US&lang=en-US"
        g = "https://news.google.com/rss/search?q=stock+market+today&hl=en-US&gl=US&ceid=US:en"
    errors = 0
    for url, src in ((y, "Yahoo Finance"), (g, "Google News")):
        try:
            found += parse_rss(_get_text(url), src)
        except Exception:
            errors += 1
    if errors == 2:
        raise RuntimeError("both news feeds failed")
    seen, out = set(), []
    for it in found:
        k = re.sub(r"\W+", "", it["title"].lower())[:80]
        if k in seen:
            continue
        seen.add(k)
        out.append(it)
    out.sort(key=lambda it: it["published"] or "", reverse=True)
    return out[:40]


def news(sym=None):
    return _cached("news:%s" % (sym or "_market"), 600, lambda: _fetch_news(sym))


# ------------------------------------------------------------------------------------------------ symbol search
def _fetch_search(q):
    d = _get_json("%s/v1/finance/search?q=%s&quotesCount=12&newsCount=0&listsCount=0" % (BASE, quote(q)))
    out = []
    for x in (d or {}).get("quotes") or []:
        if not x.get("symbol"):
            continue
        out.append({"symbol": x["symbol"], "name": x.get("longname") or x.get("shortname") or x["symbol"],
                    "exchange": x.get("exchDisp") or x.get("exchange") or "", "type": x.get("typeDisp") or x.get("quoteType") or ""})
    return out


def search(q):
    return _cached("search:" + q.lower(), 24 * 3600, lambda: _fetch_search(q))


def dumps(x):
    return json.dumps(x, separators=(",", ":"))
