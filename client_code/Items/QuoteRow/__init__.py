from anvil import *

from ._anvil_designer import QuoteRowTemplate
from ... import router, state


class QuoteRow(QuoteRowTemplate):
    """A quote line: symbol, name, today's sparkline, last, change, % change. Click = the chart.
    item = a quote dict from the server (Markets.quote_row); item["removable"] shows a Remove button that raises
    x-remove on the RepeatingPanel (the watchlist)."""

    def __init__(self, **properties):
        super().__init__(**properties)
        it = self.item
        state.set_attr(self.link, "href", router.href("chart", it["symbol"]))
        age = it.get("age_s") or ""
        self.age.text = age
        self.age.role = ["qr-age", "qr-old"] if it.get("old") else ["qr-age"]
        state.set_attr(self.age, "title", "The time of this price" + (": more than five days old" if it.get("old") else ""))
        src = it.get("src_long") or ""
        state.set_attr(self.src, "title", src)
        state.set_attr(self.link, "aria-label", "%s, %s, %s, %s%s%s" % (it["symbol"], it["name"], it["last_s"], it["pct_s"],
                                                                        ", price from " + age if age else "", ". " + src if src else ""))
        self.pct.role = ["qr-num", "qr-pct", "t-" + (it.get("tone") or "flat")]
        self.chg.role = ["qr-num", "qr-chg", "t-" + (it.get("tone") or "flat")]
        self.spark.data = {"y": it.get("spark") or [], "tone": it.get("tone")}
        self.remove_button.visible = bool(it.get("removable"))
        if it.get("removable"):
            self.remove_button.tooltip = "Remove %s" % it["symbol"]
        if it.get("by") is not None:  # a club room's list: who added it, how many notes
            self.name.text = "%s%s" % (it["name"], " (%s)" % state.plural(it["notes"], "note") if it.get("notes") else "")
            state.set_attr(self.name, "title", "Added by " + (it["by"] or "a former member"))

    @handle("remove_button", "click")
    def remove_button_click(self, **event_args):
        self.parent.raise_event("x-remove", symbol=self.item["symbol"])
