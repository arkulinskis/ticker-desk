"""Results dates (EARN). The keyless Yahoo endpoints this app uses carry no results dates (tested 26 Dec 2026: a chart answer has dividends and
splits only, also when earnings are asked for), so a date is typed or confirmed by a person and always says by whom. Nothing is ever
guessed or filled in. What the app adds is the reaction: how the price moved over a results day that has passed, from real closes.

A date belongs to one member, or to a club room (club set). `timing`: "before" the market opens, "after" it closes, or "" when not known.
    before -> from the close of the day before to that day's close
    after  -> from that day's close to the next day's close
    ""     -> from the close of the day before to the close of the day after, which covers both"""
import bisect
import datetime as dt
from urllib.parse import urlsplit

import anvil
import anvil.server
import anvil.tables as tables
from anvil.tables import app_tables

from . import common as C
from . import Clock, Club, Feed, Markets, Since

TIMING = {"before": "before the market opens", "after": "after it closes", "": "time of day not known"}
MAX_DATES = 300


def reaction(sym, day, timing):
    """{"pct", "spy", "from", "to"} over the results, or None when the closes aren't there yet (or never were)."""
    try:
        h, _f, _s = Feed.history(sym, Since.add_days(day, -12))
        b, _f, _s = Feed.history(Since.BENCH, Since.add_days(day, -12))
    except (Feed.FeedDown, Feed.NotFound):
        return None
    today = Clock.today().isoformat()
    i = bisect.bisect_left(h["d"], day)  # the results day itself, or the first trading day after it
    a, z = {"before": (i - 1, i), "after": (i, i + 1)}.get(timing, (i - 1, i + 1))
    if i < len(h["d"]) and h["d"][i] != day and timing == "after":
        a, z = i - 1, i  # published after the close of a day without trading: the next session is the reaction
    if a < 0 or z >= len(h["d"]) or h["d"][z] >= today and not _day_over(h["meta"], h["d"][z]):
        return None
    d0, d1 = h["d"][a], h["d"][z]
    out = {"pct": h["a"][z] / h["a"][a] - 1, "from": d0, "to": d1, "spy": None}
    k0, k1 = bisect.bisect_right(b["d"], d0) - 1, bisect.bisect_right(b["d"], d1) - 1
    if k0 >= 0 and k1 > k0:
        out["spy"] = b["a"][k1] / b["a"][k0] - 1
    return out


def _day_over(meta, day):
    """Is the bar of `day` a finished session? (A running day has no close yet.) True once the last trade is half an hour old."""
    at = meta.get("regularMarketTime") or 0
    return Since.day_of(meta) == day and C.now().timestamp() - at > 1800


def _rows_out(rows, mine_test, names, everything=False):
    """Date rows -> what the page shows: upcoming ones first, each with the reaction to the latest earlier date of the same symbol."""
    today = Clock.today().isoformat()
    past: dict = {}
    for r in sorted(rows, key=lambda r: r["date"], reverse=True):
        if r["date"] <= today:
            past.setdefault(r["symbol"], []).append(r)
    seen: dict = {}

    def react(r):
        key = r.get_id()
        if key not in seen:
            x = reaction(r["symbol"], r["date"], r["timing"] or "")
            seen[key] = None if x is None else "%s from the close of %s to the close of %s%s" % (
                Markets.fmt_pct(x["pct"], 1), Clock.day(x["from"]), Clock.day(x["to"]), ", S&P 500 (SPY) %s" % Markets.fmt_pct(x["spy"], 1) if x["spy"] is not None else "")
        return seen[key]
    out = []
    for r in rows:
        ahead = r["date"] > today
        x = {"id": r.get_id(), "symbol": r["symbol"], "date": r["date"], "ahead": ahead, "timing": r["timing"] or "", "when_s": TIMING.get(r["timing"] or "", ""),
             "by": r["by_name"] or names(r), "confirmed_by": r["confirmed_by"] or "", "url": r["url"] or "", "created": C.iso(r["created"]), "mine": mine_test(r),
             "react": "", "tone": "flat", "past": ""}
        if not everything:
            ref = r if not ahead else (past.get(r["symbol"]) or [None])[0]
            if ref is None:
                x["react"] = "No earlier date typed yet. Add the last one to see how the price reacted."
            else:
                t = react(ref)
                x["past"] = ref["date"]
                x["react"] = t or ("The price history has no closes around that day yet." if ref["date"] >= Since.add_days(today, -4) else "No closes around that day right now.")
                if t:
                    x["tone"] = "up" if t.startswith("+") and not t.startswith("+0.0%") else "down" if t.startswith("-") else "flat"
        out.append(x)
    return sorted([x for x in out if x["ahead"]], key=lambda x: x["date"]) + sorted([x for x in out if not x["ahead"]], key=lambda x: x["date"], reverse=True)


