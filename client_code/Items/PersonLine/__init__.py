from anvil import *

from ._anvil_designer import PersonLineTemplate
from ... import state


class PersonLine(PersonLineTemplate):
    """Somebody in a club room. item = Club._member_out + {"lead": may the viewer change roles}. Raises x-person."""

    def __init__(self, **properties):
        super().__init__(**properties)
        it = self.item
        self.name.text = it["name"] + (" (you)" if it["me"] else "")
        self.what.text = "%s%s, here since %s%s" % (it["role_s"], ", " + it["title"] if it["title"] else "", state.long_date(it["joined"]),
                                                   ". Hasn't opened the room for months" if it["away"] else "")
        self.change_button.visible = bool(it.get("lead"))
        state.set_control_attr(self.change_button, "aria-label", "Change the role of %s" % it["name"])

    @handle("change_button", "click")
    def change_button_click(self, **event_args):
        self.parent.raise_event("x-person", item=self.item)
