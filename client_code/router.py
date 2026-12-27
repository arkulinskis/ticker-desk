"""Page addresses: #name/arg1/arg2 -> a page Form (open_form), with sign-in rules.

Links in templates are plain <a href="#markets">; code calls router.go("chart", "NVDA").

    PAGES[name] = (who may open it, browser-tab title)   who: None = anyone, "guest" = signed out only, "user", "admin"
    NAV = the main menu (header + phone tab bar, everyone): (page, label, icon). At most 5.
New page: add it to PAGES, to _form() and (if it belongs in the menu) to NAV.
The terminal is open to visitors: only the watchlist (and saving things) needs an account.
"""
import anvil
import anvil.js
from anvil.js import window

from . import state

PAGES = {
    "landing": (None, "A market terminal in your browser"),
    "auth": ("guest", "Sign in"),
    "markets": (None, "World markets"),
    "chart": (None, "Chart"),
    "news": (None, "Headlines"),
    "backtest": (None, "Backtest"),
    "risk": (None, "Portfolio risk"),
    "holdings": (None, "Holdings"),
    "find": (None, "Find a symbol"),
    "help": (None, "Commands"),
    "drill": (None, "Command trainer"),
    "club": (None, "Club room"),
    "layout": (None, "Layouts"),
    "paper": ("user", "Practice trades"),
    "earnings": ("user", "Results dates"),
    "watch": ("user", "Watchlist"),
    "profile": ("user", "Your profile"),
    "admin": ("admin", "Admin"),
}
NAV = [("markets", "Markets", "globe"), ("chart", "Chart", "candles"), ("holdings", "Holdings", "layers"), ("backtest", "Backtest", "flask"), ("risk", "Risk", "gauge")]
APP_NAME = "Ticker Desk"
_r: dict = {"after": "", "listening": False, "page": None}


def _form(name):
    """The page's Form class (imported when first needed, so start-up stays quick)."""
    if name == "landing":
        from .Pages.Landing import Landing
        return Landing
    if name == "auth":
        from .Pages.Auth import Auth
        return Auth
    if name == "markets":
        from .Pages.Markets import Markets
        return Markets
    if name == "chart":
        from .Pages.Chart import Chart
        return Chart
    if name == "news":
        from .Pages.News import News
        return News
    if name == "backtest":
        from .Pages.Backtest import Backtest
        return Backtest
    if name == "risk":
        from .Pages.Risk import Risk
        return Risk
    if name == "holdings":
        from .Pages.Holdings import Holdings
        return Holdings
    if name == "find":
        from .Pages.Find import Find
        return Find
    if name == "help":
        from .Pages.Help import Help
        return Help
    if name == "drill":
        from .Pages.Drill import Drill
        return Drill
    if name == "club":
        from .Pages.Club import Club
        return Club
    if name == "layout":
        from .Pages.Layout import Layout
        return Layout
    if name == "paper":
        from .Pages.Paper import Paper
        return Paper
    if name == "earnings":
        from .Pages.Earnings import Earnings
        return Earnings
    if name == "watch":
        from .Pages.Watch import Watch
        return Watch
    if name == "profile":
        from .Pages.Profile import Profile
        return Profile
    from .Pages.Admin import Admin
    return Admin


def parse(hash_text):
    h = (hash_text or "").lstrip("#").lstrip("!").lstrip("/").split("?")[0]
    parts = [window.decodeURIComponent(p) for p in h.split("/") if p]
    return (parts[0] if parts else ""), parts[1:]


def href(name, *args):
    """'#name/arg1/arg2' with every part URL-encoded (symbols like ^GSPC and EURUSD=X)."""
    return "#" + "/".join([name] + [window.encodeURIComponent(str(a)).replace("%2C", ",") for a in args if a not in (None, "")])


def full_address(name, *args):
    """The whole address of a page, for copying: without ?utm... parts, so a shared link carries nothing else."""
    return window.location.origin + window.location.pathname + href(name, *args)


def home_page():
    return "markets" if state.me() else "landing"


def current():
    return _r["page"]


def show():
    """Open the page for the current address."""
    name, args = parse(window.location.hash)
    if name not in PAGES:
        name, args = home_page(), []
    who = PAGES[name][0]
    if who == "guest" and state.me():
        name, args = "markets", []
    elif who in ("user", "admin") and not state.me():
        _r["after"] = window.location.hash
        name, args = "auth", []
    elif who == "admin" and not state.is_admin():
        state.toast("That page is for admins only.", "error")
        name, args = "markets", []
    title = PAGES[name][1]
    if name in ("chart", "news", "backtest") and args:
        title = "%s %s" % (args[0].upper(), title)
    window.document.title = title + " · " + APP_NAME
    window.UI_READY = False
    _r["turn"] = turn = _r.get("turn", 0) + 1
    old = _r["page"]
    leave = getattr(old, "leave", None)
    if leave is not None:
        leave()  # pages with timers (the live board) stop them here
    page = _form(name)(args=args)
    if turn != _r["turn"]:  # a newer address was opened while this page waited for the server: that one stays
        leave = getattr(page, "leave", None)
        if leave is not None:
            leave()
        return
    _r["page"] = page
    anvil.open_form(page)
    shell = getattr(page, "layout", None)
    if shell is not None and hasattr(shell, "refresh"):
        shell.refresh(name, args)  # Anvil reuses the layout between pages: tell it who is signed in and which page is open
    window.scrollTo(0, 0)
    window.UI_READY = True  # tests and screenshots wait for this


def go(name, *args):
    """Go to a page. Same address again = reload the page."""
    target = href(name, *args)
    if window.location.hash == target:
        show()
    else:
        window.location.hash = target


def replace(name, *args):
    """Change the address without opening anything (a page that switches its own view)."""
    window.history.replaceState(None, "", href(name, *args))


def after_sign_in():
    """Where to go once someone signs in: the page they were heading for, or the markets."""
    target = _r["after"]
    _r["after"] = ""
    if target and target != window.location.hash:
        window.location.hash = target
    else:
        go("markets")


def remember_after(target):
    _r["after"] = target


def _on_hash(event):
    show()


def _on_link(event):
    """Anvil puts a <base href> in the page: a plain #link would reload the whole app when the address carries a
    query string (?utm_source=...). In-app links are handled here instead (Campfire's lesson)."""
    if event.defaultPrevented or event.button != 0 or event.metaKey or event.ctrlKey or event.shiftKey:
        return
    target = event.target
    a = target.closest("a[href^='#']") if getattr(target, "closest", None) else None
    if not a or a.getAttribute("target"):
        return
    event.preventDefault()
    h = a.getAttribute("href")
    if window.location.hash == h:
        show()
    else:
        window.location.hash = h


def start():
    if not _r["listening"]:
        window.addEventListener("hashchange", anvil.js.report_exceptions(_on_hash))
        window.document.addEventListener("click", anvil.js.report_exceptions(_on_link))
        _r["listening"] = True
    show()
