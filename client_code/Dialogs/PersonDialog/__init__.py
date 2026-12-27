from anvil import *
import anvil.server

from ._anvil_designer import PersonDialogTemplate
from ... import state

ROLES = [("Lead: can invite, change roles and tidy up", "lead"), ("Member: writes and reads", "member"), ("Alumni: reads everything, writes nothing", "alumni")]


class PersonDialog(PersonDialogTemplate):
    """A lead changes somebody's role and title, or takes them out. Returns True when something changed."""

    def __init__(self, club_id="", person=None, **properties):
        super().__init__(**properties)
        self.club_id, self.p = club_id, person or {}
        self.title_label.text = self.p["name"]
        state.heading(self.title_label, 2)
        self.role_drop.items = ROLES
        self.role_drop.selected_value = self.p["role"]
        self.title_box.text = self.p["title"]
        state.set_control_attr(self.role_drop, "aria-label", "Role")
        state.set_control_attr(self.title_box, "aria-label", "Title")
        state.set_control_attr(self.title_box, "maxlength", 40)
        self.remove_button.visible = not self.p["me"]

    def _done(self, r):
        if r.get("ok"):
            self.raise_event("x-close-alert", value=True)
        else:
            self.message.text, self.message.visible = r.get("error") or "That didn't work.", True

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        self._done(anvil.server.call("club_member_set", self.club_id, self.p["id"], self.role_drop.selected_value, self.title_box.text or ""))

    @handle("remove_button", "click")
    def remove_button_click(self, **event_args):
        if self.remove_button.text != "Yes, take them out":  # a second press, in the same place, is the yes
            self.remove_button.text = "Yes, take them out"
            self.message.text, self.message.visible = "%s can't open the room any more and the invitation code changes. What they wrote stays." % self.p["name"], True
            return
        self._done(anvil.server.call("club_member_remove", self.club_id, self.p["id"]))

    @handle("cancel_button", "click")
    def cancel_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)
