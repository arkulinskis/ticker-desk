from anvil import *
import anvil.js
import anvil.server
from anvil.js import window

from ._anvil_designer import ChartTemplate
from ... import router, state, terminal

RANGES = ["1D", "5D", "1M", "6M", "YTD", "1Y", "5Y", "MAX"]
DEFAULT_OPTS = {"style": "candle", "sma20": False, "sma50": True, "sma200": False, "bb": False, "rsi": False, "vol": True}


class Chart(ChartTemplate):
    """#chart/SYMBOL[/RANGE[/COMPARE]] (GP): the price chart with studies, the quote header, key numbers and the
    latest headlines. The chart's settings (style, studies) are kept in this browser."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.sym = (args[0] if args else terminal.last_symbol()).upper()
        self.rng = args[1].upper() if len(args) > 1 and args[1].upper() in RANGES else "1Y"
        self.cmp = args[2].upper() if len(args) > 2 else ""
        self.data = None
        self.cmp_json = ""
        saved = state.load_json("chart-opts", {})
        self.opts = dict(DEFAULT_OPTS)
        if isinstance(saved, dict):
            for k in DEFAULT_OPTS:
                if k in saved and saved[k] is not None:
                    self.opts[k] = saved[k]
        self._watching = None
        self._later = anvil.js.report_exceptions(self._load_side)
        state.set_control_attr(self.compare_box, "aria-label", "Compare with another symbol")
        state.set_control_attr(self.compare_box, "autocapitalize", "characters")
        self.symbol.text = self.sym
        state.heading(self.symbol, 1)
        self.name.text = terminal.name_of(self.sym)
        for link, page in ((self.news_link, "news"), (self.bt_link, "backtest"), (self.news_fn, "news")):
            state.set_attr(link, "href", router.href(page, self.sym))
        state.set_attr(self.find_link, "href", router.href("find", self.sym))
        self.watch_button.visible = True
        self._show_controls()
        self._load()
        window.setTimeout(self._later, 40)

    # ---- loading
    def _load(self):
        d = anvil.server.call("get_chart", self.sym, self.rng)
        if not d.get("ok"):
            self.body.visible = False
            self.price_box.visible = False
            self.missing.visible = True
            self.missing_text.text = d.get("error") or "No prices for this symbol."
            return
        self.missing.visible = False
        self.body.visible = True
        self.price_box.visible = True
        terminal.set_last_symbol(self.sym)
        self.data = d
        h = d["head"]
        self.name.text = d["name"]
        self.where.text = " · ".join([x for x in (d["exchange"], d["kind"], d["ccy"]) if x])
        self.last.text = h["last_s"]
        self.chg.text = h["chg_s"]
        self.pct.text = "(%s)" % h["pct_s"]
        tone = "t-" + (h.get("tone") or "flat")
        self.chg.role = ["ch-chg", tone]
        self.pct.role = ["ch-chg", tone]
        self.asof.text = ("Older copy, the feed is slow · " if d.get("stale") else "") + "updated " + (state.ago(d["fetched"]) or "now")
        self.cmp_json = ""
        if self.cmp:
            c = anvil.server.call("get_chart", self.cmp, self.rng)
            if c.get("ok"):
                self.cmp_json = c["series_json"]
                self.compare_box.text = self.cmp
            else:
                state.toast(c.get("error") or "No prices for %s." % self.cmp, "error")
                self.cmp = ""
        self.clear_compare.visible = bool(self.cmp)
        self._draw()

    def _draw(self):
        d = self.data
        if not d:
            return
        o = self.opts
        sma = [p for p, k in ((20, "sma20"), (50, "sma50"), (200, "sma200")) if o.get(k)]
        meta = {"places": d["places"], "range": d["range"], "intraday": d["intraday"], "gmtoffset": d["gmtoffset"],
                "symbol": d["symbol"]}
        opts = {"style": o["style"], "sma": sma, "bb": o["bb"], "rsi": o["rsi"], "vol": o["vol"], "meta": meta,
                "compare_symbol": self.cmp}
        label = "%s price chart, %s, %s over the period" % (d["symbol"], d["range"], d["period_s"])
        self.chart.set_all(d["series_json"], opts, self.cmp_json, label)
        what = "%s vs %s" % (self.sym, self.cmp) if self.cmp else self.sym
        self.period.text = "%s over %s: %s%s" % (what, _range_words(d["range"]), d["period_s"],
                                                 " (compared as % change from the start)" if self.cmp else "")

    def _load_side(self, *args):
        if state.me():
            syms = state.call_quiet("watch_symbols") or []
            self._watching = self.sym in list(syms)
        self._show_watch()
        s = state.call_quiet("get_stats", self.sym)
        rows = (s or {}).get("rows") or []
        self.stats_panel.items = rows
        self.stats_note.visible = not rows
        self.stats_note.text = "" if rows else "Key numbers aren't available right now."
        n = state.call_quiet("get_news", self.sym)
        items = (n or {}).get("items") or []
        self.news_panel.items = items[:5]
        self.news_note.visible = not items
        self.news_note.text = "" if items else "No recent headlines for %s." % self.sym

    # ---- controls
    def _show_controls(self):
        for r, el in zip(RANGES, [self.r_1d, self.r_5d, self.r_1m, self.r_6m, self.r_ytd, self.r_1y, self.r_5y, self.r_max]):
            el.classes["on"] = r == self.rng
        self.st_candle.classes["on"] = self.opts["style"] == "candle"
        self.st_line.classes["on"] = self.opts["style"] == "line"
        for k, el in (("sma20", self.s_sma20), ("sma50", self.s_sma50), ("sma200", self.s_sma200), ("bb", self.s_bb),
                      ("rsi", self.s_rsi), ("vol", self.s_vol)):
            on = bool(self.opts.get(k))
            el.classes["on"] = on
            state.set_attr(el, "aria-pressed", "true" if on else "false")

    def _show_watch(self):
        if not state.me():
            self.watch_button.text = "Watch"
            self.watch_button.tooltip = "Sign in to keep a watchlist"
            return
        on = bool(self._watching)
        self.watch_button.text = "Watching" if on else "Watch"
        self.watch_button.role = ["btn", "btn-sm", "ic-star", "btn-on"] if on else ["btn", "btn-sm", "ic-star"]
        self.watch_button.tooltip = "Remove from your watchlist" if on else "Add to your watchlist"
        state.set_control_attr(self.watch_button, "aria-pressed", "true" if on else "false")

    def _save_opts(self):
        state.save_json("chart-opts", self.opts)
        self._show_controls()
        self._draw()

    def range_click(self, event):
        rng = event.currentTarget.getAttribute("data-range")
        router.go("chart", self.sym, rng, self.cmp)

    def style_click(self, event):
        self.opts["style"] = event.currentTarget.getAttribute("data-style")
        self._save_opts()

    def study_click(self, event):
        k = event.currentTarget.getAttribute("data-study")
        self.opts[k] = not self.opts.get(k)
        self._save_opts()

    @handle("watch_button", "click")
    def watch_button_click(self, **event_args):
        if not state.me():
            router.remember_after(router.href("chart", self.sym))
            router.go("auth")
            return
        if self._watching:
            r = state.call("remove_watch", self.sym)
            if r:
                self._watching = False
                state.toast("Removed %s from your watchlist" % self.sym, "ok")
        else:
            r = state.call("add_watch", self.sym)
            if r:
                self._watching = True
                state.toast("%s is on your watchlist" % self.sym, "ok")
        self._show_watch()

    @handle("compare_box", "pressed_enter")
    def compare_box_pressed_enter(self, **event_args):
        self.compare_button_click()

    @handle("compare_button", "click")
    def compare_button_click(self, **event_args):
        other = (self.compare_box.text or "").strip().upper()
        if not terminal.is_symbol(other):
            state.toast("Type a symbol to compare with, like AMD or ^GSPC.", "error")
            return
        router.go("chart", self.sym, self.rng, other)

    @handle("clear_compare", "click")
    def clear_compare_click(self, **event_args):
        router.go("chart", self.sym, self.rng)


def _range_words(rng):
    return {"1D": "the day", "5D": "five days", "1M": "a month", "6M": "six months", "YTD": "the year so far",
            "1Y": "a year", "5Y": "five years", "MAX": "its whole history"}.get(rng, rng)
