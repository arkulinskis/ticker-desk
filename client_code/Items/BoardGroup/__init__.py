from anvil import *

from ._anvil_designer import BoardGroupTemplate
from ... import state

FN = {"americas": "WEI", "europe": "WEI", "asia": "WEI", "rates": "RATES", "fx": "FX", "cmdty": "CMDTY", "crypto": "CRYPTO"}


class BoardGroup(BoardGroupTemplate):
    """One panel of the world board (Americas, Europe, Currencies ...). item = {key, title, rows}."""

    def __init__(self, **properties):
        super().__init__(**properties)
        state.set_attr(self, "id", "mk-" + self.item["key"])
        self.fn.text = FN.get(self.item["key"], "")
        state.heading(self.title, 2)
