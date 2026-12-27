"""The command line: what a typed command means, suggestions while typing, and the history (Up arrow).

    parse("NVDA")            -> ("chart", ["NVDA"])
    parse("nvda us equity gp go") -> ("chart", ["NVDA"])
    parse("NVDA N") / ("N NVDA") / ("CN NVDA") -> ("news", ["NVDA"])
    parse("BT TSLA")         -> ("backtest", ["TSLA"])
    parse("NVDA VS AMD VS INTC") -> ("chart", ["NVDA", "1Y", "AMD,INTC"])   also "COMP NVDA AMD INTC", up to six
    parse("HOLD") -> the holdings ledger · parse("NVDA NOTE") -> ("chart", ["NVDA"]) with the cursor in the notes
    parse("$W") / ("W US")   -> ("chart", ["W"])   a ticker that is spelled like a command
    parse("WEI") / "TOP" / "FX" / "CMDTY" / "CRYPTO" / "RATES" -> ("markets", [section])
    parse("PORT") / "W" / "N" / "HELP" / "BT" -> their pages
    parse("FIND tesla") or any words that aren't a command -> ("find", ["tesla"])
    parse("NVDA W")          -> ("watch-add", ["NVDA"])  (the Shell adds it to the watchlist)
    parse("NVDA SNAP") / ("NVDA FIL") -> ("snap" / "filings", ["NVDA"])  the chart page with that part open
    parse("CLUB") / "PAPER" / "EARN" / "LAY" / "DRILL" -> their pages
    parse("SAVE MORNING")    -> ("save-layout", ["MORNING"]); after that parse("MORNING") -> ("layout", ["MORNING"])
A saved layout's name wins over a ticker with the same letters ($BANK still opens the ticker); names that are commands or
well-known tickers are refused when saving (name_problem)."""
import re

from . import state

SYMBOL = re.compile(r"^[A-Z0-9^][A-Z0-9^=.\-]{0,14}$")
NOISE = {"US", "EQUITY", "EQ", "INDEX", "CURNCY", "COMDTY", "GO", "<GO>"}
FUNCS = {"GP": "chart", "G": "chart", "CHART": "chart", "DES": "chart", "GIP": "chart", "N": "news", "CN": "news",
         "NEWS": "news", "BT": "backtest", "BACKTEST": "backtest", "W": "watch-add", "WATCH": "watch-add", "ADD": "watch-add",
         "NOTE": "note", "NOTES": "note", "SNAP": "snap", "FIL": "filings", "CF": "filings", "EARN": "earnings", "ERN": "earnings"}
SECTIONS = {"MAP": "map", "WEI": "", "WORLD": "", "MARKETS": "", "MKT": "", "MKTS": "", "TOP": "movers", "MOV": "movers", "MOVERS": "movers",
            "MOST": "movers", "FX": "fx", "FXC": "fx", "WCR": "fx", "CMDTY": "cmdty", "GLCO": "cmdty", "CRYPTO": "crypto",
            "XBT": "crypto", "RATES": "rates", "GOVT": "rates", "BTMM": "rates", "SECF": "sectors", "SECTORS": "sectors"}
PAGES = {"HELP": "help", "H": "help", "?": "help", "N": "news", "NEWS": "news", "TOP N": "news", "W": "watch", "WATCH": "watch",
         "WL": "watch", "PORT": "risk", "RISK": "risk", "PRT": "risk", "BT": "backtest", "BACKTEST": "backtest", "FIND": "find",
         "PROFILE": "profile", "HOLD": "holdings", "HOLDINGS": "holdings", "PNL": "holdings", "LEDGER": "holdings",
         "CLUB": "club", "CLUBS": "club", "PAPER": "paper", "PRACTICE": "paper", "EARN": "earnings", "EARNINGS": "earnings", "ERN": "earnings",
         "LAY": "layout", "LAYOUT": "layout", "LAYOUTS": "layout", "DRILL": "drill", "TRAIN": "drill"}
