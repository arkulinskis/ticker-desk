from anvil import *

from ._anvil_designer import StatRowTemplate


class StatRow(StatRowTemplate):
    """A key statistic. item = {k, v, tone}."""

    def __init__(self, **properties):
        super().__init__(**properties)
        if self.item.get("tone"):
            self.v.role = ["kv-v", "t-" + self.item["tone"]]
