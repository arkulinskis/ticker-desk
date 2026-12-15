from anvil import *

from ._anvil_designer import RiskTemplate
from ... import state
from ...Dialogs.NamePrompt import NamePrompt

DEFAULT = [["SPY", 60], ["AGG", 40]]


class Risk(RiskTemplate):
    """#risk (PORT): a portfolio of up to 12 holdings -> risk numbers, charts, contributions, stress tests.
    Model portfolios for everyone; members save their own (Desk.save_portfolio). The holdings being edited are kept
    in this browser between visits."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.years = 3
        self.editing_name = ""
        self.editing = None  # the member's own portfolio being edited (its id), or None
        saved = state.load_json("risk-holdings", None)
        self._set_holdings(saved if isinstance(saved, list) and saved else DEFAULT)
        state.set_control_attr(self.notional_box, "aria-label", "Portfolio value in dollars")
        state.set_control_attr(self.notional_box, "inputmode", "decimal")
        self.holdings_panel.add_event_handler("x-remove", self._remove_holding)
        self.holdings_panel.add_event_handler("x-run", self._run_from_row)
        self.models_panel.add_event_handler("x-pick", self._pick)
        self.mine_panel.add_event_handler("x-pick", self._pick)
        self.mine_panel.add_event_handler("x-delete", self._delete)
        self.results.visible = False
        member = bool(state.me())
        self.mine_box.visible = member
        self.save_button.visible = member
        self.guest_hint.visible = not member
        self._show_years()
        self._load_portfolios()
        self.run_button_click()  # show the starting mix analysed straight away

    # ---- holdings editor
    def _set_holdings(self, rows):
        items = []
        for h in rows[:12]:
            try:
                items.append({"symbol": str(h[0]), "weight": "%g" % float(h[1])})
            except (TypeError, ValueError, IndexError):
                continue
        self.holdings_panel.items = items or [{"symbol": "", "weight": ""}]

    def _holdings(self):
        """[[SYM, weight], ...] from the editor, or an error sentence."""
        out = []
        for it in self.holdings_panel.items:
            sym = (it.get("symbol") or "").strip().upper()
            w = (it.get("weight") or "").strip().replace(",", ".")
            if not sym and not w:
                continue
            if not sym:
                return "One holding has a weight but no symbol."
            try:
                wv = float(w)
            except ValueError:
                return "The weight for %s must be a number." % sym
            if not wv > 0:
                return "The weight for %s must be more than 0." % sym
            out.append([sym, wv])
        if not out:
            return "Add at least one holding."
        return out

    @handle("add_button", "click")
    def add_button_click(self, **event_args):
        items = list(self.holdings_panel.items)
        if len(items) >= 12:
            state.toast("Up to 12 holdings at a time.", "error")
            return
        self.holdings_panel.items = items + [{"symbol": "", "weight": ""}]
        boxes = self.holdings_panel.get_components()
        if boxes:
            box = getattr(boxes[-1], "symbol_box", None)
            if box is not None:
                state.focus(box)

    def _remove_holding(self, item, **event_args):
        items = [i for i in self.holdings_panel.items if i is not item]
        self.holdings_panel.items = items or [{"symbol": "", "weight": ""}]

    def _run_from_row(self, **event_args):
        self.run_button_click()

    def _show_years(self):
        for y, el in ((1, self.y_1), (3, self.y_3), (5, self.y_5)):
            el.classes["on"] = y == self.years
            state.set_attr(el, "aria-pressed", "true" if y == self.years else "false")

    def years_click(self, event):
        self.years = int(event.currentTarget.getAttribute("data-years"))
        self._show_years()

    # ---- portfolios
    def _load_portfolios(self):
        d = state.call_quiet("list_portfolios") or {}
        self.models_panel.items = d.get("models") or []
        mine = d.get("mine") or []
        self.mine_panel.items = mine
        self.mine_note.visible = not mine

    def _pick(self, portfolio, **event_args):
        self._set_holdings(portfolio["holdings"] or [])
        self.editing = portfolio["id"] if portfolio.get("mine") else None
        self.editing_name = portfolio["name"]
        self.run_button_click()

    def _delete(self, portfolio, **event_args):
        if not confirm("Delete the portfolio \u201c%s\u201d?" % portfolio["name"]):
            return
        if state.call("delete_portfolio", portfolio["id"]) is not None:
            if self.editing == portfolio["id"]:
                self.editing = None
            state.toast("Portfolio deleted", "ok")
            self._load_portfolios()

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        h = self._holdings()
        if isinstance(h, str):
            state.toast(h, "error")
            return
        name = alert(NamePrompt(title="Save portfolio", label="Name", value=self.editing_name if self.editing else ""),
                     buttons=[], role="app-dialog")
        if not name:
            return
        r = state.call("save_portfolio", name, h, self.editing)
        if r:
            self.editing = r["portfolio"]["id"]
            self.editing_name = r["portfolio"]["name"]
            state.toast("Saved \u201c%s\u201d" % r["portfolio"]["name"], "ok")
            self._load_portfolios()

    # ---- analyze
    @handle("notional_box", "pressed_enter")
    def notional_box_pressed_enter(self, **event_args):
        self.run_button_click()

    @handle("run_button", "click")
    def run_button_click(self, **event_args):
        h = self._holdings()
        if isinstance(h, str):
            state.toast(h, "error")
            return
        try:
            notional = float((self.notional_box.text or "").replace(",", "").replace("$", "").strip())
        except ValueError:
            state.toast("The portfolio value must be a number.", "error")
            return
        state.save_json("risk-holdings", h)
        self.run_button.enabled, self.run_button.text = False, "Analyzing..."
        try:
            d = state.call("run_risk", h, self.years, notional)
        finally:
            self.run_button.enabled, self.run_button.text = True, "Analyze"
        if d:
            self._show(d)

    def _show(self, d):
        self.intro.visible = False
        self.results.visible = True
        self.result_sub.text = "%s, %s to %s (%d trading days). Money figures are for %s." % (
            ", ".join("%s %s" % (w[0], _pct(w[1])) for w in d["weights"]), d["start"], d["end"], d["days"], d["notional_s"])
        self.stale_note.visible = bool(d.get("stale"))
        self.stale_note.text = "The price feed was slow: this uses an older copy of the prices."
        self.cards_panel.items = d["cards"]
        self.curve_chart.set_all(d["curve_json"], {"from": [["s", "Portfolio", "brand"], ["b", "S&P 500", "muted"]]}, "",
                                 "Portfolio growth of 1 against the S&P 500")
        self.dd_chart.set_all(d["curve_json"], {"from": [["dd", "Drawdown", "down"]], "mode": "dd", "height": 170}, "",
                              "Portfolio drawdowns")
        self.holdings_out_panel.items = d["holdings"]
        self.scenarios_panel.items = d["scenarios"]
        self.scenarios_note.visible = not d["scenarios"]
        self.worst_panel.items = [{"name": w["date"], "port_s": w["port_s"], "bench_s": w["bench_s"], "tone": "down"}
                                  for w in d["worst"]]
        self.heat_chart.data = d["corr"]
        self.heat_chart.label = "Correlation of daily returns between the holdings"
        self.table_panel.items = d["table"]


def _pct(w):
    return "%g%%" % round(w * 100, 1)
