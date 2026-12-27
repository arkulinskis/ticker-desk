from anvil import *

from ._anvil_designer import LayoutLineTemplate
from ... import router, screens, state


class LayoutLine(LayoutLineTemplate):
    """A saved layout (or an example): its name and its screens in words. item = {name, panes, example}. Raises x-delete."""

    def __init__(self, **properties):
        super().__init__(**properties)
        it = self.item
        args = ["s", it["name"], screens.pack(it["panes"])] if it.get("example") else [it["name"]]
        state.set_attr(self.link, "href", router.href("layout", *args))
        self.what.text = " \u00b7 ".join([screens.words(p) for p in it["panes"]])
        self.remove_button.visible = not it.get("example")
        state.set_control_attr(self.remove_button, "aria-label", "Delete the layout %s" % it["name"])

    @handle("remove_button", "click")
    def remove_button_click(self, **event_args):
        self.parent.raise_event("x-delete", item=self.item)
