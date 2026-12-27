from anvil import *
import anvil.js
import anvil.server
from anvil.js import window

from ._anvil_designer import ChartTemplate
from ... import router, state, td, terminal
from ...Dialogs.FilingDialog import FilingDialog, register_for
from ...Dialogs.SnapDialog import SnapDialog

RANGES = ["1D", "5D", "1M", "6M", "YTD", "1Y", "5Y", "MAX"]
DEFAULT_OPTS = {"style": "candle", "sma20": False, "sma50": True, "sma200": False, "bb": False, "rsi": False, "vol": True}


class Chart(ChartTemplate):
    """#chart/SYMBOL[/RANGE[/COMPARE]] (GP): the price chart with studies, the quote header, key numbers, the member's
    dated notes (flags on the chart) and the latest headlines. COMPARE = "AMD,INTC": up to six symbols on one scale. The chart's settings (style, studies) are kept in this browser."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.sym = (args[0] if args else terminal.last_symbol()).upper()
        self.rng = args[1].upper() if len(args) > 1 and args[1].upper() in RANGES else "1Y"
        self.cmp = [s for s in (args[2].upper().split(",") if len(args) > 2 else []) if s and s != self.sym]
        self.marks, self.trade_marks, self.trades_text = [], [], ""
        self.data, self.lines = None, None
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
        self.multi_view.visible = self.compare_table.visible = False
        self.compare_panel.add_event_handler("x-remove", self._drop_compare)
        self.notes_panel.add_event_handler("x-delete", self._delete_note)
        self.note_form.visible = bool(state.me())
        self.notes_guest.visible = not state.me()
        state.set_control_attr(self.note_box, "aria-label", "A note on %s" % self.sym)
        state.set_control_attr(self.note_box, "maxlength", 1000)
        self.quotes_panel.add_event_handler("x-delete", self._unpin)
        self.pin_button.visible = bool(state.me())
        where = register_for(self.sym)
        self.filing_where.visible = bool(where)
        if where:
            state.set_attr(self.filing_link, "href", where[0])
            state.set_text(self.filing_link, "%s in %s" % (self.sym, where[1]) if where[2] else where[1])
            state.set_text(self.filing_site, "(the filings themselves, from the company)")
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
        self.asof.text = ("Older copy, the feed is slow · " if d.get("stale") else "") + "price from " + (h.get("age_s") or "an unknown time") + " · " + (h.get("src_s") or "")
        state.set_attr(self.asof, "title", h.get("src_long") or "")
        self.clear_compare.visible = bool(self.cmp)
        self._draw()
        if self.cmp:
            self._compare()

    def _compare(self):
        c = anvil.server.call("get_compare", [self.sym] + self.cmp, self.rng)
        ok = bool(c.get("ok"))
        self.price_view.visible, self.multi_view.visible, self.compare_table.visible = not ok, ok, ok
        state.set_attr(self.main_box, "data-compare", "1" if ok else "0")
        if not ok:
            state.toast(c.get("error") or "These can't be compared right now.", "error")
            return
        self.lines = c
        names = " vs ".join(c["symbols"])
        self.multi.set_all(c["lines_json"], {}, "", "%s, percent change over %s. The table below has the numbers." % (names, _range_words(self.rng)))
        self.compare_panel.items = c["rows"]
        self.period.text = "%% change over %s, from the first moment all of them have a price. %s" % (_range_words(self.rng), c["note"])

    def _draw(self):
        d = self.data
        if not d:
            return
        opts = td.price_options(d, self.opts, self.marks + self.trade_marks)
        label = "%s price chart, %s, %s over the period" % (d["symbol"], d["range"], d["period_s"])
        self.chart.set_all(d["series_json"], opts, "", label)
        if not self.cmp:
            self.period.text = "%s over %s: %s%s" % (self.sym, _range_words(d["range"]), d["period_s"], self.trades_text)

    def _load_trades(self):
        """The visitor's own buys and sells of this symbol (from Holdings) as marks on the chart, and in words under it."""
        if state.me():
            rows = list(state.call_quiet("my_trades", self.sym) or [])
        else:
            kept = state.load_json("ledger-trades", [])
            rows = [t for t in kept if isinstance(t, dict) and t.get("symbol") == self.sym] if isinstance(kept, list) else []
        if not rows:
            return
        rows.sort(key=lambda t: str(t["date"]))
        said = []
        for t in rows:
            what = "%s %s on %s %s" % ("bought" if t["side"] == "buy" else "sold", t.get("shares_s") or "%g" % t["shares"],
                                       state.short_date(t["date"]), t["date"][:4])
            said.append(what)
            # the end of that day, so the mark lands on the day's own bar
            self.trade_marks.append([window.Date.parse(t["date"]) / 1000 + 82800, "You " + what, t["side"]])
        self.trades_text = "\nYour trades: %s%s." % ("%d earlier, " % (len(said) - 4) if len(said) > 4 else "", ", ".join(said[-4:]))
        self._draw()

    def _load_side(self, *args):
        self._load_trades()
        if state.me():
            syms = state.call_quiet("watch_symbols") or []
            self._watching = self.sym in list(syms)
            self._show_notes(state.call_quiet("ticker_notes", self.sym) or [])
            self._load_quotes()
        self._open_part()
        if state.store_get("open-notes") == self.sym:  # came here with "NVDA NOTE" or from the watchlist
            state.store_set("open-notes", "")
            box = window.document.getElementById("ch-notes")
            if box:
                box.scrollIntoView({"block": "center"})
            if state.me():
                state.focus(self.note_box)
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

    # ---- pictures, layouts, filings
    def _open_part(self):
        """Came here with NVDA SNAP or NVDA FIL: open that part."""
        if state.store_get("open-filings") == self.sym:
            state.store_set("open-filings", "")
            box = window.document.getElementById("ch-filings")
            if box:
                box.classList.add("td-flash")
                box.scrollIntoView({"block": "center"})
        if state.store_get("open-snap") == self.sym:
            state.store_set("open-snap", "")
            self.snap_button_click()

    def panes(self):
        """This screen as a layout pane (SAVE name): symbol, range and studies; never notes or trades."""
        if not self.data:
            return []
        if self.cmp:
            return [{"k": "vs", "s": ",".join([self.sym] + self.cmp), "r": self.rng}]
        o = self.opts
        return [{"k": "chart", "s": self.sym, "r": self.rng, "o": ",".join([str(o["style"])] + [k for k in ("sma20", "sma50", "sma200", "bb", "rsi", "vol") if o.get(k)])}]

    @handle("snap_button", "click")
    def snap_button_click(self, **event_args):
        if not self.data:
            state.toast("There is no chart to take a picture of.", "error")
            return
        alert(SnapDialog(data=self.data, opts=self.opts, lines=self.lines if self.cmp else None), buttons=[], large=True, role="app-dialog")

    def _load_quotes(self):
        self.quotes_panel.items = state.call_quiet("filing_quotes", self.sym) or []

    @handle("pin_button", "click")
    def pin_button_click(self, **event_args):
        if alert(FilingDialog(symbol=self.sym), buttons=[], role="app-dialog"):
            state.toast("Quote pinned", "ok")
            self._load_quotes()

    def _unpin(self, item, **event_args):
        if confirm("Take this quote away? The filing itself is not touched.", title="Delete quote", buttons=[("Cancel", False), ("Delete", True)], role="app-dialog"):
            if state.call("filing_unpin", item["id"]) is not None:
                self._load_quotes()

    # ---- notes
    def _show_notes(self, notes):
        self.notes_panel.items = notes
        self.marks = [[window.Date.parse(n["created"]) / 1000, "%s: %s" % (state.short_date(n["created"]), n["text"][:120])] for n in notes]
        if self.marks:
            self._draw()

    @handle("note_button", "click")
    def note_button_click(self, **event_args):
        r = state.call("add_note", self.sym, self.note_box.text or "")
        if r:
            self.note_box.text = ""
            state.toast("Note saved", "ok")
            self._show_notes(state.call_quiet("ticker_notes", self.sym) or [])

    def _delete_note(self, item, **event_args):
        if confirm("Delete this note? It can't be brought back.", title="Delete note", buttons=[("Cancel", False), ("Delete", True)]):
            if state.call("delete_note", item["id"]) is not None:
                self.marks = []
                self._show_notes(state.call_quiet("ticker_notes", self.sym) or [])
                self._draw()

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
        router.go("chart", self.sym, rng, ",".join(self.cmp))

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
        typed = [w for w in (self.compare_box.text or "").upper().replace(",", " ").split() if w != "VS"]
        if not typed or not all(terminal.is_symbol(w) for w in typed):
            state.toast("Type one or more symbols to compare with, like AMD ^GSPC.", "error")
            return
        every = self.cmp + [w for w in dict.fromkeys(typed) if w not in self.cmp and w != self.sym]
        if len(every) > terminal.COMPARE_MAX - 1:
            state.toast("Up to %d symbols on one chart." % terminal.COMPARE_MAX, "error")
            return
        router.go("chart", self.sym, self.rng, ",".join(every))

    def _drop_compare(self, symbol, **event_args):
        router.go("chart", self.sym, self.rng, ",".join([s for s in self.cmp if s != symbol]))

    @handle("clear_compare", "click")
    def clear_compare_click(self, **event_args):
        router.go("chart", self.sym, self.rng)


def _range_words(rng):
    return {"1D": "the day", "5D": "five days", "1M": "a month", "6M": "six months", "YTD": "the year so far",
            "1Y": "a year", "5Y": "five years", "MAX": "its whole history"}.get(rng, rng)
