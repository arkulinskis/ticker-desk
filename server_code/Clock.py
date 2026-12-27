"""When New York trades (NYSE holidays and early closes, worked out from the rules, no list to keep up to date), and how
old a price is. A quote's age is the time of the PRICE (Yahoo's regularMarketTime), never the time the desk asked for it."""
import datetime as dt

from . import common as C

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _nth(y, m, weekday, n):
    d = dt.date(y, m, 1)
    return d + dt.timedelta(days=(weekday - d.weekday()) % 7 + 7 * (n - 1))


def _easter(y):
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month, day = divmod(h + m - 7 * n + 114, 31)
    return dt.date(y, month, day + 1)


def holidays(y):
    """{date: name} of the days the NYSE stays shut in year y."""
    out = {}

    def fixed(m, d, name, saturday_moves=True):
        day = dt.date(y, m, d)
        if day.weekday() == 5:
            if not saturday_moves:
                return
            day -= dt.timedelta(days=1)
        elif day.weekday() == 6:
            day += dt.timedelta(days=1)
        out[day] = name
    fixed(1, 1, "New Year's Day", saturday_moves=False)  # a Saturday New Year's Day isn't made up on the Friday
    out[_nth(y, 1, 0, 3)] = "Martin Luther King Jr. Day"
    out[_nth(y, 2, 0, 3)] = "Presidents' Day"
    out[_easter(y) - dt.timedelta(days=2)] = "Good Friday"
    last = dt.date(y, 5, 31)
    out[last - dt.timedelta(days=last.weekday())] = "Memorial Day"
    fixed(6, 19, "Juneteenth")
    fixed(7, 4, "Independence Day")
    out[_nth(y, 9, 0, 1)] = "Labor Day"
    out[_nth(y, 11, 3, 4)] = "Thanksgiving"
    fixed(12, 25, "Christmas Day")
    return out


def trading_day(day):
    """The day itself, or the last New York trading day before it."""
    while day.weekday() > 4 or day in holidays(day.year):
        day -= dt.timedelta(days=1)
    return day


def early_close(day):
    """True on the short days (New York closes at 13:00): the day after Thanksgiving, 24 December, 3 July."""
    if day.weekday() > 4 or day in holidays(day.year):
        return False
    return (day.month, day.day) in ((12, 24), (7, 3)) or day == _nth(day.year, 11, 3, 4) + dt.timedelta(days=1)


def ny_now(now=None):
    now = now or C.now()
    y = (now - dt.timedelta(hours=5)).year
    start = dt.datetime.combine(_nth(y, 3, 6, 2), dt.time(7), dt.timezone.utc)   # second Sunday of March, 2:00 EST
    end = dt.datetime.combine(_nth(y, 11, 6, 1), dt.time(6), dt.timezone.utc)    # first Sunday of November, 2:00 EDT
    return now - dt.timedelta(hours=4 if start <= now < end else 5)


def today():
    """The desk's calendar day: New York's, the one its clock shows (the server's own day is already tomorrow there in the evening)."""
    return ny_now().date()


def day(iso):
    """'2026-11-17' -> '17 Nov 2026'."""
    y, m, d = iso[:10].split("-")
    return "%d %s %s" % (int(d), MONTHS[int(m) - 1], y)


def status(now=None):
    """{"open", "label", "ny_time", "why"} for the New York Stock Exchange's regular session."""
    ny = ny_now(now)
    day, mins = ny.date(), ny.hour * 60 + ny.minute
    holiday = holidays(day.year).get(day)
    shut = 780 if early_close(day) else 960
    is_open = day.weekday() < 5 and not holiday and 570 <= mins < shut
    why = holiday or ("weekend" if day.weekday() > 4 else "closes 13:00 today" if is_open and shut == 780 else "")
    label = ("NYSE open" if is_open else "NYSE closed") + (", " + why if why else "")
    return {"open": is_open, "label": label, "ny_time": ny.strftime("%H:%M"), "why": why}


def day_words(times, now=None):
    """"today" when the newest of these New York trades is from today, else "on 24 Dec": so a holiday never says today."""
    times = [int(t) for t in times if t]
    if not times:
        return "at the last prices"
    now = now or C.now()
    d = ny_now(dt.datetime.fromtimestamp(max(times), dt.timezone.utc)).date()
    return "today" if d == ny_now(now).date() else "on %d %s" % (d.day, MONTHS[d.month - 1])


