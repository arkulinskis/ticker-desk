from anvil import *

from ._anvil_designer import PaneViewTemplate
from ... import router, screens, state, td


class PaneView(PaneViewTemplate):
    """One screen of a layout. item = {k, s, r, o, d: the server's answer, i, count, edit}. Raises x-remove and x-first."""

    def __init__(self, **properties):
        super().__init__(**properties)
        it, d = self.item, self.item["d"]
        state.set_text(self.title, screens.words(it))
        state.set_attr(self.title, "href", router.href(*screens.address(it)))
        self.remove_button.visible = bool(it.get("edit"))
        self.first_button.visible = bool(it.get("edit")) and it["i"] > 0
        state.set_control_attr(self.remove_button, "aria-label", "Remove %s from the layout" % screens.words(it))
        state.set_control_attr(self.first_button, "aria-label", "Put %s first" % screens.words(it))
        ok = bool(d.get("ok"))
        self.error.visible = not ok
        self.error.text = "" if ok else d.get("error") or "This part couldn't load."
        k = it["k"]
        self.chart_box.visible = ok and k in ("chart", "vs")
        self.rows_panel.visible = ok and k in ("list", "board")
        self.news_panel.visible = ok and k == "news"
        self.src.text = ""
        if not ok:
            return
        old = "Older copy, the feed is slow. " if d.get("stale") else ""
        if k == "chart":
            h = d["head"]
            opts: dict = {x: True for x in (it.get("o") or "").split(",") if x}
            opts["style"] = "line" if "line" in opts else "candle"
            self.chart.kind = "price"
            self.chart.set_all(d["series_json"], dict(td.price_options(d, opts), height=300), "", "%s price chart, %s over the period" % (d["symbol"], d["period_s"]))
            self.src.text = "%s%s %s %s. Price from %s, %s." % (old, d["name"], h["last_s"], h["pct_s"], h["age_s"], h["src_s"])
            state.set_attr(self.src, "title", h.get("src_long") or "")
        elif k == "vs":
            self.chart.kind = "multi"
            self.chart.set_all(d["lines_json"], {"height": 300}, "", "Percent change of %s" % ", ".join(d["symbols"]))
            self.src.text = old + " \u00b7 ".join(["%s %s (%s)" % (r["symbol"], r["ret_s"], r["age_s"]) for r in d["rows"]])
        elif k == "news":
            self.news_panel.items = d["items"]
            self.src.text = "" if d["items"] else "No headlines right now."
        else:
            self.rows_panel.items = [dict(r, removable=False) for r in d["rows"]]
            self.src.text = old
        self.src.visible = bool(self.src.text)

    @handle("remove_button", "click")
    def remove_button_click(self, **event_args):
        self.parent.raise_event("x-remove", i=self.item["i"])

    @handle("first_button", "click")
    def first_button_click(self, **event_args):
        self.parent.raise_event("x-first", i=self.item["i"])
