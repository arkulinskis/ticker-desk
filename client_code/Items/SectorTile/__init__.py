from anvil import *

from ._anvil_designer import SectorTileTemplate
from ... import router, state


class SectorTile(SectorTileTemplate):
    """One sector ETF in the heat map, coloured by today's move (item["heat"] = hn3..h3)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        state.set_attr(self, "href", router.href("chart", self.item["symbol"]))
        self.classes.add(self.item.get("heat") or "h0")
