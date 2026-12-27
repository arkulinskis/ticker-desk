from anvil import *

from ._anvil_designer import DrillTemplate
from ... import drill, state


class Drill(DrillTemplate):
    """#drill (DRILL): the command trainer's page: start, what is known already, the result of the last run. The drill itself runs in the Shell,
    on the real command line. Nothing here talks to the server."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        state.live(self.result)
        self._show()

    def _show(self):
        r, k = drill.last(), drill.kept()
        rows = drill.table()
        self.rows_panel.items = rows
        known = len([x for x in rows if x["known"]])
        self.result.visible = bool(r)
        if r:
            self.result.text = ("All ten in %s." % r["used"]) if r["full"] else "%d of 10 before the two minutes were over." % r["right"]
        self.known.text = "%d of 10 known.%s" % (known, " Best time %s." % drill.clock(k["best"]) if k["best"] else "")
        self.start_button.text = "Go again" if k["runs"] else "Start the two minutes"
        self.forget_button.visible = bool(k["runs"])

    @handle("start_button", "click")
    def start_button_click(self, **event_args):
        self.layout.drill_begin()

    @handle("forget_button", "click")
    def forget_button_click(self, **event_args):
        drill.forget()
        self._show()
