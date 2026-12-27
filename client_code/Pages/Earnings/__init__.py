from anvil import *
import anvil.server

from ._anvil_designer import EarningsTemplate
from ... import state
from ...Dialogs.DateDialog import DateDialog


class Earnings(EarningsTemplate):
    """#earnings[/SYMBOL] (EARN): results dates typed by the member or their club rooms, each with who typed it, and how the price reacted
    to the last one. There is no free official list, so nothing here is guessed."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.rooms = []
        for p in (self.ahead_panel, self.done_panel):
            p.add_event_handler("x-confirm-date", self._confirm)
            p.add_event_handler("x-delete-date", self._delete)
        self.lacking_panel.add_event_handler("x-pick", self._pick)
        self._load()
        if args:
            self._add(args[0].upper())

    def _load(self):
        d = state.call("my_dates")
        if not d:
            return
        self.rooms = [dict(r) for r in d["rooms"]]
        write = {r["id"]: r["write"] for r in self.rooms}
        self.ahead_panel.items = [dict(x, write=write.get(x["room_id"], True)) for x in d["ahead"]]
        self.done_panel.items = [dict(x, write=write.get(x["room_id"], True)) for x in d["done"]]
        self.ahead_empty.visible, self.done_box.visible = not d["ahead"], bool(d["done"])
        self.lacking_box.visible = bool(d["lacking"])
        self.lacking_panel.items = [{"symbol": s} for s in d["lacking"]]
        self.calendar_button.visible = bool(d["ahead"])

    def _add(self, symbol=""):
        if alert(DateDialog(symbol=symbol, rooms=self.rooms), buttons=[], role="app-dialog"):
            state.toast("Date saved", "ok")
            self._load()

    def _pick(self, symbol, **event_args):
        self._add(symbol)

    @handle("add_button", "click")
    def add_button_click(self, **event_args):
        self._add()

    @handle("calendar_button", "click")
    def calendar_button_click(self, **event_args):
        state.download(anvil.server.call("dates_calendar"))

    def _confirm(self, item, **event_args):
        if state.call("date_confirm", item["id"]):
            self._load()

    def _delete(self, item, **event_args):
        if confirm("Delete the date of %s?" % item["symbol"], title="Delete date", buttons=[("Cancel", False), ("Delete", True)], role="app-dialog"):
            if state.call("date_delete", item["id"]):
                self._load()
