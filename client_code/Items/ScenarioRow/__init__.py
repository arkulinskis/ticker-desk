from anvil import *

from ._anvil_designer import ScenarioRowTemplate


class ScenarioRow(ScenarioRowTemplate):
    """A stress window (name, range) or one of the worst days (name = the date): portfolio vs S&P 500."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.port.role = ["sc-num", "t-" + (self.item.get("tone") or "flat")]
