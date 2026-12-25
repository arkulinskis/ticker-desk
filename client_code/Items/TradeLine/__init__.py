from anvil import *

from ._anvil_designer import TradeLineTemplate
from ... import state


class TradeLine(TradeLineTemplate):
    """One trade of the ledger. Delete raises x-delete (hidden on the example)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        it = self.item
        self.side.text = "Buy" if it["side"] == "buy" else "Sell"
        self.what.text = "%s at %s%s" % (it["shares_s"], it["price_s"], ", fee " + it["fee_s"] if it.get("fee_s") else "")
        self.remove_button.visible = not it.get("example")
        state.set_control_attr(self.remove_button, "aria-label", "Delete the %s of %s on %s" % (it["side"], it["symbol"], it["date"]))

    @handle("remove_button", "click")
    def remove_button_click(self, **event_args):
        self.parent.raise_event("x-delete", item=self.item)
