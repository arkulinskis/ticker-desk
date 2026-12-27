"""What a security did since a moment that was written down (a club pitch, a practice trade), beside the index over the same time.

    quote(sym)                     -> the price to write down: {"price","ccy","at","day","src","name","bench","stale"} or None
    close_on(sym, day)             -> the same for an earlier day: that day's close (or the last one before it), marked as a close
    since(sym, price, day, until)  -> {"ret", "bench", "diff", "last", "stamp", "from", "to"} as fractions, or None without prices

How it counts: total return, dividends reinvested, from the price written down to the latest price (or the close of `until`).
Yahoo's adjusted closes carry the dividends, the written price is corrected for later splits. The index is SPY, a fund on the S&P 500, with
its dividends, from its own price of the same moment; every symbol is in its own currency, exchange rates are not included."""
import bisect
import datetime as dt

from . import common as C
from . import Clock, Feed, Markets

BENCH, BENCH_NAME = "SPY", "S&P 500 (SPY, with dividends)"


def day_of(meta):
    """The exchange's calendar day of a quote's own time."""
    at = meta.get("regularMarketTime")
    if not at:
        return None
    return dt.datetime.fromtimestamp(int(at) + int(meta.get("gmtoffset") or 0), dt.timezone.utc).date().isoformat()


def quotes(symbols):
    """{sym: the price to write down} for the symbols the feed answers for, and whether any of it is an older copy."""
    data, _f, stale, _n = Feed.spark(list(dict.fromkeys(symbols)))
    out = {}
    for s in symbols:
        m = (data.get(s) or {}).get("meta") or {}
        if m.get("regularMarketPrice") is None or not m.get("regularMarketTime"):
            continue
        out[s] = {"price": m["regularMarketPrice"], "ccy": m.get("currency") or "", "at": int(m["regularMarketTime"]), "day": day_of(m),
                  "src": Clock.stamp(m, s), "old": Clock.age(m)["old"], "stale": stale, "meta": m,
                  "price_s": Markets.fmt_num(m["regularMarketPrice"], Markets.places_for(m["regularMarketPrice"], m.get("priceHint")))}
    return out


def close_on(sym, day):
    """The close of `day`, or of the last trading day before it. None when the history doesn't reach back."""
    h, _f, _s = Feed.history(sym, day)
    i = bisect.bisect_right(h["d"], day) - 1
    if i < 0:
        return None
    f = split_factor(h, h["d"][i])
    p = h["c"][i] * f  # as it traded that day, before later splits
    y, m, d = h["d"][i].split("-")
    return {"price": p, "ccy": h["meta"].get("currency") or "", "at": None, "day": h["d"][i], "price_s": Markets.fmt_num(p, Markets.places_for(p)),
            "src": "close of %d %s %s, %s" % (int(d), Clock.MONTHS[int(m) - 1], y, Clock.delay(h["meta"], sym)["src_s"].split(",")[0])}


def split_factor(h, day):
    f = 1.0
    for d, x in h["split"]:
        if d > day:
            f *= x
    return f


def total_return(sym, price, day, until=None, live=None):
    """Return of one symbol from `price` on `day` (dividends reinvested), or None. live = its meta from a fresh quote."""
    try:
        h, _f, _s = Feed.history(sym, day)
    except (Feed.FeedDown, Feed.NotFound):
        return None
    i = bisect.bisect_right(h["d"], day) - 1
    if i < 0 or not price or not h["a"][i]:
        return None
    j = len(h["d"]) - 1 if until is None else bisect.bisect_right(h["d"], until) - 1
    if j < i:
        return None
    then = price / split_factor(h, h["d"][i])
    grown = (h["a"][j] / h["a"][i]) * (h["c"][i] / then)
    if until is None and live and live.get("regularMarketPrice") and h["c"][j]:
        # the cached history can be hours older than the quote; a split between the two would already be in both
        newer = (live.get("regularMarketTime") or 0) >= (h["meta"].get("regularMarketTime") or 0)
        if newer:
            grown *= live["regularMarketPrice"] / h["c"][j]
    return {"ret": grown - 1, "to": h["d"][j]}


def since(sym, price, day, bench_price, bench_day, until=None, live=None):
    """Both returns and their difference. live = quotes() of this moment, so a list of pitches asks Yahoo once."""
    live = live or {}
    a = total_return(sym, price, day, until, (live.get(sym) or {}).get("meta"))
    if a is None:
        return None
    b = total_return(BENCH, bench_price, bench_day, until, (live.get(BENCH) or {}).get("meta")) if bench_price and bench_day else None
    return {"ret": a["ret"], "bench": b["ret"] if b else None, "diff": a["ret"] - b["ret"] if b else None, "to": a["to"]}


def shown(r):
    """Display text of since()'s reply; dashes when the feed had nothing."""
    r = r or {}
    d = r.get("diff")
    return {"ret_s": Markets.fmt_pct(r.get("ret"), 1), "ret_tone": Markets.tone(r.get("ret")), "bench_s": Markets.fmt_pct(r.get("bench"), 1),
            "diff": d, "diff_s": "–" if d is None else "{:+.1f} points".format(d * 100), "diff_tone": Markets.tone(d)}


def add_days(iso, n):
    return (dt.date.fromisoformat(iso[:10]) + dt.timedelta(days=n)).isoformat()


# ------------------------------------------------------------------------------------------------ calendar files
def ics(events, name):
    """A calendar file of all-day events: [(uid, ISO day, title, text)]. Opens in every calendar; nothing is sent by the desk."""
    def esc(s):
        return str(s).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")

    def fold(line):
        out, raw = [], line.encode("utf-8")
        while len(raw) > 73:
            cut = 73
            while raw[cut] & 0xC0 == 0x80:  # never inside a letter
                cut -= 1
            out.append(raw[:cut].decode("utf-8"))
            raw = b" " + raw[cut:]
        return "\r\n".join(out + [raw.decode("utf-8")])
    stamp = C.now().strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Ticker Desk//EN", "CALSCALE:GREGORIAN", "X-WR-CALNAME:" + esc(name)]
    for uid, day, title, text in events:
        lines += ["BEGIN:VEVENT", "UID:%s@tickerdesk" % re_safe(uid), "DTSTAMP:" + stamp, "DTSTART;VALUE=DATE:" + day.replace("-", ""),
                  "DTEND;VALUE=DATE:" + add_days(day, 1).replace("-", ""), "SUMMARY:" + esc(title), "DESCRIPTION:" + esc(text),
                  "TRANSP:TRANSPARENT", "BEGIN:VALARM", "ACTION:DISPLAY", "TRIGGER:PT9H", "DESCRIPTION:" + esc(title), "END:VALARM", "END:VEVENT"]
    return "\r\n".join(fold(x) for x in lines + ["END:VCALENDAR"]) + "\r\n"


def re_safe(s):
    return "".join(c if c.isalnum() else "-" for c in str(s))


def cell(v):
    """A CSV cell that a spreadsheet can't run as a formula (text typed by other people)."""
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t") and not _plain_number(s) else s


def _plain_number(s):
    try:
        float(s.replace("%", ""))
        return True
    except ValueError:
        return False
