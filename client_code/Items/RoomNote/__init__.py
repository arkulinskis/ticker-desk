from anvil import *

from ._anvil_designer import RoomNoteTemplate
from ... import router, state


class RoomNote(RoomNoteTemplate):
    """One shared note of a club room. item = Club._note_out + {"write", "lead"}. Raises x-edit-note and x-delete-note."""

    def __init__(self, **properties):
        super().__init__(**properties)
        it = self.item
        state.set_attr(self.link, "href", router.href("chart", it["symbol"]))
        self.meta.text = "%s, %s%s%s" % (it["by"], state.long_date(it["created"]), ", at %s (%s)" % (it["price_s"], it["src_s"]) if it["price_s"] else "",
                                        ". Edited by %s, %s" % (it["edited_by"] or "a former member", state.long_date(it["edited"])) if it["edited"] else "")
        self.edit_button.visible = bool(it.get("write"))
        self.delete_button.visible = bool(it.get("write")) and bool(it["mine"] or it.get("lead"))
        self.tools.visible = self.edit_button.visible
        state.set_control_attr(self.edit_button, "aria-label", "Edit the note on %s by %s" % (it["symbol"], it["by"]))
        state.set_control_attr(self.delete_button, "aria-label", "Delete the note on %s by %s" % (it["symbol"], it["by"]))

    @handle("edit_button", "click")
    def edit_button_click(self, **event_args):
        self.parent.raise_event("x-edit-note", item=self.item)

    @handle("delete_button", "click")
    def delete_button_click(self, **event_args):
        self.parent.raise_event("x-delete-note", item=self.item)