COMPARE_MAX = 6

# Commands and well-known symbols for the suggestions list: (code, what it does)
COMMANDS = [
    ("WEI", "World equity indices"), ("TOP", "Top movers among US large caps"), ("FX", "Currencies"),
    ("CMDTY", "Commodities"), ("RATES", "US Treasury yields"), ("CRYPTO", "Crypto"), ("SECF", "Sector heat map"),
    ("N", "Market headlines"), ("W", "Your watchlist"), ("PORT", "Portfolio risk"), ("BT", "Backtest a strategy"),
    ("HELP", "Every command"), ("MAP", "The market as a 3D relief"),
    ("HOLD", "What your holdings really made"), ("CLUB", "Your investment club's room"), ("PAPER", "Practice trades with a reason"),
    ("EARN", "Results dates and how prices reacted"), ("LAY", "Your saved layouts"), ("DRILL", "Learn ten commands in two minutes"),
]
UNIVERSE = [
    ("AAPL", "Apple"), ("MSFT", "Microsoft"), ("NVDA", "NVIDIA"), ("AMZN", "Amazon"), ("GOOGL", "Alphabet"),
    ("META", "Meta Platforms"), ("TSLA", "Tesla"), ("BRK-B", "Berkshire Hathaway"), ("AVGO", "Broadcom"),
    ("JPM", "JPMorgan Chase"), ("LLY", "Eli Lilly"), ("V", "Visa"), ("XOM", "Exxon Mobil"), ("UNH", "UnitedHealth"),
    ("MA", "Mastercard"), ("COST", "Costco"), ("HD", "Home Depot"), ("PG", "Procter & Gamble"), ("JNJ", "Johnson & Johnson"),
    ("NFLX", "Netflix"), ("ABBV", "AbbVie"), ("WMT", "Walmart"), ("BAC", "Bank of America"), ("CRM", "Salesforce"),
    ("AMD", "AMD"), ("ORCL", "Oracle"), ("KO", "Coca-Cola"), ("PEP", "PepsiCo"), ("ADBE", "Adobe"), ("INTC", "Intel"),
    ("CSCO", "Cisco"), ("DIS", "Disney"), ("NKE", "Nike"), ("MCD", "McDonald's"), ("PFE", "Pfizer"), ("BA", "Boeing"),
    ("CAT", "Caterpillar"), ("GS", "Goldman Sachs"), ("UBER", "Uber"), ("PLTR", "Palantir"), ("SHOP", "Shopify"),
    ("TSM", "Taiwan Semiconductor"), ("ASML", "ASML"), ("SAP", "SAP"), ("NVO", "Novo Nordisk"), ("TM", "Toyota"),
    ("BABA", "Alibaba"), ("RY", "Royal Bank of Canada"), ("TD", "Toronto-Dominion Bank"),
    ("SPY", "S&P 500 ETF"), ("QQQ", "Nasdaq 100 ETF"), ("IWM", "Russell 2000 ETF"), ("DIA", "Dow ETF"),
    ("VTI", "Total US market ETF"), ("VXUS", "World ex-US ETF"), ("AGG", "US bond ETF"), ("TLT", "20+ year Treasury ETF"),
    ("GLD", "Gold ETF"), ("SCHD", "Dividend ETF"),
    ("^GSPC", "S&P 500 index"), ("^DJI", "Dow Jones index"), ("^IXIC", "Nasdaq Composite"), ("^RUT", "Russell 2000"),
    ("^VIX", "VIX volatility index"), ("^FTSE", "FTSE 100"), ("^GDAXI", "DAX"), ("^FCHI", "CAC 40"), ("^N225", "Nikkei 225"),
    ("^HSI", "Hang Seng"), ("^GSPTSE", "S&P/TSX"), ("^TNX", "US 10-year yield"),
    ("EURUSD=X", "Euro / US dollar"), ("GBPUSD=X", "Pound / US dollar"), ("USDJPY=X", "US dollar / yen"),
    ("USDCAD=X", "US dollar / Canadian dollar"), ("GC=F", "Gold futures"), ("CL=F", "WTI crude futures"),
    ("BTC-USD", "Bitcoin"), ("ETH-USD", "Ether"), ("SOL-USD", "Solana"),
]
_NAMES = {s: n for s, n in UNIVERSE}
# What a ticker can do, offered as soon as one is typed
ON_TICKER = [("", "Chart with studies and key numbers"), ("N", "Headlines about it"), ("VS SPY", "Compare with the S&P 500 (add more with VS)"),
             ("BT", "Backtest a trading rule on it"), ("W", "Add it to your watchlist"), ("NOTE", "Write a dated note on it"),
             ("FIL", "Official filings and pinned quotes"), ("SNAP", "Make a picture for a slide")]
