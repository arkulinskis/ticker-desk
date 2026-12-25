"""Currencies: what a quote's unit is worth (London quotes in pence, Johannesburg in cents, Tel Aviv in agorot), exchange
rates to US dollars (Yahoo's XXXUSD=X pairs) and how much money changed hands in a security today."""
from . import Feed

SUB = {"GBp": ("GBP", 100.0), "GBX": ("GBP", 100.0), "ZAc": ("ZAR", 100.0), "ILA": ("ILS", 100.0)}
BASES = ["USD", "EUR", "GBP", "CAD", "CHF", "AUD", "JPY", "SEK", "NOK", "DKK", "PLN"]
SIGNS = {"USD": "$", "EUR": "€", "GBP": "£", "CAD": "C$", "AUD": "A$", "JPY": "¥"}
UNIT_NAMES = {"GBp": "pence", "GBX": "pence", "ZAc": "cents", "ILA": "agorot"}


def major(ccy):
    """'GBp' -> ('GBP', 100.0); 'USD' -> ('USD', 1.0)."""
    return SUB.get(ccy or "", (ccy or "USD", 1.0))


def pair(ccy):
    return "%sUSD=X" % ccy


def money(x, ccy, places=2, sign=False):
    if x is None:
        return "–"
    if ccy == "JPY":
        places = 0
    if round(abs(x), places) == 0:
        x = 0.0
    s = SIGNS.get(ccy)
    body = "{:,.{p}f}".format(abs(x), p=places)
    pre = "-" if x < 0 else ("+" if sign and x > 0 else "")
    return pre + (s + body if s else "%s %s" % (body, ccy))


def big_usd(x):
    if not x:
        return ""
    for size, unit in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if x >= size:
            return "$%.1f%s" % (x / size, unit)
    return "$%.0f" % x


def rates_now(ccys):
    """{currency: US dollars for one unit, now} for the currencies the feed answers for."""
    out = {"USD": 1.0}
    want = sorted({c for c in ccys if c and c != "USD"})
    if want:
        data, _f, _s, _n = Feed.spark([pair(c) for c in want])
        for c in want:
            px = (data.get(pair(c)) or {}).get("meta", {}).get("regularMarketPrice")
            if px:
                out[c] = px
    return out


def traded(meta, rates):
    """Money that changed hands today in US dollars, or None when that has no meaning (indices, currencies, futures)."""
    kind, vol, px = meta.get("instrumentType"), meta.get("regularMarketVolume"), meta.get("regularMarketPrice")
    if not vol or not px:
        return None
    ccy, unit = major(meta.get("currency"))
    rate = rates.get(ccy)
    if rate is None:
        return None
    if kind in ("EQUITY", "ETF"):
        return px * vol / unit * rate
    if kind == "CRYPTOCURRENCY":
        return vol * rate  # Yahoo already gives coins' volume as money
    return None
