from anvil import *

from ._anvil_designer import WatchTemplate
from ... import state


class Watch(WatchTemplate):
    """#watch (W): the member's watchlist with live quotes. Add several symbols at once; Remove on each row."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        state.live(self.status)
        state.set_control_attr(self.add_box, "aria-label", "Symbols to add")
        state.set_control_attr(self.add_box, "autocapitalize", "characters")
        self.starters = []
        self.rows_panel.add_event_handler("x-remove", self._remove)
        self._load()

    def _load(self):
        d = state.call("get_watchlist")
        if not d:
            self.status.text = "Your watchlist couldn't load."
            return
        rows = d.get("rows") or []
        for r in rows:
            r["removable"] = True
        self.starters = d.get("starters") or []
        self.rows_panel.items = rows
        self.empty.visible = not rows
        n = len(d.get("symbols") or [])
        when = state.ago(d["fetched"]) if d.get("fetched") else ""
        self.status.text = state.plural(n, "symbol") + ((" · quotes " + when) if when else "") + (
            " · some quotes are older copies" if d.get("stale") else "")

    def _add(self, symbols):
        r = state.call("add_watch", symbols)
        if r:
            added = r.get("added") or []
            state.toast(("Added " + ", ".join(added)) if added else "Already on your watchlist", "ok")
            self.add_box.text = ""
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