TRY = [("NVDA", "A ticker opens its chart"), ("DRILL", "Learn ten commands in two minutes"), ("MAP", "Today's market as a 3D relief"), ("HOLD", "What your holdings really made"),
       ("AAPL VS MSFT VS GOOGL", "Up to six on one scale"), ("WEI", "World markets"), ("PORT", "Portfolio risk"),
       ("FIND costco", "Search by name"), ("HELP", "Every command")]


_layouts: list = []


def set_layouts(names):
    """The names of the member's saved layouts (the Shell loads them after sign-in)."""
    _layouts[:] = [str(n) for n in names or []]


def layouts():
    return list(_layouts)


def name_problem(name):
    """Why a layout can't have this name, or "" when it can."""
    if name in _layouts:
        return ""
    if not re.match(r"^[A-Z][A-Z0-9 ]{1,23}$", name):
        return "A layout's name has 2 to 24 letters or digits and starts with a letter, like MORNING."
    page, args = parse(name) or ("", [])
    if name in FUNCS or name.split(" ")[0] in ("SAVE", "OPEN", "FIND", "SEARCH", "VS") or page not in ("chart", "find") or (page == "chart" and (len(args) > 1 or args[0] in _NAMES)):
        return "%s already means something on the command line. Pick another name." % name
    return ""


def is_symbol(word):
    return bool(SYMBOL.match(word or ""))


def name_of(sym):
    return _NAMES.get(sym, "")


def parse(text):
    """A typed command -> (page, args), or None for an empty line."""
    raw = re.sub(r"\s+", " ", (text or "").strip())
    if not raw:
        return None
    up = raw.upper()
    if up.startswith(("FIND ", "SEARCH ", "? ")):
        return ("find", [raw.split(" ", 1)[1].strip()])
    if up == "SAVE" or up.startswith("SAVE "):
        return ("save-layout", [up[5:].strip()])
    if up in _layouts:
        return ("layout", [up])
    if up.startswith("OPEN ") and (up[5:] in _layouts or up.split(" ")[1] not in FUNCS and up.split(" ")[1] not in NOISE and up.split(" ")[1] != "VS"):
        return ("layout", [up[5:]])  # OPEN alone (and OPEN N, OPEN BT) is the ticker of Opendoor
    if up.startswith("$") and is_symbol(up[1:]):
        return ("chart", [up[1:]])
    words = [w for w in up.split(" ") if w not in NOISE]
    if not words:
        return None
    if len(words) == 1 and is_symbol(words[0]) and up.split(" ")[-1] in ("US", "EQUITY", "EQ"):
        return ("chart", [words[0]])  # "W US" is the company, "W" the watchlist
    joined = " ".join(words)
    if joined in SECTIONS:
        return ("markets", [SECTIONS[joined]] if SECTIONS[joined] else [])
    if joined in PAGES:
        page = PAGES[joined]
        if page == "backtest":
            return ("backtest", [last_symbol()])
        return (page, [])
    many = words[1:] if words[0] in ("COMP", "COMPARE", "HS") else words if "VS" in words[1:] else []
    many = [w for w in many if w != "VS"]
    if len(many) >= 2 and all(is_symbol(w) for w in many):
        return ("chart", [many[0], "1Y", ",".join(many[1:])])
    if len(words) == 2:
        a, b = words
        if b in FUNCS and is_symbol(a):
            return (FUNCS[b], [a])
        if a in FUNCS and is_symbol(b):
            return (FUNCS[a], [b])
    if len(words) == 1 and is_symbol(words[0]):
        return ("chart", [words[0]])
    return ("find", [raw])


