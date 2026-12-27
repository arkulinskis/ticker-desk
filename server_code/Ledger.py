"""The holdings ledger (HOLD): buys and sells in, an honest "what did I make" out.

    clean_trades(raw)      -> ([trade], [problem sentences])       trade = {symbol, side, shares, price, fee, date}
    report(trades, base)   -> everything the Holdings page shows, in the base currency

How it counts (the page's "How this is counted" says the same):
- Shares and prices are typed as they were ON THE DAY. Splits after that day are applied here (Yahoo's prices and dividends
  are already split-adjusted), so nobody rewrites old trades after a 10-for-1.
- An empty price means that day's close. A price in the quote's own unit: London shares in pence, like the exchange.
- Money paid is turned into the base currency at THAT day's rate and never re-converted; the value uses today's rate. The
  gap is shown as its own number, the currency effect: cost x shares x (rate now - rate then).
- Sells use the oldest shares first (FIFO). A sell of more than is held counts only what is held, and says so.
- Dividends: every ex-date after a buy, for the shares held the day before, at the ex-date's rate, before tax.
- A symbol without prices is left out of the totals and named. Nothing is guessed.
Members' trades live in the trades table; a guest's stay in their browser and are only passed through here."""
import bisect
import csv
import datetime as dt
import io

import anvil.server
import anvil.tables as tables
from anvil.tables import app_tables

from . import common as C
from . import Clock, Feed, Markets, Money

MAX_TRADES, MAX_SYMBOLS = 300, 25
GUEST_TRADES, GUEST_SYMBOLS = 60, 12
EXAMPLE: list[tuple[str, str, float, int]] = [("SPY", "buy", 20, 1100), ("NVDA", "buy", 5, 1060), ("SHEL.L", "buy", 150, 800),
                                              ("KO", "buy", 60, 700), ("NVDA", "sell", 15, 250)]  # days ago; real prices of those days


