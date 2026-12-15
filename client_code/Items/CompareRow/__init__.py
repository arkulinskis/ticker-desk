from anvil import *

from ._anvil_designer import CompareRowTemplate


class CompareRow(CompareRowTemplate):
    """One metric, two columns (strategy / benchmark). The better side is marked (item["better"] = "s" or "b")."""

    def __init__(self, **properties):
        super().__init__(**properties)
        better = self.item.get("better")
        self.s.role = ["cmp-v", "cmp-best"] if better == "s" else ["cmp-v"]
        self.b.role = ["cmp-v", "cmp-best"] if better == "b" else ["cmp-v"]
