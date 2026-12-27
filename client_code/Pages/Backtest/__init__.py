from anvil import *
from anvil.js import window

from ._anvil_designer import BacktestTemplate
from ... import router, state, terminal

# Mirrors server_code/Quant.py STRATEGIES (labels and defaults; the server checks the ranges).
STRATEGIES = [
    ("sma_cross", "Moving-average crossover", ("Fast average (days)", 50), ("Slow average (days)", 200),
     "Long while the fast average is above the slow one, in cash otherwise."),
    ("rsi_revert", "RSI mean reversion", ("Buy below RSI", 30), ("Sell above RSI", 70),
     "Buy when the 14-day RSI closes below the first level, sell above the second."),
    ("momentum", "Time-series momentum", ("Look-back (days)", 126), ("Skip recent (days)", 21),
     "Long while the return over the look-back (skipping the most recent days) is positive."),
    ("bollinger", "Bollinger bounce", ("Window (days)", 20), ("Band width (x0.1 sd)", 20),
     "Buy on a close below the lower band, sell back at the middle band."),
    ("breakout", "Donchian breakout", ("Entry high (days)", 55), ("Exit low (days)", 20),
     "Buy on a close above the recent high, sell on a close below the recent low."),
]
SPEC = {s[0]: s for s in STRATEGIES}
YEARS = [1, 3, 5, 10, 30]


