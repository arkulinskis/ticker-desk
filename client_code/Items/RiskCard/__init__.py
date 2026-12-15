from anvil import *

from ._anvil_designer import RiskCardTemplate


class RiskCard(RiskCardTemplate):
    """A headline risk number. item = {k, v, tone, note}."""

    def __init__(self, **properties):
        super().__init__(**properties)
        if self.item.get("tone"):
            self.v.role = ["rc-v", "t-" + self.item["tone"]]
