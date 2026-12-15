from anvil import *

from ._anvil_designer import NewsRowTemplate
from ... import state


class NewsRow(NewsRowTemplate):
    """One headline. item = {title, link, source, published, summary}. Opens the story in a new tab."""

    def __init__(self, **properties):
        super().__init__(**properties)
        state.set_attr(self.link, "href", self.item["link"])
        pub = self.item.get("published")
        self.when.text = state.ago(pub) if pub else ""
        if pub:
            state.set_attr(self.when, "title", pub[:16].replace("T", " ") + " UTC")
