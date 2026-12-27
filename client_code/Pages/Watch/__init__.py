from anvil import *
import anvil.js
from anvil.js import window

from ._anvil_designer import WatchTemplate
from ... import state
from ...Dialogs.LevelDialog import LevelDialog


class Watch(WatchTemplate):
    """#watch (W): the member's watchlist as a 3D relief and a list with live quotes, price levels and notes. Levels are
    checked by the server every time the list loads; while the page is open it reloads every two minutes."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        state.live(self.status)
        state.set_control_attr(self.add_box, "aria-label", "Symbols to add")
        state.set_control_attr(self.add_box, "autocapitalize", "characters")
        self.starters = []
        self.rows_panel.add_event_handler("x-remove", self._remove)
        self.rows_panel.add_event_handler("x-level", self._level)
        self.relief_box.visible = self.empty.visible = False
        self._tick = anvil.js.report_exceptions(self._refresh_quietly)
        self._apply(state.call("get_watchlist"))
        self._timer = window.setInterval(self._tick, 120000)

    def panes(self):
        """This list as a layout pane (SAVE name): the symbols only, never notes or price levels."""
        syms = [r["symbol"] for r in self.rows_panel.items or []][:20]
        return [{"k": "list", "s": ",".join(syms)}] if syms else []

    def leave(self):
        if self._timer is not None:
            window.clearInterval(self._timer)
            self._timer = None

    def _refresh_quietly(self, *args):
        if window.document.hidden or window.document.querySelector(".anvil-modal.in") or not anvil.js.get_dom_node(self).isConnected:
            return
        d = state.call_quiet("get_watchlist")
        if d and d.get("ok"):
            self._apply(d)

    def _load(self):
        self._apply(state.call("get_watchlist"))

    def _apply(self, d):
        if not d:
            self.status.text = "Your watchlist couldn't load."
            return
        rows = d.get("rows") or []
        self.starters = d.get("starters") or []
        self.rows_panel.items = rows
        self.empty.visible = not rows
        self.relief_box.visible = len(rows) > 1 and bool(d.get("relief"))
        if self.relief_box.visible:
            self.relief.json = d["relief"]
        hits = ["%s %s" % (r["symbol"], r["level"]["text"][0].lower() + r["level"]["text"][1:]) for r in rows
                if r.get("level") and r["level"]["hit"]]
        self.hits.text = "Price level reached: " + "; ".join(hits) + "."
        self.hits.visible = bool(hits)
        n = len(d.get("symbols") or [])
        when = state.ago(d["fetched"]) if d.get("fetched") else ""
        self.status.text = state.plural(n, "symbol") + ((" · " + d["ages"]) if d.get("ages") else "") + (
            (" · asked Yahoo " + when) if when else "") + (
            " · some quotes are older copies" if d.get("stale") else "")

    def _add(self, symbols):
        r = state.call("add_watch", symbols)
        if r:
            added = r.get("added") or []
            state.toast(("Added " + ", ".join(added)) if added else "Already on your watchlist", "ok")
            self.add_box.text = ""
            self._load()

    def _level(self, item, **event_args):
        if alert(LevelDialog(item=item), buttons=[], role="app-dialog"):
            state.toast("Price level saved", "ok")
            self._load()

    def _remove(self, symbol, **event_args):
        if state.call("remove_watch", symbol):
            state.toast("Removed %s" % symbol, "ok")
            self._load()
            state.focus(self.add_box)

    @handle("add_box", "pressed_enter")
    def add_box_pressed_enter(self, **event_args):
        self.add_button_click()

    @handle("add_button", "click")
    def add_button_click(self, **event_args):
        words = [w.strip().upper() for w in (self.add_box.text or "").replace(",", " ").split() if w.strip()]
        if not words:
            state.toast("Type one or more symbols, like AAPL MSFT.", "error")
            return
        self._add(words[0] if len(words) == 1 else words[:20])

    @handle("starters_button", "click")
    def starters_button_click(self, **event_args):
        self._add(self.starters or ["SPY", "AAPL", "MSFT", "NVDA", "BTC-USD"])

    @handle("refresh_button", "click")
    def refresh_button_click(self, **event_args):
        self._load()
