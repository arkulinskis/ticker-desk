from anvil import *

from ._anvil_designer import QuoteLineTemplate
from ... import state


class QuoteLine(QuoteLineTemplate):
    """A quote pinned from an official filing. item = Filings row. Raises x-delete."""

    def __init__(self, **properties):
        super().__init__(**properties)
        it = self.item
        self.quote.text = "\u201c%s\u201d" % it["quote"]
        self.head.text = "%s%s, %s" % (it["symbol"] + ": " if it.get("show_symbol") else "", it["title"] or "Filing", it["place"])
        self.meta.text = "Pinned by %s%s, %s" % (it["by"], " in " + it["room"] if it.get("room") else "", state.long_date(it["created"]))
        state.set_attr(self.link, "href", it["open"])
        state.set_text(self.link, "Open it at %s" % it["site"].split(",")[0])
        self.remove_button.visible = bool(it["mine"])
        state.set_control_attr(self.remove_button, "aria-label", "Delete the quote from %s" % it["place"])

    @handle("remove_button", "click")
    def remove_button_click(self, **event_args):
        self.parent.raise_event("x-delete", item=self.item)
