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
