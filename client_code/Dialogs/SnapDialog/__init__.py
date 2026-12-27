from anvil import *
import anvil.js
from anvil.js import window
import json

from ._anvil_designer import SnapDialogTemplate
from ... import state, td


class SnapDialog(SnapDialogTemplate):
    """A chart and a comment as one picture (1600 x 900) for a slide: drawn in this browser by theme/assets/td-snap.js, with the source, its delay,
    the price's own time and the moment the picture was made. Nothing is uploaded. data = get_chart() answer, lines = get_compare() answer or None."""

    def __init__(self, data=None, opts=None, lines=None, **properties):
        super().__init__(**properties)
        state.heading(self.title_label, 2)
        d, h = data or {}, (data or {}).get("head") or {}
        self.look = "light"
        self._again = anvil.js.report_exceptions(self._draw)
        self.job: dict = {"places": d["places"], "gmtoffset": d["gmtoffset"], "range": d["range"], "intraday": d["intraday"]}
        if lines:
            rows = list(lines["rows"])
            self.job.update(kind="multi", title=" vs ".join(lines["symbols"]), sub="Percent change from the first moment all of them have a price, each in its own currency",
                            rows=[[r["symbol"], r["ret_s"], r["tone"]] for r in rows], source="Prices: " + "; ".join(["%s %s" % (r["symbol"], r["age_s"]) for r in rows]))
            self.data = lines["lines_json"]
            self.file = "-".join(lines["symbols"])
        else:
            o = opts or {}
            self.job.update(kind="price", title=d["symbol"], sub=" \u00b7 ".join([x for x in (d["name"], d["exchange"], d["ccy"]) if x]), last="%s %s" % (h["last_s"], d["ccy"]),
                            move="%s (%s)" % (h["chg_s"], h["pct_s"]), tone=h.get("tone") or "flat", period="%s over the period" % d["period_s"],
                            style=o.get("style") or "candle", sma=td.price_options(d, o)["sma"], source="Price from %s. %s" % (h["age_s"], h["src_long"]))
            self.data = d["series_json"]
            self.file = d["symbol"]
        if d.get("stale"):
            self.job["source"] += " Older copy: the feed was slow."
        state.set_control_attr(self.comment_box, "aria-label", "Your comment")
        state.set_control_attr(self.comment_box, "maxlength", 280)
        self.copy_button.visible = bool(window.get("ClipboardItem"))

    @handle("", "show")
    def form_show(self, **event_args):
        self._draw()
        state.focus(self.comment_box)

    @handle("comment_box", "change")
    def comment_box_change(self, **event_args):
        self._draw()

    def _draw(self, *args):
        if not window.get("TDS"):
            self.message.text = "The picture tool hasn't loaded yet. Close this and try again."
            self.message.visible = True
            return
        window.TDS.draw(anvil.js.get_dom_node(self.canvas), self.data, json.dumps(dict(self.job, comment=(self.comment_box.text or "").strip(), look=self.look)))

    def look_click(self, event):
        self.look = event.currentTarget.getAttribute("data-look")
        for el, name in ((self.look_light, "light"), (self.look_dark, "dark")):
            el.classes["on"] = name == self.look
            state.set_attr(el, "aria-pressed", "true" if name == self.look else "false")
        self._draw()

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        window.TDS.save(anvil.js.get_dom_node(self.canvas), "ticker-desk-%s.png" % self.file.replace("^", "").replace("=", ""))
        state.toast("Picture saved", "ok")

    @handle("copy_button", "click")
    def copy_button_click(self, **event_args):
        try:
            anvil.js.await_promise(window.TDS.copy(anvil.js.get_dom_node(self.canvas)))
        except Exception:
            state.toast("This browser doesn't let pages copy pictures. Download it instead.", "error")
        else:
            state.toast("Picture copied. Paste it into your slide.", "ok")

    @handle("cancel_button", "click")
    def cancel_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)
