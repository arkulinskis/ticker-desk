from anvil import *

from ._anvil_designer import SymbolPickTemplate
from ... import state


class SymbolPick(SymbolPickTemplate):
    """A symbol to press. item = {symbol}. Raises x-pick."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.pick.text = self.item["symbol"]
        state.set_control_attr(self.pick, "aria-label", "Add a results date for %s" % self.item["symbol"])

    @handle("pick", "click")
    def pick_click(self, **event_args):
        self.parent.raise_event("x-pick", symbol=self.item["symbol"])
