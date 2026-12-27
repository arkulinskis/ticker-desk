from anvil import *
import anvil.js
from anvil.js import window

from ._anvil_designer import MarketsTemplate
from ... import state

SECTIONS = {"map": "mk-map", "movers": "mk-movers", "sectors": "mk-sectors", "news": "mk-news", "watch": "mk-watch",
            "fx": "mk-fx", "cmdty": "mk-cmdty", "crypto": "mk-crypto", "rates": "mk-rates", "asia": "mk-asia", "europe": "mk-europe"}


class Markets(MarketsTemplate):
    """#markets[/section] (WEI, TOP, FX, CMDTY, CRYPTO, RATES, SECF): the world board. One server call for the board
    (batched quotes, cached a minute on the server); the watchlist and headlines follow quietly. While the page is open
    the board refreshes every minute; router.show() calls leave() to stop that."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.section = args[0] if args else ""
        self._timer = None
        self._tick = anvil.js.report_exceptions(self._refresh_quietly)
        self._later = anvil.js.report_exceptions(self._load_side)
        self.watch_empty.visible = False
        state.live(self.status)
        self._apply(state.call("get_markets"), first=True)
        window.setTimeout(self._later, 60)
        self._timer = window.setInterval(self._tick, 60000)

    def panes(self):
        """This screen as a layout pane (SAVE name)."""
        return [{"k": "board", "s": self.section if self.section in ("fx", "cmdty", "crypto", "rates", "asia", "europe") else "americas"}]

    def leave(self):
        if self._timer is not None:
            window.clearInterval(self._timer)
            self._timer = None

    def _apply(self, d, first=False):
        if not d:
            self.error.text = "The board couldn't load. Try Refresh in a minute."
            self.error.visible = first
            self.status.text = "No data"
            return
        self.error.visible = False
        self.groups_panel.items = d["groups"]
        self.sectors_panel.items = d["sectors"]
        src = sorted({r.get("src_long") or "" for r in d["sectors"]} - {""})
        self.sectors_src.text = "Sector funds. " + " ".join(src) if src else ""
        self.gainers_panel.items = d["gainers"]
        self.losers_panel.items = d["losers"]
        day = d["day"]
        state.set_text(self.map_title, "40 large US companies " + day)
        state.set_text(self.sectors_title, "Sectors " + day)
        state.set_text(self.movers_title, "Top movers " + day)
        state.set_text(self.up_title, "Up the most" if d["gainers"] else "None of the 40 rose")
        state.set_text(self.down_title, "Down the most" if d["losers"] else "None of the 40 fell")
        st = d["status"]
        self.session.text = st["label"]
        self.session.role = ["td-chip", "td-open"] if st["open"] else ["td-chip"]
        when = state.ago(d["fetched"]) if d.get("fetched") else ""
        self.status.text = "%s · asked Yahoo %s · refreshes every minute" % (d.get("ages") or "Price times unknown", when or "just now")
        self.relief.json = d.get("relief") or ""
        notes = []
        if d.get("stale"):
            notes.append("Yahoo is limiting requests right now: these are the last copies the desk has. It asks again in about %d seconds."
                         % d["paused"] if d.get("paused") else "The feed is slow to answer: some prices are older copies. Each row shows its own time.")
        if d.get("partial"):
            notes.append("Some quotes are missing right now.")
        self.note.text = " ".join(notes)
        self.note.visible = bool(notes)
        if first and self.section in SECTIONS:
            el = window.document.getElementById(SECTIONS[self.section])
            if el:
                el.classList.add("td-flash")
                el.scrollIntoView({"block": "start"})

    def _load_side(self, *args):
        me = state.me()
        if me:
            w = state.call_quiet("get_watchlist")
            rows = (w or {}).get("rows") or []
            self.watch_panel.items = rows[:8]
            self.watch_empty.visible = not rows
            self.watch_guest.visible = False
            self.watch_none.visible = not rows
        else:
            self.watch_panel.items = []
            self.watch_empty.visible = True
            self.watch_guest.visible = True
            self.watch_none.visible = False
        n = state.call_quiet("get_news", None)
        items = (n or {}).get("items") or []
        self.news_panel.items = items[:6]
        self.news_note.text = "" if items else "Headlines aren't available right now."
        self.news_note.visible = not items

    def _refresh_quietly(self, *args):
        if window.document.hidden or not anvil.js.get_dom_node(self).isConnected:
            return
        d = state.call_quiet("get_markets")
        if d and d.get("ok"):
            self._apply(d)

    @handle("refresh_button", "click")
    def refresh_button_click(self, **event_args):
        self._apply(state.call("get_markets"))
        self._load_side()
        state.toast("Board refreshed", "ok")
