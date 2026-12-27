from anvil import *

from ._anvil_designer import TextDialogTemplate
from ... import state


class TextDialog(TextDialogTemplate):
    """Ask for a text. Returns it, or None. send = a function(text) -> server reply: the dialog stays open with the error until it
    works, so nothing typed is ever lost, and returns the reply."""

    def __init__(self, title="", hint="", label="Text", value="", ok="Save", most=2000, short=False, send=None, **properties):
        super().__init__(**properties)
        self.title_label.text, self.hint.text, self.hint.visible = title, hint, bool(hint)
        state.heading(self.title_label, 2)
        self.box, other = (self.line_box, self.area_box) if short else (self.area_box, self.line_box)
        other.visible = False
        self.box.text = value
        state.set_control_attr(self.box, "aria-label", label)
        state.set_control_attr(self.box, "maxlength", most)
        self.field_label.text, self.save_button.text = label, ok
        self._send = send

    @handle("", "show")
    def form_show(self, **event_args):
        state.focus(self.box)

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        text = (self.box.text or "").strip()
        if self._send is None:
            self.raise_event("x-close-alert", value=text or None)
            return
        r = self._send(text)
        if r.get("ok"):
            self.raise_event("x-close-alert", value=r)
        else:
            self.message.text, self.message.visible = r.get("error") or "That didn't work.", True

    @handle("cancel_button", "click")
    def cancel_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)
