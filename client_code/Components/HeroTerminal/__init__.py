from anvil import *

from ._anvil_designer import HeroTerminalTemplate
from ... import state, td


class HeroTerminal(HeroTerminalTemplate):
    """The landing hero. Asks for NVDA's last six months without a spinner; when they arrive the engine types the
    command and draws the real line. Without them, the static picture in the template stays (content never hides)."""

    def __init__(self, **properties):
        self._done = False
        super().__init__(**properties)

    @handle("", "show")
    def form_show(self, **event_args):
        if self._done:
            return
        self._done = True
        d = state.call_quiet("get_hero")
        if d:
            self.asof.text = "YAHOO DATA"
            td.draw(td.node(self.stage), "hero", d)
