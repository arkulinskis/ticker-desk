from anvil import *

from ._anvil_designer import FindTemplate
from ... import router, state


class Find(FindTemplate):
    """#find/QUERY (FIND): company or fund name -> symbols (Yahoo's search). Each result links to its chart."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.query = " ".join(args).strip()
        state.live(self.status)
        state.set_control_attr(self.query_box, "aria-label", "Company, fund or coin name")
        self.query_box.text = self.query
        self.status.visible = False
        if self.query:
            self._search()

    def _search(self):
        d = state.call("find_symbols", self.query)
        rows = (d or {}).get("rows") or []
        self.results_panel.items = rows
        self.empty.visible = not rows
        self.status.visible = True
        if d is None:
            self.status.text = "The search didn't work this time."
        elif rows:
            self.status.text = "%s for \u201c%s\u201d" % (state.plural(len(rows), "match", "matches"), self.query)
        else:
            self.status.text = "Nothing matches \u201c%s\u201d. Try a shorter name." % self.query

    @handle("query_box", "pressed_enter")
    def query_box_pressed_enter(self, **event_args):
        self.search_button_click()

    @handle("search_button", "click")
    def search_button_click(self, **event_args):
        q = (self.query_box.text or "").strip()
        if len(q) < 2:
            state.toast("Type at least two letters to search.", "error")
            return
        router.go("find", q)
