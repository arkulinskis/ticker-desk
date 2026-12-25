from anvil import *
import anvil.js
from anvil.js import window

from ._anvil_designer import ReliefTemplate


class Relief(ReliefTemplate):
    """The 3D market relief (theme/assets/td-relief.js). Mounts once it is on screen AND has data, whichever comes last;
    new data with the same symbols moves the tiles instead of rebuilding them."""

    def __init__(self, **properties):
        self._json, self._label, self._autoplay, self._shown, self._tries = "", "", False, False, 0
        self._again = anvil.js.report_exceptions(self._draw)
        super().__init__(**properties)

    def _draw(self, *args):
        if not self._shown or not self._json:
            return
        if not window.get("TDR"):  # the script is deferred: give it a moment, then leave the page's text version alone
            self._tries += 1
            if self._tries < 40:
                window.setTimeout(self._again, 150)
            return
        window.TDR.mount(anvil.js.get_dom_node(self.box), self._json, {"label": self._label, "autoplay": self._autoplay})

    @handle("", "show")
    def form_show(self, **event_args):
        self._shown = True
        self._draw()

    @handle("", "hide")
    def form_hide(self, **event_args):
        self._shown = False
        if window.get("TDR"):
            window.TDR.destroy(anvil.js.get_dom_node(self.box))

    @property
    def json(self):
        return self._json

    @json.setter
    def json(self, value):
        self._json = value or ""
        self._draw()

    @property
    def label(self):
        return self._label

    @label.setter
    def label(self, value):
        self._label = value or ""

    @property
    def autoplay(self):
        return self._autoplay

    @autoplay.setter
    def autoplay(self, value):
        self._autoplay = bool(value)
