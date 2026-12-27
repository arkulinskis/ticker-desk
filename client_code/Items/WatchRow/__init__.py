from anvil import *

from ._anvil_designer import WatchRowTemplate
from ... import router, state


class WatchRow(WatchRowTemplate):
    """A watchlist line: the quote (like QuoteRow) plus its price level and its notes. item = a quote dict with "level"
    (Desk.level_state) and "notes" (how many). Raises x-remove, x-level and x-note on the RepeatingPanel."""

    def __init__(self, **properties):
        super().__init__(**properties)
        it = self.item
        sym, t = it["symbol"], "t-" + (it.get("tone") or "flat")
        age = it.get("age_s") or ""
        self.age.text = age
        self.age.role = ["qr-age", "qr-old"] if it.get("old") else ["qr-age"]
        state.set_attr(self.age, "title", "The time of this price")
        state.set_attr(self.link, "href", router.href("chart", sym))
        src = it.get("src_long") or ""
        state.set_attr(self.src, "title", src)
        state.set_attr(self.link, "aria-label", "%s, %s, %s, %s%s%s" % (sym, it["name"], it["last_s"], it["pct_s"],
                                                                        ", price from " + age if age else "", ". " + src if src else ""))
        self.pct.role = ["qr-num", "qr-pct", t]
        self.chg.role = ["qr-num", "qr-chg", t]
        self.spark.data = {"y": it.get("spark") or [], "tone": it.get("tone")}
        self.remove_button.tooltip = "Remove %s" % sym
        level = it.get("level")
        if level:
            self.level_button.text = level["text"]
            if level["hit"]:
                self.level_button.role = ["wr-tool", "wr-hit", "ic-bell"]
        n = it.get("notes") or 0
        if n:
            self.note_button.text = state.plural(n, "note")
        state.set_control_attr(self.level_button, "aria-label", "%s: %s" % (sym, self.level_button.text))
        state.set_control_attr(self.note_button, "aria-label", "%s: %s" % (sym, self.note_button.text))

    @handle("remove_button", "click")
    def remove_button_click(self, **event_args):
        self.parent.raise_event("x-remove", symbol=self.item["symbol"])

    @handle("level_button", "click")
    def level_button_click(self, **event_args):
        self.parent.raise_event("x-level", item=self.item)

    @handle("note_button", "click")
    def note_button_click(self, **event_args):
        state.store_set("open-notes", self.item["symbol"])
        router.go("chart", self.item["symbol"])