def for_club(club, mine, everything=False):
    rows = list(app_tables.earnings_dates.search(club=club))
    return _rows_out(rows, lambda r: r["by"] == mine or mine["role"] == "lead", lambda r: "a former member", everything)[:120]


@anvil.server.callable(require_user=True)
def my_dates():
    """The member's own dates, those of their club rooms, and which symbols of their watchlist have no date ahead."""
    me = C.require_user()
    if C.rate_limited("dates", 40, 600):
        return C.fail(Markets.LIMIT)
    own = [r for r in app_tables.earnings_dates.search(owner=me) if r["club"] is None]
    out = [dict(x, room="", room_id="") for x in _rows_out(own, lambda r: True, lambda r: "you")]
    rooms = []
    for m in app_tables.club_members.search(tables.order_by("joined"), user=me):
        if m["left"] is None and m["club"] is not None:
            rooms.append({"id": m["club"].get_id(), "name": m["club"]["name"], "write": m["role"] != "alumni"})
            out += [dict(x, room=m["club"]["name"], room_id=m["club"].get_id()) for x in for_club(m["club"], m)]
    ahead = sorted([x for x in out if x["ahead"]], key=lambda x: x["date"])
    done = sorted([x for x in out if not x["ahead"]], key=lambda x: x["date"], reverse=True)
    known = {x["symbol"] for x in ahead}
    watched = [w["symbol"] for w in app_tables.watchlist.search(tables.order_by("position"), owner=me)]
    # funds, indices, currencies and coins publish no results: don't ask for a date
    lacking = [s for s in watched if s not in known and not s.startswith("^") and not s.endswith(("=X", "=F", "-USD")) and s not in FUNDS]
    return C.ok(ahead=ahead, done=done[:60], lacking=lacking[:20], rooms=rooms)


FUNDS = {"SPY", "QQQ", "IWM", "DIA", "VTI", "VXUS", "AGG", "TLT", "GLD", "SCHD", "IEF", "DBC", "VIG", "BND", "VOO", "IVV", "XLK", "XLC", "XLY", "XLF", "XLV", "XLI",
         "XLP", "XLE", "XLB", "XLU", "XLRE"}


def _clean_url(url):
    u = str(url or "").strip()
    if not u:
        return ""
    try:
        p = urlsplit(u)
    except ValueError:
        p = None
    if p is None or p.scheme != "https" or not p.hostname or "." not in p.hostname or p.username or len(u) > 600 or any(c.isspace() for c in u):
        raise Club.Refused("The link must start with https:// Copy it from the company's own page.")
    return u