class Backtest(BacktestTemplate):
    """#backtest[/SYMBOL[/strategy]] (BT): run a trading rule over daily closes and compare it with buy and hold.
    Members can save a run's settings and headline numbers (Desk.save_backtest) and run it again later."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.sym = (args[0] if args else terminal.last_symbol()).upper()
        strategy = args[1] if len(args) > 1 and args[1] in SPEC else "sma_cross"
        self.years = 5
        self.last = None
        self.strategy_drop.items = [(s[1], s[0]) for s in STRATEGIES]
        self.strategy_drop.selected_value = strategy
        self.symbol_box.text = self.sym
        for box, label in ((self.symbol_box, "Symbol"), (self.strategy_drop, "Rule"), (self.a_box, None),
                           (self.b_box, None), (self.cost_box, "Costs per trade, in basis points")):
            if label:
                state.set_control_attr(box, "aria-label", label)
        state.set_control_attr(self.symbol_box, "autocapitalize", "characters")
        for box in (self.a_box, self.b_box, self.cost_box):
            state.set_control_attr(box, "inputmode", "decimal")
        self.runs_panel.add_event_handler("x-open", self._open_run)
        self.runs_panel.add_event_handler("x-delete", self._delete_run)
        self.results.visible = False
        member = bool(state.me())
        self.saved_box.visible = member
        self.guest_hint.visible = not member
        self.save_button.visible = member
        self._strategy_changed(defaults=True)
        self._show_years()
        if member:
            self._load_runs()
        if args:
            self.run_button_click()

    # ---- form
    def _strategy_changed(self, defaults):
        s = SPEC[self.strategy_drop.selected_value]
        self.a_label.text, self.b_label.text = s[2][0], s[3][0]
        state.set_control_attr(self.a_box, "aria-label", s[2][0])
        state.set_control_attr(self.b_box, "aria-label", s[3][0])
        if defaults:
            self.a_box.text, self.b_box.text = str(s[2][1]), str(s[3][1])
        self.rule.text = s[4]

    @handle("strategy_drop", "change")
    def strategy_drop_change(self, **event_args):
        self._strategy_changed(defaults=True)

    def _show_years(self):
        for y, el in zip(YEARS, (self.y_1, self.y_3, self.y_5, self.y_10, self.y_30)):
            el.classes["on"] = y == self.years
            state.set_attr(el, "aria-pressed", "true" if y == self.years else "false")

    def years_click(self, event):
        self.years = int(event.currentTarget.getAttribute("data-years"))
        self._show_years()

    @handle("symbol_box", "pressed_enter")
    def symbol_box_pressed_enter(self, **event_args):
        self.run_button_click()

    @handle("cost_box", "pressed_enter")
    def cost_box_pressed_enter(self, **event_args):
        self.run_button_click()

    # ---- run
    @handle("run_button", "click")
    def run_button_click(self, **event_args):
        sym = (self.symbol_box.text or "").strip().upper()
        if not terminal.is_symbol(sym):
            state.toast("Type a symbol to test, like NVDA or SPY.", "error")
            return
        strategy = self.strategy_drop.selected_value
        a, b, cost = _number(self.a_box.text), _number(self.b_box.text), _number(self.cost_box.text)
        if a is None or b is None:
            state.toast("The rule's two settings must be numbers.", "error")
            return
        if cost is None:
            state.toast("Costs must be a number of basis points (0 to 100).", "error")
            return
        self.run_button.enabled, self.run_button.text = False, "Running..."
        try:
            d = state.call("run_backtest", sym, strategy, a, b, self.years, cost)
        finally:
            self.run_button.enabled, self.run_button.text = True, "Run backtest"
        if not d:
            return
        self.sym = sym
        terminal.set_last_symbol(sym)
        self.last = d
        self._show(d)

    def _show(self, d):
        self.intro.visible = False
        self.results.visible = True
        self.result_title.text = "%s · %s" % (d["symbol"], d["strategy_name"])
        state.heading(self.result_title, 2)
        self.result_sub.text = "%s %s to %s, %s costs per trade. %s now." % (
            d["rule"], d["start"], d["end"], "%g bp" % d["cost"], "In the market" if d["in_market"] else "In cash")
        self.stale_note.visible = bool(d.get("stale"))
        self.stale_note.text = "The price feed was slow: this uses an older copy of the prices."
        wide = window.innerWidth > 1240  # the charts stand beside the honesty lines then
        label = "%s growth of 1, rule against buy and hold" % d["symbol"]
        self.equity_chart.set_all(d["curve_json"], {"from": [["s", "Rule", "brand"], ["b", "Buy and hold", "muted"]], "height": 420 if wide else 280}, "", label)
        self.dd_chart.set_all(d["curve_json"], {"from": [["dd", "Drawdown", "down"]], "mode": "dd", "height": 260 if wide else 170}, "",
                              "%s drawdowns of the rule" % d["symbol"])
        self.honest_panel.items = d.get("honest") or []
        self.tries.text = _tries(d)
        self.table_panel.items = d["table"]
        trades = d["trades"]
        self.trades_panel.items = trades
        n = d["trade_count"]
        self.trades_title.text = "Trades (%d)" % n
        self.trades_note.visible = n == 0 or n > len(trades)
        self.trades_note.text = ("No trades: the rule never gave a buy signal in this period." if n == 0 else
                                 "Showing the latest %d of %d trades." % (len(trades), n))
        self.save_button.enabled = True

    # ---- saved runs
    def _load_runs(self):
        runs = state.call_quiet("list_backtests") or []
        self.runs_panel.items = runs
        self.runs_note.visible = not runs

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        d = self.last
        if not d:
            return
        r = state.call("save_backtest", d["symbol"], d["strategy"], d["a"], d["b"], d["years"], d["cost"], d["raw"])
        if r:
            self.save_button.enabled = False
            state.toast("Run saved", "ok")
            self._load_runs()

    def _open_run(self, run, **event_args):
        self.symbol_box.text = run["symbol"]
        self.strategy_drop.selected_value = run["strategy"]
        self._strategy_changed(defaults=False)
        self.a_box.text, self.b_box.text = "%g" % run["a"], "%g" % run["b"]
        self.cost_box.text = "%g" % run["cost"]
        self.years = run["years"] if run["years"] in YEARS else 5
        self._show_years()
        self.run_button_click()

    def _delete_run(self, run, **event_args):
        if not confirm("Delete the saved run %s, %s?" % (run["symbol"], run["strategy_name"])):
            return
        if state.call("delete_backtest", run["id"]) is not None:
            state.toast("Run deleted", "ok")
            self._load_runs()


def _tries(d):
    """How many different settings this browser has tried on this symbol, and what that alone does to the odds."""
    all_ = state.load_json("bt-tries", {})
    all_ = all_ if isinstance(all_, dict) else {}
    seen = all_.get(d["symbol"])
    seen = [str(x) for x in seen] if isinstance(seen, list) else []
    key = "%s/%g/%g/%s" % (d["strategy"], d["a"], d["b"], d["years"])
    if key not in seen:
        seen = (seen + [key])[-400:]
        all_[d["symbol"]] = seen
        state.save_json("bt-tries", all_)
    n = len(seen)
    if n == 1:
        return "This is the first test you ran on %s in this browser. Every further one makes a lucky winner more likely: with 14 useless rules the chance that at least one looks good at the usual 1 in 20 level is already about half." % d["symbol"]
    return ("You have tried %d different rules or settings on %s in this browser. If none of them had any skill, the chance that at least one still looks good at the usual 1 in 20 level "
            "would be about %d%% (counted as if the tests were unrelated)." % (n, d["symbol"], min(99, round((1 - 0.95 ** n) * 100))))


def _number(text):
    try:
        v = float(str(text or "").strip().replace(",", "."))
    except ValueError:
        return None
    return v if v == v else None
