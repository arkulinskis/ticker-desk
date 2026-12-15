from anvil import *

from ._anvil_designer import PortfolioChipTemplate


class PortfolioChip(PortfolioChipTemplate):
    """A model or saved portfolio. Pick raises x-pick (loads it); Delete (own ones) raises x-delete."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.delete_button.tooltip = "Delete %s" % self.item["name"]
        if self.item.get("on"):
            self.pick_button.role = ["pc-pick", "on"]

    @handle("pick_button", "click")
    def pick_button_click(self, **event_args):
        self.parent.raise_event("x-pick", portfolio=self.item)

    @handle("delete_button", "click")
    def delete_button_click(self, **event_args):
        self.parent.raise_event("x-delete", portfolio=self.item)
