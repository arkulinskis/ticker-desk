from anvil import *

from ._anvil_designer import DateLineTemplate
from ... import router, state


class DateLine(DateLineTemplate):
    """A results date somebody typed. item = Dates row + {"write"}. Raises x-confirm-date and x-delete-date."""

    def __init__(self, **properties):
        super().__init__(**properties)
        it = self.item
        state.set_attr(self.link, "href", router.href("chart", it["symbol"]))
        self.day.text = "%s, %s" % (state.long_date(it["date"]), it["when_s"])
        who = "Entered by %s%s" % (it["by"], " in " + it["room"] if it.get("room") else "")
        self.meta.text = who + (", confirmed by %s." % it["confirmed_by"] if it["confirmed_by"] else ", not confirmed yet.")
        self.react.text = it["react"] if not it["ahead"] or not it["past"] else "Last time (%s): %s" % (state.long_date(it["past"]), it["react"])
        self.react.role = ["cb-since"] + (["t-" + it["tone"]] if it["tone"] in ("up", "down") else [])
        self.source.visible = bool(it["url"])
        if it["url"]:
            state.set_attr(self.source, "href", it["url"])
        write = it.get("write", True)
        self.confirm_button.visible = write and not it["confirmed_by"] and it["ahead"] and not (it.get("room") and it["mine"] and it["by"] == it.get("my_name"))
        self.delete_button.visible = write and it["mine"]
        for b, what in ((self.confirm_button, "I checked the date of %s" % it["symbol"]), (self.delete_button, "Delete the date of %s" % it["symbol"])):
            state.set_control_attr(b, "aria-label", what)

    @handle("confirm_button", "click")
    def confirm_button_click(self, **event_args):
        self.parent.raise_event("x-confirm-date", item=self.item)

    @handle("delete_button", "click")
    def delete_button_click(self, **event_args):
        self.parent.raise_event("x-delete-date", item=self.item)