@anvil.server.callable(require_user=True)
def date_add(symbol, day, timing, url="", club_id=None):
    def go():
        me = C.require_user()
        s = Feed.clean_symbol(symbol)
        if not s:
            raise Club.Refused("Which company? Type its symbol.")
        try:
            d = dt.date.fromisoformat(str(day or "")[:10])
        except ValueError:
            raise Club.Refused("Pick the day of the results.")
        if d > Clock.today() + dt.timedelta(days=400) or d < dt.date(1990, 1, 1):
            raise Club.Refused("That day is too far away.")
        if timing not in TIMING:
            raise Club.Refused("Pick when on the day the results come out.")
        link = _clean_url(url)
        club = mine = None
        if club_id:
            _me, club, mine = Club.enter(club_id, write=True)
        if C.rate_limited("date_add", 60, 3600):
            raise Club.Refused("That's a lot of dates in one hour. Please try again later.")
        rows = list(app_tables.earnings_dates.search(club=club)) if club else [r for r in app_tables.earnings_dates.search(owner=me) if r["club"] is None]
        if any(r["symbol"] == s and r["date"] == d.isoformat() for r in rows):
            raise Club.Refused("%s already has that date%s." % (s, " in the room: confirm it there" if club else ""))
        if len(rows) >= MAX_DATES:
            raise Club.Refused("Up to %d dates are kept. Delete old ones first." % MAX_DATES)
        try:
            Feed.history(s, Since.add_days(min(d, Clock.today()).isoformat(), -12))
        except Feed.NotFound:
            raise Club.Refused("No market has a symbol %s. Type FIND and a name to look it up." % s)
        except Feed.FeedDown:
            pass  # keep the date: the reaction shows up when the feed answers
        app_tables.earnings_dates.add_row(owner=None if club else me, club=club, by=mine, by_name=mine["name"] if mine else "", symbol=s, date=d.isoformat(),
                                          timing=timing, url=link, confirmed_by="", created=C.now())
        return C.ok()
    return Club._answer(go)


def _mine_or_club(date_id):
    me = C.require_user()
    r = C.row_by_id(app_tables.earnings_dates, date_id)
    if r is None:
        raise Club.Refused("That date was deleted meanwhile.")
    if r["club"] is None:
        if r["owner"] != me:
            raise Club.Refused("That date was deleted meanwhile.")
        return r, None
    _me, _club, mine = Club.enter(r["club"].get_id(), write=True)
    return r, mine


@anvil.server.callable(require_user=True)
def date_confirm(date_id):
    """"I checked this on the company's own page." In a room it must be somebody other than the person who typed it."""
    def go():
        r, mine = _mine_or_club(date_id)
        if mine is not None and r["by"] == mine:
            raise Club.Refused("You typed this date yourself. Somebody else in the room should check it.")
        n = C.now()
        r["confirmed_by"] = "%s on %d %s %d" % (mine["name"] if mine else "you", n.day, Markets.Clock.MONTHS[n.month - 1], n.year)
        return C.ok()
    return Club._answer(go)


@anvil.server.callable(require_user=True)
def date_delete(date_id):
    def go():
        r, mine = _mine_or_club(date_id)
        if mine is not None and r["by"] != mine and mine["role"] != "lead":
            raise Club.Refused("Only the person who typed it or a lead can delete a date.")
        r.delete()
        return C.ok()
    return Club._answer(go)


@anvil.server.callable(require_user=True)
def dates_calendar():
    """The dates ahead as a calendar file. The desk sends no reminders itself."""
    d = my_dates()
    if not d.get("ok"):
        return d
    if not d["ahead"]:
        return C.fail("No dates ahead yet. Add one first.")
    ev = [("e" + x["id"], x["date"], "%s results" % x["symbol"], "%s. Entered by %s%s.%s Check it with the company: dates move." % (
        x["when_s"][:1].upper() + x["when_s"][1:], x["by"] + (" in " + x["room"] if x["room"] else ""), ", confirmed by " + x["confirmed_by"] if x["confirmed_by"] else ", not confirmed",
        " Source: %s." % x["url"] if x["url"] else "")) for x in d["ahead"]]
    return anvil.BlobMedia("text/calendar", Since.ics(ev, "Results dates").encode("utf-8"), name="results-dates.ics")