# ------------------------------------------------------------------------------------------------ reading what was typed
def _num(v):
    """'1,234.50' / '12,5' / 12 -> float; None when empty; ValueError when it isn't a number."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if isinstance(v, bool):
        raise ValueError("not a number")
    if isinstance(v, (int, float)):
        f = float(v)
    else:
        s = v.strip().replace(" ", "").replace("\u00a0", "").lstrip("$€£")
        if "," in s and "." in s:
            s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
        elif s.count(",") == 1 and len(s.split(",")[1]) != 3:
            s = s.replace(",", ".")
        else:
            s = s.replace(",", "")
        f = float(s)
    if f != f or f in (float("inf"), float("-inf")):
        raise ValueError("not a number")
    return f


def _date(v):
    """ISO, 20240131 or 2024/01/31 -> ISO text; None when it isn't a date. (Day-first and month-first dates are refused: guessing
    which one was meant would put trades on the wrong day.)"""
    s = str(v or "").strip()[:10].replace("/", "-")
    if len(s) == 8 and s.isdigit():
        s = "%s-%s-%s" % (s[:4], s[4:6], s[6:])
    try:
        return dt.date.fromisoformat(s).isoformat()
    except ValueError:
        return None


def clean_trade(raw):
    """One typed trade -> (trade, None) or (None, "what is wrong")."""
    if not isinstance(raw, dict):
        return None, "That isn't a trade."
    sym = Feed.clean_symbol(raw.get("symbol"))
    if not sym:
        return None, "%r isn't a symbol." % (str(raw.get("symbol") or "")[:20],)
    side = str(raw.get("side") or "buy").strip().lower()
    if side not in ("buy", "sell"):
        return None, "%s: a trade is a buy or a sell." % sym
    day = _date(raw.get("date"))
    if not day:
        return None, "%s: the date must look like 2024-01-31." % sym
    if day > C.now().date().isoformat():
        return None, "%s: %s is in the future." % (sym, day)
    if day < "1970-01-01":
        return None, "%s: %s is too long ago for the price history." % (sym, day)
    try:
        shares, price, fee = _num(raw.get("shares")), _num(raw.get("price")), _num(raw.get("fee"))
    except ValueError:
        return None, "%s: shares, price and fee must be numbers." % sym
    if shares is None or not 0 < shares <= 1e10:
        return None, "%s: how many shares? A number above 0." % sym
    if price is not None and not 0 < price <= 1e9:
        return None, "%s: the price must be above 0, or empty for that day's close." % sym
    if fee is not None and not 0 <= fee <= 1e7:
        return None, "%s: the fee can't be negative." % sym
    return {"symbol": sym, "side": side, "shares": shares, "price": price, "fee": fee or 0.0, "date": day}, None


def clean_trades(rows, max_trades=MAX_TRADES, max_symbols=MAX_SYMBOLS):
    if not isinstance(rows, list):
        return [], ["That isn't a list of trades."]
    good, bad = [], []
    for r in rows[:max_trades]:
        t, err = clean_trade(r)
        if err:
            bad.append(err)
        else:
            if isinstance(r.get("id"), str):
                t["id"] = r["id"]
            good.append(t)
    if len(rows) > max_trades:
        bad.append("Only the first %d trades were read." % max_trades)
    syms = list(dict.fromkeys(t["symbol"] for t in good))
    if len(syms) > max_symbols:
        cut = set(syms[max_symbols:])
        good = [t for t in good if t["symbol"] not in cut]
        bad.append("Up to %d different symbols: left out %s." % (max_symbols, ", ".join(sorted(cut))))
    return good, bad


HEADS = {"symbol": ("symbol", "ticker", "code"), "side": ("side", "type", "transaction type", "action", "transaction"),
         "shares": ("shares", "quantity", "qty", "units", "amount of shares"), "date": ("trade date", "date", "transaction date"),
         "price": ("purchase price", "price", "price per share", "unit price"), "fee": ("fee", "commission", "fees", "costs")}


def parse_csv_text(text):
    """A CSV (ours, Yahoo Finance's portfolio export, or anything with symbol, date and shares columns) -> (trades, problems)."""
    text = str(text or "").lstrip("\ufeff").strip()
    if not text:
        return [], ["The file is empty."]
    if len(text) > 400000:
        return [], ["That file is too big. Up to %d trades at a time." % MAX_TRADES]
    head = text.splitlines()[0]
    sep = max(",;\t", key=head.count)
    rows = list(csv.reader(io.StringIO(text), delimiter=sep))
    names = [h.strip().lower() for h in rows[0]]
    col = {}
    for key, options in HEADS.items():
        for o in options:
            if o in names:
                col[key] = names.index(o)
                break
    lacking = [k for k in ("symbol", "shares", "date") if k not in col]
    if lacking:
        return [], ["The first line must name the columns. Missing: %s. Use: date, side, symbol, shares, price, fee." % ", ".join(lacking)]
    raw = []
    for line in rows[1:]:
        cell = {k: (line[i].strip() if i < len(line) else "") for k, i in col.items()}
        if not cell.get("symbol") and not cell.get("shares"):
            continue
        side = (cell.get("side") or "buy").lower()
        cell["side"] = "sell" if side.startswith(("sell", "sold")) else "buy" if side.startswith(("buy", "bought")) or not side else side
        if cell["shares"].startswith("-"):  # some brokers write a sell as a negative number of shares
            cell["side"], cell["shares"] = "sell", cell["shares"][1:]
        raw.append(cell)
    if not raw:
        return [], ["No trades found under the first line."]
    return clean_trades(raw)


def to_csv(trades):
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["date", "side", "symbol", "shares", "price", "fee"])
    for t in sorted(trades, key=lambda t: t["date"]):
        w.writerow([t["date"], t["side"], t["symbol"], "%.10g" % t["shares"], "" if t["price"] is None else "%.10g" % t["price"],
                    "%.10g" % (t["fee"] or 0)])
    return out.getvalue()


# ------------------------------------------------------------------------------------------------ the sums
class Series:
    """A daily series you can ask "the last value on or before this day"."""

    def __init__(self, days, values):
        self.d, self.v = days, values

    def at(self, day):
        i = bisect.bisect_right(self.d, day) - 1
        return self.v[max(i, 0)] if self.d else None


def factor_after(splits, day):
    f = 1.0
    for d, x in splits:
        if d > day:
            f *= x
    return f


