from anvil import *

from ._anvil_designer import NoteLineTemplate
from ... import state


class NoteLine(NoteLineTemplate):
    """One dated note on a ticker: when, the price at that moment, and what was thought. Delete raises x-delete."""

    def __init__(self, **properties):
        super().__init__(**properties)
        it = self.item
        when = "%s %s" % (state.short_date(it["created"]), it["created"][:4])
        self.when.text = when + (", at " + it["price_s"] + (" (%s)" % it["src_s"] if it.get("src_s") else "") if it.get("price_s") else ", no price at that moment")
        state.set_control_attr(self.remove_button, "aria-label", "Delete the note of %s" % when)

    @handle("remove_button", "click")
    def remove_button_click(self, **event_args):
        self.parent.raise_event("x-delete", item=self.item)
