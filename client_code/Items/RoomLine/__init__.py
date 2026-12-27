from anvil import *

from ._anvil_designer import RoomLineTemplate
from ... import router, state


class RoomLine(RoomLineTemplate):
    """A club room the member is in. item = club_list() room."""

    def __init__(self, **properties):
        super().__init__(**properties)
        it = self.item
        state.set_attr(self.link, "href", router.href("club", it["id"]))
        self.what.text = "%s. You are %s." % (state.plural(it["people"], "person", "people"), {"Lead": "a lead", "Member": "a member"}.get(it["role"], it["role"].lower()))
