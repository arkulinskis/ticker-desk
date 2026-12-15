from anvil import *

from ._anvil_designer import SearchRowTemplate
from ... import router, state


class SearchRow(SearchRowTemplate):
    """A symbol found by FIND. Click = its chart."""

    def __init__(self, **properties):
        super().__init__(**properties)
        state.set_attr(self, "href", router.href("chart", self.item["symbol"]))
        self.meta.text = " · ".join([x for x in (self.item.get("type"), self.item.get("exchange")) if x])
