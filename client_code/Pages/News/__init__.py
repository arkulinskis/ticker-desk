from anvil import *

from ._anvil_designer import NewsTemplate
from ... import router, state, terminal


class News(NewsTemplate):
    """#news[/SYMBOL] (N): headlines for one symbol, or market-wide ones."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.sym = args[0].upper() if args else ""
        state.heading(self.title, 1)
        state.live(self.status)
        state.set_control_attr(self.symbol_box, "aria-label", "Headlines for a symbol")
        state.set_control_attr(self.symbol_box, "autocapitalize", "characters")
        self.symbol_box.text = self.sym
        self.all_button.visible = bool(self.sym)
        self.title.text = ("Headlines: %s" % self.sym) if self.sym else "Market headlines"
        self._load()

    def panes(self):
        """This screen as a layout pane (SAVE name)."""
        return [{"k": "news", "s": self.sym}]

    def _load(self):
        d = state.call("get_news", self.sym or None)
        if not d:
            self.status.text = "Headlines couldn't load."
            self.news_panel.items = []
            self.note.text, self.note.visible = "Try again in a minute.", True
            return
        items = d.get("items") or []
        self.news_panel.items = items
        when = state.ago(d["fetched"]) if d.get("fetched") else ""
        self.status.text = "%s · updated %s%s" % (state.plural(len(items), "headline"), when or "just now",
                                                   " · older copy, the feeds are slow" if d.get("stale") else "")
        if self.sym:
            self.title.text = "Headlines: %s" % self.sym
            terminal.set_last_symbol(self.sym)
        self.note.visible = not items
        self.note.text = "No recent headlines%s." % ((" for " + self.sym) if self.sym else "")

    @handle("symbol_box", "pressed_enter")
    def symbol_box_pressed_enter(self, **event_args):
        self.go_button_click()

    @handle("go_button", "click")
    def go_button_click(self, **event_args):
        s = (self.symbol_box.text or "").strip().upper()
        if s and not terminal.is_symbol(s):
            state.toast("Type a symbol, like AAPL or BTC-USD.", "error")
            return
        router.go("news", s) if s else router.go("news")

    @handle("all_button", "click")
    def all_button_click(self, **event_args):
        router.go("news")
