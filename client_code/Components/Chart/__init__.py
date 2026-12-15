from anvil import *

from ._anvil_designer import ChartTemplate
from ... import td


class Chart(ChartTemplate):
    """An SVG chart (price, line, spark, heat) drawn by theme/assets/td-engine.js. Draws once it is on screen, again on
    every property change; the engine itself redraws on resize and on a light/dark switch."""

    def __init__(self, **properties):
        self._kind, self._json, self._data, self._opts, self._label, self._extra = "price", "", None, {}, "", ""
        self._shown, self._ready = False, False
        super().__init__(**properties)
        self._ready = True

    def _draw(self):
        if not self._ready or not self._shown:
            return
        data = self._json or self._data
        el = td.node(self.box)
        if not data:
            td.destroy(el)
            return
        opts = dict(self._opts or {})
        opts["label"] = self._label
        td.draw(el, self._kind, data, opts, self._extra)

    def redraw(self):
        self._draw()

    @handle("", "show")
    def form_show(self, **event_args):
        self._shown = True
        self._draw()

    @handle("", "hide")
    def form_hide(self, **event_args):
        self._shown = False

    @property
    def kind(self):
        return self._kind

    @kind.setter
    def kind(self, value):
        self._kind = value or "price"
        self._draw()

    @property
    def data_json(self):
        return self._json

    @data_json.setter
    def data_json(self, value):
        self._json = value or ""
        self._draw()

    @property
    def data(self):
        return self._data

    @data.setter
    def data(self, value):
        self._data = value
        self._draw()

    @property
    def options(self):
        return self._opts

    @options.setter
    def options(self, value):
        self._opts = value or {}
        self._draw()

    @property
    def extra_json(self):
        return self._extra

    @extra_json.setter
    def extra_json(self, value):
        self._extra = value or ""
        self._draw()

    def set_all(self, data_json, options, extra_json="", label=""):
        """Change everything at once and draw once (instead of once per property)."""
        self._ready = False
        self._json, self._opts, self._extra, self._label = data_json or "", options or {}, extra_json or "", label or ""
        self._ready = True
        self._draw()

    @property
    def label(self):
        return self._label

    @label.setter
    def label(self, value):
        self._label = value or ""
        self._draw()
