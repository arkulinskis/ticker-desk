"""The command line: what a typed command means, suggestions while typing, and the history (Up arrow).

    parse("NVDA")            -> ("chart", ["NVDA"])
    parse("nvda us equity gp go") -> ("chart", ["NVDA"])
    parse("NVDA N") / ("N NVDA") / ("CN NVDA") -> ("news", ["NVDA"])
    parse("BT TSLA")         -> ("backtest", ["TSLA"])
    parse("COMP NVDA AMD")   -> ("chart", ["NVDA", "1Y", "AMD"])     also "NVDA VS AMD"
    parse("WEI") / "TOP" / "FX" / "CMDTY" / "CRYPTO" / "RATES" -> ("markets", [section])
    parse("PORT") / "W" / "N" / "HELP" / "BT" -> their pages
    parse("FIND tesla") or any words that aren't a command -> ("find", ["tesla"])
    parse("NVDA W")          -> ("watch-add", ["NVDA"])  (the Shell adds it to the watchlist)
"""
import re

from . import state

SYMBOL = re.compile(r"^[A-Z0-9^][A-Z0-9^=.\-]{0,14}$")
NOISE = {"US", "EQUITY", "EQ", "INDEX", "CURNCY", "COMDTY", "GO", "<GO>"}
FUNCS = {"GP": "chart", "G": "chart", "CHART": "chart", "DES": "chart", "GIP": "chart", "N": "news", "CN": "news",
         "NEWS": "news", "BT": "backtest", "BACKTEST": "backtest", "W": "watch-add", "WATCH": "watch-add", "ADD": "watch-add"}
SECTIONS = {"WEI": "", "WORLD": "", "MARKETS": "", "MKT": "", "MKTS": "", "TOP": "movers", "MOV": "movers", "MOVERS": "movers",
            "MOST": "movers", "FX": "fx", "FXC": "fx", "WCR": "fx", "CMDTY": "cmdty", "GLCO": "cmdty", "CRYPTO": "crypto",
            "XBT": "crypto", "RATES": "rates", "GOVT": "rates", "BTMM": "rates", "SECF": "sectors", "SECTORS": "sectors"}
PAGES = {"HELP": "help", "H": "help", "?": "help", "N": "news", "NEWS": "news", "TOP N": "news", "W": "watch", "WATCH": "watch",
         "WL": "watch", "PORT": "risk", "RISK": "risk", "PRT": "risk", "BT": "backtest", "BACKTEST": "backtest", "FIND": "find",
         "PROFILE": "profile"}

# Commands and well-known symbols for the suggestions list: (code, what it does)
COMMANDS = [
    ("WEI", "World equity indices"), ("TOP", "Top movers among US large caps"), ("FX", "Currencies"),
    ("CMDTY", "Commodities"), ("RATES", "US Treasury yields"), ("CRYPTO", "Crypto"), ("SECF", "Sector heat map"),
    ("N", "Market headlines"), ("W", "Your watchlist"), ("PORT", "Portfolio risk"), ("BT", "Backtest a strategy"),
    ("HELP", "Every command"),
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
    words = [w for w in up.split(" ") if w not in NOISE]
    if not words:
        return None
    joined = " ".join(words)
    if joined in SECTIONS:
        return ("markets", [SECTIONS[joined]] if SECTIONS[joined] else [])
    if joined in PAGES:
        page = PAGES[joined]
        if page == "backtest":
            return ("backtest", [last_symbol()])
        return (page, [])
    if words[0] in ("COMP", "COMPARE", "HS") and len(words) == 3 and is_symbol(words[1]) and is_symbol(words[2]):
        return ("chart", [words[1], "1Y", words[2]])
    if len(words) == 3 and words[1] == "VS" and is_symbol(words[0]) and is_symbol(words[2]):
        return ("chart", [words[0], "1Y", words[2]])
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
    out = []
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
    if len(q) > 2:
        out.append({"code": "FIND", "label": 'Search every market for "%s"' % text.strip(), "run": "FIND " + text.strip()})
    return out[:limit + 1]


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