def yearly(flows):
    """Money-weighted return per year for [(date, cash)], cash in negative. None when there is no single answer."""
    if not any(x < 0 for _d, x in flows) or not any(x > 0 for _d, x in flows):
        return None
    d0 = min(d for d, _x in flows)
    pts = [((d - d0).days / 365.25, x) for d, x in flows]

    def npv(r):
        return sum(x / (1 + r) ** t for t, x in pts)
    lo, hi = -0.99, 20.0
    if npv(lo) * npv(hi) > 0:
        return None
    for _ in range(80):
        mid = (lo + hi) / 2
        if npv(lo) * npv(mid) <= 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def report(trades, base):
    """The whole Holdings page. trades = clean_trades()' output."""
    trades = sorted(trades, key=lambda t: (t["date"], t["side"]))  # buys before sells on the same day
    syms = list(dict.fromkeys(t["symbol"] for t in trades))
    first = min(t["date"] for t in trades)
    today = C.now().date()
    quotes, _fetched, stale, _failed = Feed.spark(syms)
    hist, left_out, warnings = {}, [], []
    for s in syms:
        try:
            hist[s], _f, st = Feed.history(s, min(t["date"] for t in trades if t["symbol"] == s))
            stale = stale or st
        except (Feed.FeedDown, Feed.NotFound):
            left_out.append(s)
    syms = [s for s in syms if s in hist]
    if not syms:
        return C.fail(Markets.feed_down() if Feed.paused() else "No price history for %s right now." % ", ".join(left_out))

    # exchange rates: US dollars for one unit, by day
    unit = {s: Money.major(hist[s]["meta"].get("currency")) for s in syms}
    usd = {}
    for ccy in {c for c, _u in unit.values()} | {base}:
        if ccy == "USD":
            continue
        try:
            h, _f, st = Feed.history(Money.pair(ccy), first)
            usd[ccy] = Series(h["d"], h["c"])
            stale = stale or st
        except (Feed.FeedDown, Feed.NotFound):
            if ccy == base:
                return C.fail("No exchange rate for %s right now. Pick another currency or try again in a minute." % base)
            gone = [s for s in syms if unit[s][0] == ccy]
            left_out += gone
            syms = [s for s in syms if s not in gone]
    if not syms:
        return C.fail("No exchange rates right now, so nothing can be added up. Try again in a minute.")
    live = Money.rates_now({c for c, _u in unit.values()} | {base})

    def rate(ccy, day):
        a = 1.0 if ccy == "USD" else usd[ccy].at(day)
        b = 1.0 if base == "USD" else usd[base].at(day)
        return a / b

    def rate_now(ccy):
        if ccy == base:
            return 1.0
        if ccy in live and base in live:
            return live[ccy] / live[base]
        return rate(ccy, today.isoformat())

    rows: list = []
    flows: list = []
    tot = {"value": 0.0, "cost": 0.0, "price": 0.0, "fx": 0.0, "div": 0.0, "real": 0.0, "paid": 0.0, "day": 0.0}
    by_year, pos, spy_flows = {}, {}, []
    for s in syms:
        h, (ccy, u) = hist[s], unit[s]
        close = Series(h["d"], h["c"])
        q = quotes.get(s)
        meta = (q or {}).get("meta") or h["meta"]
        last = meta.get("regularMarketPrice") or h["c"][-1]
        fx = rate_now(ccy)
        lots: list = []
        steps: list = []
        held = 0.0
        r = {"price": 0.0, "fx": 0.0, "div": 0.0, "paid": 0.0}
        events = [(t["date"], 1, t) for t in trades if t["symbol"] == s] + [(d, 0, a) for d, a in h["div"]]
        for day, kind, x in sorted(events, key=lambda e: (e[0], e[1])):  # a dividend belongs to who held the day before
            if kind == 0:
                if held > 1e-9:
                    cash = held * x / u * rate(ccy, day)
                    r["div"] += cash
                    by_year[day[:4]] = by_year.get(day[:4], 0.0) + cash
                    flows.append((dt.date.fromisoformat(day), cash))
                continue
            if day < h["d"][0]:
                warnings.append("%s has no prices before %s, so the trade of %s is left out." % (s, h["d"][0], day))
                continue
            f = factor_after(h["split"], day)
            shares, that_close, fee = x["shares"] * f, close.at(day), (x["fee"] or 0) / u
            px = that_close if x["price"] is None else x["price"] / f
            if x["price"] is not None and not 0.6 < px / that_close < 1.67:
                name = Money.UNIT_NAMES.get(h["meta"].get("currency"))
                warnings.append("%s on %s: you typed %s, it closed at %s%s that day. Check the price." % (
                    s, day, Markets.fmt_num(x["price"]), Markets.fmt_num(that_close * f), " " + name if name else ""))
            fxd = rate(ccy, day)
            if x["side"] == "buy":
                cost = px / u + (fee / shares if shares else 0)
                lots.append([shares, cost, fxd])
                held += shares
                r["paid"] += shares * cost * fxd
                flows.append((dt.date.fromisoformat(day), -shares * cost * fxd))
                spy_flows.append((day, shares * cost * fxd))
            else:
                if shares > held + 1e-6:
                    warnings.append("%s on %s: you sold %s but held %s. Only what you held is counted." % (
                        s, day, _shares(shares), _shares(held)))
                    shares = held
                if shares <= 1e-9:
                    continue
                net, left = px / u - fee / shares, shares
                while left > 1e-9 and lots:
                    lot = lots[0]
                    n = min(left, lot[0])
                    r["price"] += n * (net - lot[1]) * fxd
                    r["fx"] += n * lot[1] * (fxd - lot[2])
                    lot[0] -= n
                    left -= n
                    if lot[0] <= 1e-9:
                        lots.pop(0)
                held -= shares
                got = shares * net * fxd
                flows.append((dt.date.fromisoformat(day), got))
                spy_flows.append((day, -got))
            steps.append((day, held))
        if not steps:
            continue
        pos[s] = (Series([d for d, _n in steps], [n for _d, n in steps]), close, u, ccy)
        cost_open = sum(n * c * e for n, c, e in lots)
        for n, c, e in lots:
            r["price"] += n * (last / u - c) * fx
            r["fx"] += n * c * (fx - e)
        value = held * last / u * fx
        total = r["price"] + r["fx"] + r["div"]
        qr = Markets.quote_row(s, meta, (q or {}).get("c") or [])
        if q and held > 1e-9 and qr["pct"] is not None:
            tot["day"] += value - value / (1 + qr["pct"])
        for k, v in (("value", value), ("cost", cost_open), ("price", r["price"]), ("fx", r["fx"]), ("div", r["div"]), ("paid", r["paid"])):
            tot[k] += v
        avg = sum(n * c for n, c, _e in lots) / held * u if held > 1e-9 else None
        rows.append({"symbol": s, "name": qr["name"], "open": held > 1e-9, "shares_s": _shares(held) if held > 1e-9 else "sold",
                     "avg_s": Markets.fmt_num(avg) if avg else "–", "last_s": qr["last_s"], "age_s": qr["age_s"], "src_s": qr["src_s"], "src_long": qr["src_long"], "held": held, "old": qr["old"], "ccy": qr["ccy"],
                     "value": value, "value_s": Money.money(value, base), "pct_s": qr["pct_s"], "tone": qr["tone"], "pct": qr["pct"], "last": qr["last"],
                     "price_s": Money.money(r["price"], base, sign=True), "price_tone": _tone(r["price"]),
                     "div_s": Money.money(r["div"], base) if r["div"] else "–",
                     "fx_s": Money.money(r["fx"], base, sign=True) if ccy != base else "–", "fx_tone": _tone(r["fx"]) if ccy != base else "flat",
                     "total": total, "total_s": Money.money(total, base, sign=True), "total_tone": _tone(total),
                     "total_pct_s": Markets.fmt_pct(total / r["paid"], 1) if r["paid"] else "–"})
    if not rows:
        return C.fail(warnings[0] if warnings else "Nothing to add up yet.")
    if left_out:
        warnings.insert(0, "No prices or exchange rate for %s right now: left out of every total." % ", ".join(left_out))
    rows.sort(key=lambda x: (-x["open"], -x["value"], -x["total"]))
    for x in rows:
        w = x["value"] / tot["value"] if tot["value"] else 0
        x["weight"], x["weight_s"] = w, Markets.fmt_pct(w, 1, False) if x["open"] else ""
    total = tot["price"] + tot["fx"] + tot["div"]
    start = min(d for d, _x in flows)
    end = today if any(x["open"] for x in rows) else max(d for d, _x in flows)
    # a yearly rate only when the money was at work for a year: 3% in two months is not "19% per year"
    per_year = yearly(flows + [(today, tot["value"])]) if (end - start).days >= 365 else None
    curve = _curve(pos, spy_flows, rate, today, start.isoformat())
    spark_of = {s: quotes.get(s) for s in syms}
    relief = Markets.relief([(x, spark_of[x["symbol"]], x["value"]) for x in rows if x["open"]], "Bigger tile = more of your money in it",
                            lambda v: Money.money(v, base, 0))
    foreign = any(unit[s][0] != base for s in syms)
    head = {"value_s": Money.money(tot["value"], base), "total_s": Money.money(total, base, sign=True), "total_tone": _tone(total),
            "total_pct_s": Markets.fmt_pct(total / tot["paid"], 1) if tot["paid"] else "–",
            "paid_s": Money.money(tot["paid"], base), "day_s": Money.money(tot["day"], base, sign=True), "day_tone": _tone(tot["day"]),
            "price_s": Money.money(tot["price"], base, sign=True), "price_tone": _tone(tot["price"]),
            "div_s": Money.money(tot["div"], base, sign=True), "div_tone": _tone(tot["div"]),
            "fx_s": Money.money(tot["fx"], base, sign=True) if foreign else "none", "fx_tone": _tone(tot["fx"]) if foreign else "flat",
            "year_s": Markets.fmt_pct(per_year, 1) if per_year is not None else "", "spy_s": Money.money(curve["b"][-1], base) if curve["b"] else "", "since": start.isoformat()}
    parts = {"price": tot["price"], "div": tot["div"], "fx": tot["fx"]}
    top = max(abs(v) for v in parts.values()) or 1
    head["bars"] = {k: round(abs(v) / top * 100, 1) for k, v in parts.items()}
    return C.ok(base=base, rows=rows, head=head, warnings=warnings[:12], stale=stale, ages=Markets.ages([
        {"at": Clock.age((quotes.get(s) or hist[s])["meta"])["at"], "age_s": Clock.age((quotes.get(s) or hist[s])["meta"])["age_s"]} for s in syms]),
        relief=relief, curve_json=Feed.dumps(curve) if len(curve["d"]) > 2 else "",
        years=[{"k": y, "v": Money.money(v, base), "tone": ""} for y, v in sorted(by_year.items(), reverse=True)],
        weights=[[x["symbol"], round(x["weight"] * 100, 2)] for x in rows if x["open"] and x["weight"] >= 0.0001][:12])


