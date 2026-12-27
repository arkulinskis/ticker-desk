from anvil import *

from ._anvil_designer import DrillRowTemplate


class DrillRow(DrillRowTemplate):
    """One of the trainer's ten commands. item = drill.table() row + {"lesson": (address, title) or None}."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.known.role = ["cb-tag", "cb-buy"] if self.item["known"] else ["cb-tag"]
