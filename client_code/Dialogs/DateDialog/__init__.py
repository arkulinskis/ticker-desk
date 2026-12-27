from anvil import *
import anvil.js
import anvil.server
from anvil.js import window

from ._anvil_designer import DateDialogTemplate
from ... import state
from ..FilingDialog import register_for


class DateDialog(DateDialogTemplate):
    """Type a results date with where it was found. rooms = club rooms it can go to ([] = the member's own list only);
    club_id fixes the room. Returns True when saved."""

    def __init__(self, symbol="", rooms=(), club_id=None, **properties):
        super().__init__(**properties)
        state.heading(self.title_label, 2)
        self.club_id = club_id
        self.symbol_box.text = symbol
        self.when_drop.items = [("Not known", ""), ("Before the market opens", "before"), ("After it closes", "after")]
        self.when_drop.selected_value = ""
        self.room_drop.items = [("Only me", "")] + [(r["name"], r["id"]) for r in rooms if r["write"]]
        self.room_drop.selected_value = ""
        self.room_box.visible = club_id is None and len(self.room_drop.items) > 1
        for box, name in ((self.symbol_box, "Symbol"), (self.when_drop, "Time of day"), (self.url_box, "Link where the date stands"), (self.room_drop, "For")):
            state.set_control_attr(box, "aria-label", name)
        state.set_control_attr(self.symbol_box, "autocapitalize", "characters")
        self.symbol_box_lost_focus()

    @handle("", "show")
    def form_show(self, **event_args):
        if self.symbol_box.text:
            getattr(anvil.js.get_dom_node(self.date_in), "focus")()
        else:
            state.focus(self.symbol_box)

    @handle("symbol_box", "lost_focus")
    def symbol_box_lost_focus(self, **event_args):
        """Two places to look, opened by the member's own browser."""
        s = (self.symbol_box.text or "").strip().upper()
        reg = register_for(s, "8-K") if s else None
        self.look.visible = bool(s)
        if s:
            state.set_attr(self.yahoo_link, "href", "https://finance.yahoo.com/quote/" + window.encodeURIComponent(s))
            self.reg_part.visible = bool(reg)
            if reg:
                state.set_attr(self.reg_link, "href", reg[0])
                state.set_text(self.reg_link, reg[1])

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        day = getattr(anvil.js.get_dom_node(self.date_in), "value")
        r = anvil.server.call("date_add", self.symbol_box.text, day, self.when_drop.selected_value or "", self.url_box.text or "", self.club_id or self.room_drop.selected_value or None)
        if r.get("ok"):
            self.raise_event("x-close-alert", value=True)
        else:
            self.message.text, self.message.visible = r.get("error") or "That didn't work.", True

    @handle("cancel_button", "click")
    def cancel_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)
