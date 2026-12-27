from anvil import *

from ._anvil_designer import HoldLineTemplate
from ... import router, state


class HoldLine(HoldLineTemplate):
    """One symbol of the holdings ledger (Ledger.report rows). Click = its chart."""

    def __init__(self, **properties):
        super().__init__(**properties)
        it = self.item
        state.set_attr(self, "href", router.href("chart", it["symbol"]))
        self.age.text = ", ".join([x for x in (it.get("age_s"), it.get("src_s")) if x])
        self.age.role = ["qr-age", "qr-old"] if it.get("old") else ["qr-age"]
        state.set_attr(self.age, "title", "The time of this price. " + (it.get("src_long") or ""))
        self.last.text = "%s%s" % (it["last_s"], " " + it["ccy"] if it.get("ccy") else "")
        self.price.role = ["qr-num", "t-" + it["price_tone"]]
        self.fx.role = ["qr-num", "t-" + it["fx_tone"]]
        self.total.role = ["qr-num", "qr-last", "t-" + it["total_tone"]]
        self.pct.role = ["qr-num", "hl-pct", "t-" + it["total_tone"]]
