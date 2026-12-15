from anvil import *

from ._anvil_designer import SuggestionTemplate
from ... import state


class Suggestion(SuggestionTemplate):
    """One line under the command line. item = {code, label, run, on}; a click runs it (through the Shell)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.btn.classes["on"] = bool(self.item.get("on"))
        state.set_attr(self.btn, "aria-selected", "true" if self.item.get("on") else "false")

    def btn_click(self, event):
        shell = self.parent
        while shell is not None and not hasattr(shell, "suggestion_picked"):
            shell = shell.parent
        if shell is not None:
            getattr(shell, "suggestion_picked")(self.item["run"])
