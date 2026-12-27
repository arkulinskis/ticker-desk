from anvil import *

from ._anvil_designer import HonestRowTemplate


class HonestRow(HonestRowTemplate):
    """One line of "Before you believe it" beside a backtest. item = {k, v, tone, note} (Markets._honesty)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        tone = self.item.get("tone")
        self.v.role = ["qr-num", "cb-v"] + (["t-" + tone] if tone in ("up", "down", "flat") else ["cb-warn"] if tone == "warn" else [])
