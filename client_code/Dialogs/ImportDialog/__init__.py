from anvil import *
import anvil.server

from ._anvil_designer import ImportDialogTemplate
from ... import state


class ImportDialog(ImportDialogTemplate):
    """Paste or choose a CSV, see what was understood, then add it. Returns the list of cleaned trades (the page saves them)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.trades = []
        state.heading(self.title_label, 2)
        state.set_control_attr(self.text_box, "aria-label", "Trades as CSV text")

    @handle("file_loader", "change")
    def file_loader_change(self, file, **event_args):
        if not file:
            return
        try:
            self.text_box.text = file.get_bytes().decode("utf-8")
        except UnicodeDecodeError:
            self._error("That file isn't plain text. Save it as CSV (UTF-8) and try again.")
            return
        self.file_loader.clear()
        self.read_button_click()

    @handle("text_box", "change")
    def text_box_change(self, **event_args):
        self.save_button.visible, self.read_button.visible, self.found.visible = False, True, False

    def _error(self, text):
        self.message.text, self.message.visible = text, True
        self.found.visible = self.save_button.visible = False
        self.read_button.visible = True

    @handle("read_button", "click")
    def read_button_click(self, **event_args):
        self.message.visible = False
        r = anvil.server.call("read_trades_csv", self.text_box.text or "")
        if not r.get("ok"):
            self._error(r.get("error") or "That didn't work.")
            return
        self.trades = [dict(t) for t in r["trades"]]
        syms = list(dict.fromkeys(t["symbol"] for t in self.trades))
        text = "Found %s in %s: %s." % (state.plural(len(self.trades), "trade"), state.plural(len(syms), "symbol"), ", ".join(syms[:12]))
        if r["problems"]:
            text += " Left out: " + " ".join(r["problems"]) + (" And %d more." % r["more"] if r.get("more") else "")
        self.found.text, self.found.visible = text, True
        self.read_button.visible, self.save_button.visible = False, True

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=self.trades)

    @handle("cancel_button", "click")
    def cancel_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)
