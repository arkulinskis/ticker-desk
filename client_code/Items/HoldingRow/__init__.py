from anvil import *

from ._anvil_designer import HoldingRowTemplate
from ... import state


class HoldingRow(HoldingRowTemplate):
    """One holding being edited: symbol + weight (any positive numbers; they are scaled to 100%).
    item = {"symbol": str, "weight": str}; writeback keeps it current. Remove raises x-remove."""

    def __init__(self, **properties):
        super().__init__(**properties)
        state.set_control_attr(self.symbol_box, "aria-label", "Symbol")
        state.set_control_attr(self.symbol_box, "autocapitalize", "characters")
        state.set_control_attr(self.weight_box, "aria-label", "Weight of %s" % (self.item.get("symbol") or "this holding"))
        state.set_control_attr(self.weight_box, "inputmode", "decimal")
        self.remove_button.tooltip = "Remove this holding"

    @handle("remove_button", "click")
    def remove_button_click(self, **event_args):
        self.parent.raise_event("x-remove", item=self.item)

    @handle("weight_box", "pressed_enter")
    def weight_box_pressed_enter(self, **event_args):
        self.parent.raise_event("x-run")
