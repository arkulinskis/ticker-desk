from anvil import *
import anvil.server
from anvil.js import window

from ._anvil_designer import PaperTemplate
from ... import state
from ...Dialogs.ReviewDialog import ReviewDialog


class Paper(PaperTemplate):
    """#paper (PAPER): practice trades with money that doesn't exist. A trade needs a written reason and fills only at the price the member was just
    shown; 90 days later the desk asks if the reason held (here, in the strip on every page, and through a calendar file)."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.side, self.d = "buy", {}
        self.quote: dict = {}
        state.live(self.price_text)
        for box, name in ((self.symbol_box, "Symbol"), (self.shares_box, "Shares"), (self.reason_box, "Your reason")):
            state.set_control_attr(box, "aria-label", name)
        state.set_control_attr(self.symbol_box, "autocapitalize", "characters")
        state.set_control_attr(self.shares_box, "inputmode", "decimal")
        self.asking_panel.add_event_handler("x-answer", self._answer)
        self.trades_panel.add_event_handler("x-answer", self._answer)
        self.step_two.visible = False
        self._load()
        if args:
            self.symbol_box.text = args[0].upper()
            self.look_button_click()

    def _load(self):
        d = state.call("paper_desk")
        self.head_box.visible = self.positions_box.visible = self.trades_box.visible = self.asking_box.visible = False
        self.tools.visible = bool(d) and not d["empty"]
        self.start_note.visible = bool(d) and d["empty"]
        if not d:
            return
        self.d = d
        if d["empty"]:
            return
        asking = [t for t in d["trades"] if t["asking"]]
        state.set_marks(paper_due=len(asking))
        self.asking_panel.items = asking
        self.asking_box.visible = bool(asking)
        self.trades_panel.items = [t for t in d["trades"] if not t["asking"]]
        self.trades_box.visible = len(asking) < len(d["trades"])
        s = d["sums"]
        self.problem.text, self.problem.visible = d.get("problem") or "", bool(d.get("problem"))
        if not s:
            return
        self.head_box.visible = True
        self.worth.text = s["worth_s"]
        self.total.text = "%s (%s)" % (s["total_s"], s["pct_s"])
        self.total.role = ["ho-total", "t-" + s["tone"]]
        self.facts.text = "Started with %s that don't exist. %s of it is cash. %s%s" % (d["start_s"], s["cash_s"], s["ages"], ". Some prices are older copies" if s["stale"] else "")
        self.warnings.text, self.warnings.visible = "\n".join(s["warnings"]), bool(s["warnings"])
        self.curve_box.visible = bool(s["curve_json"])
        if s["curve_json"]:
            lines = [["v", "Shares", "brand"], ["m", "Put in", "muted"]] + ([["b", "Same cash in SPY", "accent"]] if s["spy_s"] else [])
            self.curve.set_all(s["curve_json"], {"from": lines, "mode": "money", "sign": "$", "height": 230}, "", "Worth of the practice shares against the money put in")
        self.rows_panel.items = s["rows"]
        self.positions_box.visible = bool(s["rows"])

    # ---- a new trade: look at the price, write the reason, trade
    def side_click(self, event):
        self.side = event.currentTarget.getAttribute("data-side")
        for el, name in ((self.side_buy, "buy"), (self.side_sell, "sell")):
            el.classes["on"] = name == self.side
            state.set_attr(el, "aria-pressed", "true" if name == self.side else "false")
        self._words()

    def _show_quote(self, q):
        self.quote = dict(q or {})
        self.step_two.visible = bool(q)
        if q:
            self.price_text.text = "%s, %s: %s%s" % (q["symbol"], q["name"], q["price_s"], " (%s)" % q["unit"] if q["unit"] else "")
            self.price_src.text = "Price from %s. Your trade fills at exactly this price or not at all." % q["src_s"]
        self._words()

    def _words(self):
        if self.quote:
            self.trade_button.text = "%s with practice money at %s" % ("Buy" if self.side == "buy" else "Sell", self.quote["price_s"])

    @handle("symbol_box", "pressed_enter")
    @handle("look_button", "click")
    def look_button_click(self, **event_args):
        self.form_error.visible = False
        q = state.call("paper_quote", self.symbol_box.text or "")
        self._show_quote(q)
        if q:
            state.focus(self.shares_box)

    @handle("symbol_box", "change")
    def symbol_box_change(self, **event_args):
        if self.quote and (self.symbol_box.text or "").strip().upper() != self.quote["symbol"]:
            self._show_quote({})  # a price on screen always belongs to the symbol typed

    @handle("trade_button", "click")
    def trade_button_click(self, **event_args):
        q = self.quote
        r = anvil.server.call("paper_trade", q["symbol"], self.side, self.shares_box.text or "", self.reason_box.text or "", q["at"])
        if not r.get("ok"):
            if r.get("quote"):
                self._show_quote(r["quote"])  # the price moved on: show the new one, keep what was written
            self.form_error.text, self.form_error.visible = r.get("error") or "That didn't work.", True
            return
        self.form_error.visible = False
        state.toast("Done with practice money. The desk asks about your reason on %s." % r["due"], "ok")
        self.symbol_box.text = self.shares_box.text = self.reason_box.text = ""
        self._show_quote({})
        self._load()

    def _answer(self, item, **event_args):
        if alert(ReviewDialog(trade=item), buttons=[], role="app-dialog"):
            state.toast("Your answer is kept beside the reason", "ok")
            self._load()
            shell = getattr(self, "layout", None)
            if shell is not None:
                shell._show_marks()

    # ---- taking it along, starting again
    @handle("calendar_button", "click")
    def calendar_button_click(self, **event_args):
        state.download(anvil.server.call("paper_calendar"))

    @handle("export_button", "click")
    def export_button_click(self, **event_args):
        state.download(anvil.server.call("paper_export"))

    @handle("reset_button", "click")
    def reset_button_click(self, **event_args):
        if confirm("Delete all practice trades with their reasons and start with %s again? Export them first if you want to keep them." % self.d["start_s"], title="Start again",
                   buttons=[("Cancel", False), ("Start again", True)], role="app-dialog"):
            if state.call("paper_reset"):
                state.set_marks(paper_due=0)
                self._load()
