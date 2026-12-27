from anvil import *
import anvil.server

from ._anvil_designer import LevelDialogTemplate
from ... import state


class LevelDialog(LevelDialogTemplate):
    """Set, change or remove the price level of one watchlist symbol. Returns True when something was saved."""

    def __init__(self, item=None, **properties):
        super().__init__(**properties)
        self.it = item or {}
        level = self.it.get("level") or {}
        self.title_label.text = "Price level for %s" % self.it.get("symbol", "")
        state.heading(self.title_label, 2)
        self.now_label.text = "Now %s %s, price from %s. %s" % (self.it.get("last_s"), self.it.get("ccy") or "", self.it.get("age_s") or "an unknown time", self.it.get("src_long") or "")
        for box, name, key in ((self.above_box, "Tell me above", "above"), (self.below_box, "Tell me below", "below")):
            state.set_control_attr(box, "aria-label", name)
            state.set_control_attr(box, "inputmode", "decimal")
            box.text = "" if level.get(key) is None else "%.10g" % level[key]
        self.remove_button.visible = bool(level)

    @handle("", "show")
    def form_show(self, **event_args):
        state.focus(self.above_box)

    def _send(self, above, below):
        r = anvil.server.call("set_level", self.it["symbol"], above, below)
        if r.get("ok"):
            self.raise_event("x-close-alert", value=True)
        else:
            self.message.text, self.message.visible = r.get("error") or "That didn't work.", True

    @handle("above_box", "pressed_enter")
    @handle("below_box", "pressed_enter")
    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        if not (self.above_box.text or "").strip() and not (self.below_box.text or "").strip():
            self.message.text, self.message.visible = "Type a price in at least one of the two boxes.", True
            return
        self._send(self.above_box.text, self.below_box.text)

    @handle("remove_button", "click")
    def remove_button_click(self, **event_args):
        self._send(None, None)

    @handle("cancel_button", "click")
    def cancel_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)
