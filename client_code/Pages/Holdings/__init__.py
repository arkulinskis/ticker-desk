from anvil import *
import anvil.js
import anvil.media
import anvil.server
from anvil.js import window

from ._anvil_designer import HoldingsTemplate
from ... import router, state
from ...Dialogs.ImportDialog import ImportDialog

BASES = ["USD", "EUR", "GBP", "CAD", "CHF", "AUD", "JPY", "SEK", "NOK", "DKK", "PLN"]
SIGNS = {"USD": "$", "EUR": "\u20ac", "GBP": "\u00a3", "CAD": "C$", "AUD": "A$", "JPY": "\u00a5"}
KEYS = ("symbol", "side", "shares", "price", "fee", "date")


class Holdings(HoldingsTemplate):
    """#holdings (HOLD): the ledger. Members' trades live on the server (my_ledger); a guest's stay in this browser
    ("ledger-trades") and are sent along for the sums only (ledger_report). Nobody has trades yet = the worked example."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.member = bool(state.me())
        self.side, self.csv, self.weights, self.example = "buy", "", [], False
        state.live(self.status)
        base = state.load_json("ledger-base", "USD")
        self.base_drop.items = BASES
        self.base_drop.selected_value = base if base in BASES else "USD"
        state.set_control_attr(self.base_drop, "aria-label", "Your currency")
        for box, name in ((self.symbol_box, "Symbol"), (self.shares_box, "Shares"), (self.price_box, "Price each, empty for that day's close"),
                          (self.fee_box, "Fee")):
            state.set_control_attr(box, "aria-label", name)
        for box in (self.shares_box, self.price_box, self.fee_box):
            state.set_control_attr(box, "inputmode", "decimal")
        state.set_control_attr(self.symbol_box, "autocapitalize", "characters")
        self.trades_panel.add_event_handler("x-delete", self._delete)
        self.results.visible = self.years_box.visible = self.example_note.visible = False
        self.guest_note.visible = self.move_note.visible = False
        self._load()

    # ---- where the trades are
    def _kept(self):
        """The trades kept in this browser (guests)."""
        t = state.load_json("ledger-trades", [])
        return [x for x in t if isinstance(x, dict)] if isinstance(t, list) else []

    def _load(self):
        base, kept = self.base_drop.selected_value, self._kept()
        self.example = False
        if self.member:
            d = anvil.server.call("my_ledger", base)
            self.example = bool(d.get("empty"))
        elif kept:
            d = anvil.server.call("ledger_report", kept, base)
            if not d.get("ok"):  # the feed is down: the trades themselves are still here, show them
                d = dict(d, trades=[dict(t, shares_s="%.10g" % t["shares"], fee_s="", price_s="day's close" if t.get("price") is None
                                         else "%.10g" % t["price"]) for t in kept])
        else:
            self.example, d = True, {}
        if self.example:
            d = anvil.server.call("ledger_example", base)
        self.example_note.visible = self.example
        state.set_text(self.trades_title, "Example trades" if self.example else "Your trades")
        self.guest_note.visible = not self.member and not self.example
        self.move_note.visible = self.member and bool(kept)
        self.move_text.text = "%s from before you signed in %s still in this browser." % (state.plural(len(kept), "trade"), "is" if len(kept) == 1 else "are")
        self._show(d)

    # ---- drawing
    def _show(self, d):
        ok = bool(d.get("ok"))
        trades = d.get("trades") or []
        self.trades_panel.items = [dict(t, example=self.example, key=i) for i, t in enumerate(trades)]
        self.trades_note.text = "" if trades else "No trades yet."
        self.csv = "" if self.example else (d.get("csv") or "")
        self.export_button.enabled = bool(self.csv)
        self.results.visible = ok
        self.error.visible = not ok
        if not ok:
            self.error.text = d.get("error") or "The sums couldn't be made just now."
            self.status.text = "Your trades are safe, only the prices are missing." if trades else ""
            self.warnings.visible = self.years_box.visible = False
            return
        h, base = d["head"], d["base"]
        self.status.text = "%s · in %s%s" % (d["ages"], base, " · some prices are older copies" if d.get("stale") else "")
        self.warnings.text = "\n".join(d["warnings"])
        self.warnings.visible = bool(d["warnings"])
        self.value.text = h["value_s"]
        self.total.text = "%s (%s)" % (h["total_s"], h["total_pct_s"])
        self.total.role = ["ho-total", "t-" + h["total_tone"]]
        self.facts.text = "You paid %s since %s. %s%s since the previous close." % (
            h["paid_s"], _nice(h["since"]), "That is %s per year. " % h["year_s"] if h["year_s"] else "", h["day_s"])
        for name, label, bar in (("price", self.price, self.bar_price), ("div", self.div, self.bar_div), ("fx", self.fx, self.bar_fx)):
            label.text = h[name + "_s"]
            label.role = ["qr-num", "t-" + h[name + "_tone"]]
            bar.style["width"] = "%s%%" % h["bars"][name]
            bar.classes["down"] = h[name + "_tone"] == "down"
        self.relief_box.visible = bool(d["relief"])
        self.relief.json = d["relief"]
        self.curve_box.visible = bool(d["curve_json"])
        if d["curve_json"]:
            lines = [["v", "Worth", "brand"], ["m", "Put in", "muted"]] + ([["b", "Same cash in SPY", "accent"]] if h["spy_s"] else [])
            self.curve.set_all(d["curve_json"], {"from": lines, "mode": "money", "sign": SIGNS.get(base, "")}, "",
                               "Worth of the holdings over time against the money put in")
        self.spy.text = ("The same amounts on the same days in the S&P 500 fund SPY, dividends reinvested, would be %s now. "
                         "Your line shows shares only: the dividends you collected are not in it." % h["spy_s"]) if h["spy_s"] else ""
        self.rows_panel.items = d["rows"]
        self.weights = d["weights"]
        self.risk_button.visible = bool(self.weights)
        self.years_panel.items = d["years"]
        self.years_box.visible = bool(d["years"])

    # ---- changing the ledger
    def side_click(self, event):
        self.side = event.currentTarget.getAttribute("data-side")
        self.side_buy.classes["on"], self.side_sell.classes["on"] = self.side == "buy", self.side == "sell"

    def _keep(self, trades):
        """Save new trades: on the server for members, in this browser for guests. True when saved; else the error is shown."""
        rows = [{k: t.get(k) for k in KEYS} for t in trades]
        r: dict = {}
        if self.member:
            r = dict(anvil.server.call("add_trades", rows))
        else:
            kept = self._kept()
            r = dict(anvil.server.call("check_trades", kept + rows))
            if r.get("ok") and r["problems"]:
                r = {"ok": False, "error": r["problems"][0]}
            if r.get("ok"):
                good = [{k: t[k] for k in KEYS} for t in list(r["trades"])]
                state.save_json("ledger-trades", good)
                if len(self._kept()) != len(good):
                    r = {"ok": False, "error": "This browser doesn't let pages keep anything (private window?). Create an account to save trades."}
        self.form_error.visible = not r.get("ok")
        self.form_error.text = str(r.get("error") or "")
        return bool(r.get("ok"))

    @handle("symbol_box", "pressed_enter")
    @handle("shares_box", "pressed_enter")
    @handle("price_box", "pressed_enter")
    @handle("fee_box", "pressed_enter")
    @handle("add_button", "click")
    def add_button_click(self, **event_args):
        day = getattr(anvil.js.get_dom_node(self.date_in), "value")
        if not day:
            self.form_error.text, self.form_error.visible = "Pick the day of the trade.", True
            return
        if self._keep([{"symbol": self.symbol_box.text, "side": self.side, "shares": self.shares_box.text, "price": self.price_box.text,
                        "fee": self.fee_box.text, "date": day}]):
            state.toast("Trade added", "ok")
            self.symbol_box.text = self.shares_box.text = self.price_box.text = self.fee_box.text = ""
            self._load()
            state.focus(self.symbol_box)

    def _delete(self, item, **event_args):
        if not confirm("Delete the %s of %s %s on %s?" % (item["side"], item["shares_s"], item["symbol"], item["date"]), title="Delete trade",
                       buttons=[("Cancel", False), ("Delete", True)], role="app-dialog"):
            return
        if self.member:
            if state.call("delete_trade", item["id"]) is None:
                return
        else:
            kept = self._kept()
            for i, t in enumerate(kept):
                if all(t.get(k) == item.get(k) for k in KEYS):
                    del kept[i]
                    break
            state.save_json("ledger-trades", kept)
        state.toast("Trade deleted", "ok")
        self._load()

    @handle("own_button", "click")
    def own_button_click(self, **event_args):
        form = window.document.getElementById("ho-form")
        if form:
            form.scrollIntoView({"block": "center"})
        state.focus(self.symbol_box)

    @handle("move_button", "click")
    def move_button_click(self, **event_args):
        if self._keep(self._kept()):
            state.save_json("ledger-trades", [])
            state.toast("Your trades are in your account now", "ok")
            self._load()
        else:
            state.toast(self.form_error.text, "error")

    @handle("import_button", "click")
    def import_button_click(self, **event_args):
        trades = alert(ImportDialog(), buttons=[], role="app-dialog")
        if not trades:
            return
        if self._keep(trades):
            state.toast("Added " + state.plural(len(trades), "trade"), "ok")
            self._load()
        else:
            state.toast(self.form_error.text, "error")

    @handle("export_button", "click")
    def export_button_click(self, **event_args):
        anvil.media.download(BlobMedia("text/csv", self.csv.encode("utf-8"), name="ticker-desk-trades.csv"))

    @handle("base_drop", "change")
    def base_drop_change(self, **event_args):
        state.save_json("ledger-base", self.base_drop.selected_value)
        self._load()

    @handle("risk_button", "click")
    def risk_button_click(self, **event_args):
        state.save_json("risk-holdings", [list(w) for w in self.weights])
        router.go("risk")


def _nice(iso):
    return "%s %s" % (state.short_date(iso), iso[:4])