def suggest(text, limit=7):
    """Matching commands and symbols for the list under the command line: [{code, label, run}]."""
    q = (text or "").strip().upper()
    if not q:
        return []
    head = q.split(" ")[0]
    mine = [{"code": n, "label": "Your saved layout", "run": n} for n in _layouts if n.startswith(q)][:3]
    known = head if head in _NAMES or (" " in text.strip() and is_symbol(head) and head not in FUNCS and head not in
                                       ("FIND", "SEARCH", "COMP", "COMPARE", "HS", "TOP")) else ""
    if known:  # a ticker is there: show what can be done with it (and the tickers it is the beginning of)
        rest = q[len(known):].strip()
        other = [] if rest else [{"code": c, "label": n, "run": c} for c, n in COMMANDS if c != q and c.startswith(q)] + [
            {"code": s, "label": n, "run": s} for s, n in UNIVERSE if s != q and s.startswith(q)]
        other = mine + other[:3]
        return [{"code": (known + " " + f).strip(), "label": label, "run": (known + " " + f).strip()}
                for f, label in ON_TICKER if f.startswith(rest)][:6 if other else 8] + other
    if head == "SAVE":
        return [{"code": "SAVE", "label": "Keep this screen as %s" % (q[5:].strip() or "a layout: add a name, like SAVE MORNING"), "run": text.strip()}]
    if head in ("FIND", "SEARCH") and " " in q:
        return [{"code": "FIND", "label": 'Search every market for "%s"' % text.strip().split(" ", 1)[1], "run": text.strip()}]
    out = list(mine)
    if q in PAGES or q in SECTIONS or q in FUNCS:
        if len(q) < 5 and q.isalpha():
            limit -= 1
    first = q.split(" ")[0]
    for code, label in COMMANDS:
        if code.startswith(first) and " " not in q:
            out.append({"code": code, "label": label, "run": code})
    for sym, name in UNIVERSE:
        if sym.startswith(first) or sym.lstrip("^").startswith(first) or (len(q) > 2 and q in name.upper()):
            out.append({"code": sym, "label": name, "run": sym})
        if len(out) >= limit:
            break
    if len(out) < limit and len(q) > 1 and " " not in q and is_symbol(q) and not any(o["code"] == q for o in out):
        out.insert(0, {"code": q, "label": "Open the chart", "run": q})
    if (q in PAGES or q in SECTIONS or q in FUNCS) and len(q) < 5 and q.isalpha():
        out.append({"code": "$" + q, "label": "The ticker spelled %s, not the command" % q, "run": "$" + q})
    if len(q) > 2:
        out.append({"code": "FIND", "label": 'Search every market for "%s"' % text.strip(), "run": "FIND " + text.strip()})
    return out[:limit + 1]


def starters():
    """What the list shows before anything is typed: the last commands, then a few worth trying."""
    seen = history()[:3]
    out = [{"code": h, "label": "You ran this before", "run": h} for h in seen]
    return out + [{"code": c, "label": label, "run": c} for c, label in TRY if c not in seen][:8 - len(out)]


# ---------------------------------------------------------------- history and the last symbol looked at
def history():
    h = state.load_json("cmd-history", [])
    return [str(x) for x in h] if isinstance(h, list) else []


def remember(text):
    h = [x for x in history() if x != text]
    state.save_json("cmd-history", ([text] + h)[:30])


def last_symbol():
    s = state.load_json("last-symbol", None)
    return s if isinstance(s, str) and s else "NVDA"


def set_last_symbol(sym):
    if sym:
        state.save_json("last-symbol", sym)
