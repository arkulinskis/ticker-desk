from anvil import *

from ._anvil_designer import NamePromptTemplate
from ... import state


class NamePrompt(NamePromptTemplate):
    """Ask for a short name. alert(NamePrompt(title=..., label=..., value=...), buttons=[], role="app-dialog")
    returns the name, or None when cancelled."""

    def __init__(self, title="Name", label="Name", value="", **properties):
        super().__init__(**properties)
        self.title_label.text = title
        state.heading(self.title_label, 2)
        self.field_label.text = label
        state.set_control_attr(self.name_box, "aria-label", label)
        state.set_control_attr(self.name_box, "maxlength", 60)
        self.name_box.text = value or ""

    @handle("", "show")
    def form_show(self, **event_args):
        state.focus(self.name_box)

    @handle("name_box", "pressed_enter")
    def name_box_pressed_enter(self, **event_args):
        self.save_button_click()

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        name = (self.name_box.text or "").strip()
        if len(name) < 2:
            self.message.text, self.message.visible = "Give it a name of at least 2 characters.", True
            return
        self.raise_event("x-close-alert", value=name[:60])

    @handle("cancel_button", "click")
    def cancel_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)
