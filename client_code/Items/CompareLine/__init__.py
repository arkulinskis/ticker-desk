from anvil import *

from ._anvil_designer import CompareLineTemplate
from ... import router, state


class CompareLine(CompareLineTemplate):
    """One compared symbol under the chart, best first: its line's colour, change, change with dividends, largest drop.
    Remove raises x-remove (the first symbol, the page's own, can't be removed)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        it = self.item
        self.dot.style["background"] = "var(--s%d)" % (it["i"] + 1)
        state.set_attr(self.link, "href", router.href("chart", it["symbol"]))
        self.ret.role = ["qr-num", "t-" + it["tone"]]
        state.set_control_attr(self.remove_button, "aria-label", "Remove %s from the comparison" % it["symbol"])
        self.remove_button.enabled = not it["main"]
        self.remove_button.role = ["btn", "btn-icon", "btn-ghost", "ic-x"] + (["cl-keep"] if it["main"] else [])

    @handle("remove_button", "click")
    def remove_button_click(self, **event_args):
        self.parent.raise_event("x-remove", symbol=self.item["symbol"])