def _tone(x):
    return "flat" if abs(x) < 0.005 else "up" if x > 0 else "down"


def _shares(n):
    return ("{:,.4f}".format(n)).rstrip("0").rstrip(".")


def _curve(pos, flows, rate, today, start):
    """Value and money put in, over time, plus the same cash in SPY on the same days (dividends reinvested) when there is data."""
    days = sorted({d for _p, close, _u, _c in pos.values() for d in close.d if d >= start})
    step = max(1, len(days) // 220)
    grid = days[::step] + ([days[-1]] if days and days[::step][-1] != days[-1] else [])
    flows = sorted(flows)
    spy, ok = Series([], []), False
    try:
        h, _f, _s = Feed.history("SPY", start)
        spy, ok = Series(h["d"], h["a"]), True
    except (Feed.FeedDown, Feed.NotFound):
        pass  # the comparison line is simply not drawn; the page shows no number for it
    out = {"d": grid, "v": [], "m": [], "b": []}
    i, paid, units = 0, 0.0, 0.0
    for d in grid:
        while i < len(flows) and flows[i][0] <= d:
            fd, cash = flows[i]
            paid += cash
            if ok:
                units += cash / (spy.at(fd) * rate("USD", fd))
                ok = units >= -1e-9
            i += 1
        v = 0.0
        for p, close, u, ccy in pos.values():
            if d >= p.d[0]:
                n = p.at(d)
                if n > 1e-9:
                    v += n * close.at(d) / u * rate(ccy, d)
        out["v"].append(round(v, 2))
        out["m"].append(round(paid, 2))
        if ok:
            out["b"].append(round(units * spy.at(d) * rate("USD", d), 2))
    if not ok or len(out["b"]) != len(grid):
        out["b"] = []
    return out


# ------------------------------------------------------------------------------------------------ callables
def _base(value):
    return value if value in Money.BASES else "USD"


@anvil.server.callable
def ledger_report(trades, base="USD"):
    """A guest's ledger: the trades come from their browser and are not stored."""
    if C.rate_limited("ledger", 40, 600):
        return C.fail(Markets.LIMIT)
    good, bad = clean_trades(trades, GUEST_TRADES, GUEST_SYMBOLS)
    if not good:
        return C.fail(bad[0] if bad else "Add a trade first.")
    r = report(good, _base(base))
    if r.get("ok"):
        r["warnings"] = bad + r["warnings"]
        r["trades"] = [_shown(t) for t in sorted(good, key=lambda t: t["date"], reverse=True)]
        r["csv"] = to_csv(good)
    return r


@anvil.server.callable
def ledger_example(base="USD"):
    """Five made-up trades at the real prices of those days, so a visitor sees a full page. Marked as an example."""
    if C.rate_limited("ledger", 40, 600):
        return C.fail(Markets.LIMIT)
    today = C.now().date()
    trades: list = [{"symbol": s, "side": side, "shares": n, "price": None, "fee": 0.0, "date": Clock.trading_day(today - dt.timedelta(days=ago)).isoformat()}
              for s, side, n, ago in EXAMPLE]
    r = report(trades, _base(base))
    if r.get("ok"):
        r["trades"] = [_shown(t) for t in sorted(trades, key=lambda t: t["date"], reverse=True)]
        r["csv"] = to_csv(trades)
    return r


@anvil.server.callable
def check_trades(rows):
    """Read typed trades without keeping them (guests; the browser stores the cleaned rows)."""
    good, bad = clean_trades(rows, GUEST_TRADES, GUEST_SYMBOLS)
    if not good:
        return C.fail(bad[0] if bad else "Add a trade first.")
    return C.ok(trades=good, problems=bad)


@anvil.server.callable
def read_trades_csv(text):
    """A pasted or uploaded CSV -> the trades in it, and what couldn't be read. Nothing is saved yet."""
    if C.rate_limited("csv", 20, 600):
        return C.fail(Markets.LIMIT)
    good, bad = parse_csv_text(text)
    if not good:
        return C.fail(bad[0] if bad else "No trades found.")
    return C.ok(trades=good, problems=bad[:8], more=max(0, len(bad) - 8))


def _shown(t):
    return dict(t, shares_s=_shares(t["shares"]), price_s="day's close" if t["price"] is None else Markets.fmt_num(t["price"]),
                fee_s=Markets.fmt_num(t["fee"]) if t["fee"] else "")


def _rows(me):
    return [dict({k: r[k] for k in ("symbol", "side", "shares", "price", "date")}, fee=r["fee"] or 0.0, id=r.get_id())
            for r in app_tables.trades.search(tables.order_by("date", ascending=False), owner=me)]


@anvil.server.callable(require_user=True)
def my_trades(symbol):
    """The member's own trades of one symbol, for the marks on its chart. No market data is asked for."""
    s = Feed.clean_symbol(symbol)
    return [_shown(t) for t in _rows(C.require_user()) if t["symbol"] == s] if s else []


@anvil.server.callable(require_user=True)
def my_ledger(base="USD"):
    """The member's ledger. trades always comes back, also when the feed is down (so nobody thinks theirs are gone)."""
    me = C.require_user()
    mine = _rows(me)
    shown = {"trades": [_shown(t) for t in mine], "csv": to_csv(mine)}
    if not mine:
        return C.ok(empty=True, **shown)
    if C.rate_limited("ledger", 60, 600):
        return dict(C.fail(Markets.LIMIT), **shown)
    return dict(report(mine, _base(base)), **shown)


@anvil.server.callable(require_user=True)
def add_trades(rows):
    """Save one or more trades. All or nothing: a list with a mistake in it saves nothing and says which line."""
    me = C.require_user()
    if C.rate_limited("add_trades", 60, 3600):
        return C.fail("That's a lot of saving in one hour. Please try again later.")
    good, bad = clean_trades(rows)
    if bad or not good:
        return C.fail(bad[0] if bad else "Add a trade first.")
    have = _rows(me)
    if len(have) + len(good) > MAX_TRADES:
        return C.fail("A ledger holds up to %d trades. You have %d." % (MAX_TRADES, len(have)))
    known = {t["symbol"] for t in have}
    new = {t["symbol"] for t in good} - known
    if len(known) + len(new) > MAX_SYMBOLS:
        return C.fail("A ledger holds up to %d different symbols. You have %d." % (MAX_SYMBOLS, len(known)))
    if len(new) == 1:  # one typed symbol: make sure it exists before keeping it (an import names unknown ones in the report)
        s = next(iter(new))
        try:
            Feed.history(s, min(t["date"] for t in good))
        except Feed.NotFound:
            return C.fail("No market has a symbol %s. Type FIND and a name to look it up." % s)
        except Feed.FeedDown:
            pass  # keep it: the report names symbols without prices
    for t in good:
        app_tables.trades.add_row(owner=me, symbol=t["symbol"], side=t["side"], shares=t["shares"], price=t["price"], fee=t["fee"],
                                  date=t["date"], created=C.now())
    return C.ok(added=len(good))


@anvil.server.callable(require_user=True)
def delete_trade(trade_id):
    me = C.require_user()
    r = C.row_by_id(app_tables.trades, trade_id)
    if r is None:
        return C.ok()
    if r["owner"] != me:
        return C.fail("You can only delete your own trades.")
    r.delete()
    return C.ok()
