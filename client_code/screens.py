"""Layout panes on the client: their words, their page addresses, and the text form that travels in a shared link.
A pane is {"k": chart | vs | news | list | board, "s": symbols or board, "r": range, "o": studies} (server: ScreenSets.py). The shared text
holds exactly these fields, so a link can't carry holdings, notes or anything else of the member."""
from . import terminal

BOARDS = {"americas": "Americas", "europe": "Europe", "asia": "Asia-Pacific", "rates": "US Treasury yields", "fx": "Currencies", "cmdty": "Commodities", "crypto": "Crypto"}
EXAMPLES = [
    {"name": "MORNING", "panes": [{"k": "chart", "s": "SPY", "r": "1D", "o": "line"}, {"k": "board", "s": "asia"}, {"k": "board", "s": "fx"}, {"k": "news", "s": ""}]},
    {"name": "BANKS", "panes": [{"k": "vs", "s": "JPM,BAC,GS", "r": "1Y"}, {"k": "board", "s": "rates"}, {"k": "list", "s": "JPM,BAC,GS,RY,TD"}, {"k": "news", "s": "JPM"}]},
]


def words(p):
    k, s = p["k"], p.get("s") or ""
    if k == "chart":
        return "%s, %s" % (s, p.get("r") or "1Y")
    if k == "vs":
        return "%s, %s" % (" vs ".join(s.split(",")), p.get("r") or "1Y")
    if k == "news":
        return "%s headlines" % s if s else "Market headlines"
    if k == "board":
        return BOARDS.get(s, "Markets")
    syms = s.split(",")
    return "Quotes: %s%s" % (", ".join(syms[:4]), " and %d more" % (len(syms) - 4) if len(syms) > 4 else "")


def address(p):
    """The page a pane's title leads to, as router.href() parts."""
    k, s = p["k"], p.get("s") or ""
    if k == "chart":
        return ["chart", s, p.get("r")]
    if k == "vs":
        first, rest = s.split(",", 1)
        return ["chart", first, p.get("r"), rest]
    if k == "news":
        return ["news", s]
    if k == "board":
        return ["markets"] + ([] if s == "americas" else [s])
    return ["chart", s.split(",")[0]]


def pack(panes):
    return ";".join(["~".join([p["k"], p.get("s") or "", p.get("r") or "", p.get("o") or ""]).rstrip("~") for p in panes])


def unpack(text):
    out = []
    for part in (text or "").split(";")[:12]:
        x = (part.split("~") + ["", "", ""])[:4]
        if x[0]:
            out.append({"k": x[0], "s": x[1], "r": x[2], "o": x[3]})
    return out


def from_command(text):
    """What somebody typed to add a screen (NVDA, NVDA VS AMD, FX, NVDA N, or several tickers) -> a pane, or None."""
    up = " ".join((text or "").upper().replace(",", " ").split())
    if not up:
        return None
    cmd = terminal.parse(up)
    page, args = cmd or ("", [])
    if page == "chart":
        if len(args) > 2:
            return {"k": "vs", "s": ",".join([args[0]] + args[2].split(",")), "r": args[1]}
        return {"k": "chart", "s": args[0], "r": "1Y", "o": "candle,sma50,vol"}
    if page == "news":
        return {"k": "news", "s": args[0] if args else ""}
    if page == "markets":
        sec = args[0] if args else "americas"
        return {"k": "board", "s": sec} if sec in BOARDS else None
    syms = up.split(" ")
    if len(syms) > 1 and all(terminal.is_symbol(s) for s in syms):
        return {"k": "list", "s": ",".join(syms[:20])}
    return None