def age(meta, now=None):
    """How old a quote is: {"at": epoch, "age_s": "12 min ago" or "24 Dec, 16:00" (exchange time), "old": over 5 days}."""
    t = meta.get("regularMarketTime")
    if not t:
        return {"at": None, "age_s": "time unknown", "old": False}
    now = now or C.now()
    secs = now.timestamp() - int(t)
    if secs < 90:
        s = "just now"
    elif secs < 5400:
        s = "%d min ago" % round(secs / 60)
    else:
        d = dt.datetime.fromtimestamp(int(t) + int(meta.get("gmtoffset") or 0), dt.timezone.utc)
        s = "%d %s%s, %s" % (d.day, MONTHS[d.month - 1], "" if d.year == now.year else " %d" % d.year, d.strftime("%H:%M"))
    return {"at": int(t), "age_s": s, "old": secs > 5 * 86400}


# ------------------------------------------------------------------------------------------------ where a price comes from, how late it is
# Yahoo's own table "Exchanges and data providers on Yahoo Finance" (https://help.yahoo.com/kb/SLN2310.html, read 26 Dec 2026):
# minutes of delay, 0 = "Real-time". A market that isn't in Yahoo's table (NYSE and NYSE Arca shares, for example) is
# "not stated" here, never a guess.
DELAY_READ = "2026-12-26"
BY_EXCHANGE = {"NMS": 0, "NGM": 0, "NCM": 0, "NIM": 0, "SNP": 0, "DJI": 0, "CCY": 0, "CCC": 0, "TOR": 0, "VAN": 0, "NSI": 0, "CXI": 15, "CGI": 15,
               "FGI": 15, "PNK": 15, "OQB": 15, "OQX": 15, "OEM": 15, "CME": 10, "CBT": 10, "CMX": 30, "NYM": 30, "NYB": 30, "OSA": 30,
               "HKG": 15, "ASX": 20, "SAO": 15, "GER": 15, "PAR": 15, "MCE": 15, "EBS": 30, "BSE": 15, "KSC": 20, "SHH": 30, "SHZ": 30,
               "LSE": 20, "JPX": 20, "AMS": 15, "MIL": 20}
BY_SUFFIX = {"BA": 30, "VI": 15, "AX": 20, "XA": 0, "BR": 15, "SA": 15, "CN": 0, "NE": 0, "TO": 0, "V": 0, "SN": 15, "SS": 30, "SZ": 30, "CL": 20,
             "PR": 20, "CO": 0, "CA": 20, "TL": 0, "XD": 0, "NX": 15, "HE": 0, "PA": 15, "BE": 15, "BM": 15, "DU": 15, "F": 15, "HM": 15,
             "HA": 15, "MU": 15, "SG": 15, "DE": 15, "AT": 15, "HK": 15, "BD": 15, "IC": 0, "BO": 15, "NS": 0, "JK": 10, "IR": 15, "TA": 20,
             "TI": 20, "MI": 20, "T": 20, "KW": 15, "RG": 0, "VS": 0, "KL": 15, "MX": 20, "AS": 15, "NZ": 20, "OL": 15, "PS": 15, "WA": 15,
             "LS": 15, "QA": 15, "RO": 15, "SI": 20, "JO": 15, "KS": 20, "KQ": 20, "MC": 15, "SAU": 15, "ST": 0, "SW": 30, "TWO": 20,
             "TW": 20, "BK": 15, "IS": 15, "AE": 15, "AQ": 15, "XC": 0, "L": 20, "IL": 20, "CR": 15, "VN": 15}


def delay(meta, sym=None):
    """{"delay": minutes, 0 or None, "src_s": "Yahoo, 20 min", "src_long": a sentence} for a quote's meta: its source and the delay
    Yahoo states for that exchange."""
    s = str(sym or meta.get("symbol") or "")
    mins = BY_EXCHANGE.get(str(meta.get("exchangeName") or ""))
    if "." in s and not s.startswith("^") and s.rsplit(".", 1)[1] in BY_SUFFIX:
        mins = BY_SUFFIX[s.rsplit(".", 1)[1]]
    where = str(meta.get("fullExchangeName") or meta.get("exchangeName") or "this market")
    if mins is None:
        return {"delay": None, "src_s": "Yahoo, delay unknown", "src_long": "Source: Yahoo Finance. Delay unknown: Yahoo's table of exchanges doesn't state one for %s." % where}
    if mins == 0:
        return {"delay": 0, "src_s": "Yahoo, real-time", "src_long": "Source: Yahoo Finance, which states real-time for %s. This desk keeps an answer for up to a minute." % where}
    return {"delay": mins, "src_s": "Yahoo, %d min" % mins, "src_long": "Source: Yahoo Finance, which states a delay of %d minutes for %s." % (mins, where)}


def stamp(meta, sym=None):
    """'24 Dec, 13:00, Yahoo, 20 min': time, source and delay in one line, for cards, exports and lists without room for more."""
    return "%s, %s" % (age(meta)["age_s"], delay(meta, sym)["src_s"])
