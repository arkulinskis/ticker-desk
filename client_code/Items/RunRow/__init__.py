from anvil import *

from ._anvil_designer import RunRowTemplate
from ... import state


class RunRow(RunRowTemplate):
    """A saved backtest: symbol + strategy, settings, yearly return and Sharpe when saved. x-open / x-delete."""

    def __init__(self, **properties):
        super().__init__(**properties)
        it = self.item
        self.title.text = "%s · %s" % (it["symbol"], it["strategy_name"])
        self.detail.text = "%g / %g · %s · %g bp costs · saved %s" % (it["a"], it["b"], state.plural(it["years"], "year"),
                                                                     it["cost"], state.short_date(it["created"]))
        self.sharpe.text = "Sharpe " + it["sharpe_s"]
        self.cagr.role = ["rr-num", "t-" + (it.get("tone") or "flat")]
        self.delete_button.tooltip = "Delete this run"

    @handle("open_button", "click")
    def open_button_click(self, **event_args):
        self.parent.raise_event("x-open", run=self.item)

    @handle("delete_button", "click")
    def delete_button_click(self, **event_args):
        self.parent.raise_event("x-delete", run=self.item)
