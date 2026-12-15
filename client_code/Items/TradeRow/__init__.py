from anvil import *

from ._anvil_designer import TradeRowTemplate


class TradeRow(TradeRowTemplate):
    """One round trip of a backtest. item = {in, out, in_px, out_px, ret_s, tone, days, open}."""

    def __init__(self, **properties):
        super().__init__(**properties)
        it = self.item
        self.dates.text = "%s → %s" % (it["in"], "still open" if it.get("open") else it["out"])
        self.prices.text = "%s → %s" % (it["in_px"], it["out_px"])
        self.days.text = "%d days" % it["days"] if it["days"] != 1 else "1 day"
        self.ret.role = ["tr-ret", "t-" + (it.get("tone") or "flat")]
