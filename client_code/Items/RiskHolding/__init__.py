from anvil import *

from ._anvil_designer import RiskHoldingTemplate


class RiskHolding(RiskHoldingTemplate):
    """One holding in the risk table: weight, yearly return, volatility, beta and its share of the portfolio's risk."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.fill.style["width"] = "%s%%" % self.item.get("bar", 0)
        self.ret.role = ["rh-num", "t-" + (self.item.get("ret_tone") or "flat")]
