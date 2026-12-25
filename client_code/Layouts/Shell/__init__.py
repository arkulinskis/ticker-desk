import datetime

from anvil import *
import anvil.js
from anvil.js import window

from ._anvil_designer import ShellTemplate
from ... import auth, router, state, td, terminal

THEMES = ["auto", "light", "dark"]


class Shell(ShellTemplate):
    """The frame around every page: the command line (with suggestions and history), the main menu, the account menu,
    the function-key strip with New York's clock, the footer and the phone tab bar.
    Pages use it with <anvil-form layout="Ticker_Desk.Layouts.Shell">.

    Anvil keeps ONE Shell while pages come and go (open_form only swaps the "content" slot when the layout matches),
    so everything that depends on who is signed in or which page is open is drawn in refresh(), which router.show()
    calls after every page change. Never only in __init__.

    Typing anywhere (outside a field) starts a command, like a terminal keyboard: the first key focuses the command line."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.copyright_label.text = "© %d Ticker Desk" % datetime.date.today().year
        self._outside = anvil.js.report_exceptions(self._close_menu_outside)
        self._keys = anvil.js.report_exceptions(self._key)
        self._left = anvil.js.report_exceptions(self._leave_cmd)
        self._cmd_keys = anvil.js.report_exceptions(self._cmd_key)
        self._sel, self._hist = -1, -1
        self.suggest_box.visible = False
        state.set_control_attr(self.cmd_box, "aria-label", "Command line: a ticker or a command")
        state.set_control_attr(self.cmd_box, "autocomplete", "off")
        state.set_control_attr(self.cmd_box, "spellcheck", "false")
        state.set_control_attr(self.cmd_box, "autocapitalize", "characters")
        state.set_control_attr(self.cmd_box, "enterkeyhint", "go")
        state.control(self.cmd_box).addEventListener("keydown", self._cmd_keys)
        self._tick = anvil.js.report_exceptions(self._clock)
        self._clock()
        window.setInterval(self._tick, 30000)
        self.refresh("")

    def refresh(self, page):
        me = state.me()
        self.classes.update({"signed-in": bool(me), "signed-out": not me})
        self.member_actions.visible = bool(me)
        self.guest_actions.visible = not me and page != "auth"
        self.menu.visible = False
        self.suggest_box.visible = False
        state.set_attr(self.brand, "href", "#markets" if me else "#landing")
        links = [{"page": p, "label": label, "icon": icon, "on": p == page} for p, label, icon in router.NAV]
        self.nav_panel.items = links
        self.tab_panel.items = links
        self.tab_profile.visible = bool(me)
        self.tab_signin.visible = not me
        self.tab_profile.classes["on"] = page in ("profile", "watch")
        sym = terminal.last_symbol()
        state.set_attr(self.key_gp, "href", router.href("chart", sym))
        state.set_attr(self.key_n, "href", router.href("news", sym))
        state.set_attr(self.key_bt, "href", router.href("backtest", sym))
        if me:
            self.avatar_button.text = state.initials(me.get("name"))
            self.menu_name.text = me.get("name") or ""
            self.menu_email.text = me.get("email") or ""
            self.admin_link.visible = bool(me.get("is_admin"))
        self._show_theme()

    def _clock(self, *args):
        c = td.ny_clock()
        if c and c.time:
            self.clock.text = "NY %s · %s" % (c.time, "open" if c.open else "closed")
            self.clock.role = ["td-clock", "td-open"] if c.open else ["td-clock"]
            state.set_attr(self.clock, "title", c.label)

    # ---- the command line
    def run(self, text):
        cmd = terminal.parse(text)
        self.suggest_box.visible = False
        self._sel, self._hist = -1, -1
        if cmd is None:
            return
        typed = text.strip()
        terminal.remember(typed.upper() if " " not in typed else typed)
        self.cmd_box.text = ""
        page, args = cmd
        if page == "watch-add":
            self._watch_add(args[0])
            return
        if page == "note":
            terminal.set_last_symbol(args[0])
            state.store_set("open-notes", args[0])
            page = "chart"
        if page in ("chart", "news", "backtest") and args:
            terminal.set_last_symbol(args[0])
        getattr(state.control(self.cmd_box), "blur")()
        router.go(page, *args)

    def _watch_add(self, sym):
        if not state.me():
            state.toast("Sign in to keep a watchlist.", "error")
            router.remember_after(router.href("watch"))
            router.go("auth")
            return
        r = state.call("add_watch", sym)
        if r:
            state.toast(("%s is on your watchlist" if r["added"] else "%s was already on your watchlist") % sym, "ok")
            if router.parse(window.location.hash)[0] == "watch":
                router.show()  # already looking at the watchlist: show the new row

    @handle("go_button", "click")
    def go_button_click(self, **event_args):
        self._enter()

    @handle("cmd_box", "pressed_enter")
    def cmd_box_pressed_enter(self, **event_args):
        self._enter()

    def _enter(self):
        items = list(self.suggest_panel.items or [])
        if self.suggest_box.visible and 0 <= self._sel < len(items):
            self.run(items[self._sel]["run"])
        else:
            self.run(self.cmd_box.text or "")

    @handle("cmd_box", "focus")
    def cmd_box_focus(self, **event_args):
        """Nothing typed yet: show the last commands and a few to try, so nobody has to know a code first."""
        if not (self.cmd_box.text or "").strip():
            self._sel = -1
            self.suggest_panel.items = [dict(i, on=False) for i in terminal.starters()]
            self.suggest_box.visible = True

    @handle("cmd_box", "lost_focus")
    def cmd_box_lost_focus(self, **event_args):
        window.setTimeout(self._left, 250)  # a click on a suggestion comes first

    def _leave_cmd(self, *args):
        active = window.document.activeElement
        if not (active and getattr(active, "closest", None) and active.closest(".td-cmd")):
            self.suggest_box.visible = False

    @handle("cmd_box", "change")
    def cmd_box_change(self, **event_args):
        self._hist = -1
        self._suggest()

    def _suggest(self):
        items = terminal.suggest(self.cmd_box.text or "")
        self._sel = -1
        self.suggest_panel.items = [dict(i, on=False) for i in items]
        self.suggest_box.visible = bool(items)

    def suggestion_picked(self, run):
        self.run(run)

    def _mark(self):
        self.suggest_panel.items = [dict(i, on=(k == self._sel)) for k, i in enumerate(self.suggest_panel.items or [])]

    def _cmd_key(self, event):
        key = getattr(event, "key", None)
        if key == "Escape":
            self.suggest_box.visible = False
            self.cmd_box.text = ""
            getattr(state.control(self.cmd_box), "blur")()
            return
        if key not in ("ArrowDown", "ArrowUp"):
            return
        items = list(self.suggest_panel.items or [])
        if self.suggest_box.visible and items and (key == "ArrowDown" or self._sel >= 0 or (self.cmd_box.text or "").strip()):
            event.preventDefault()
            step = 1 if key == "ArrowDown" else -1
            self._sel = max(-1, min(len(items) - 1, self._sel + step))
            self._mark()
            return
        hist = terminal.history()
        if (hist and key == "ArrowUp") or (key == "ArrowDown" and self._hist >= 0):
            event.preventDefault()
            self._hist = min(len(hist) - 1, self._hist + 1) if key == "ArrowUp" else self._hist - 1
            self.cmd_box.text = hist[self._hist] if 0 <= self._hist < len(hist) else ""

    # ---- account menu
    @handle("avatar_button", "click")
    def avatar_button_click(self, **event_args):
        self.menu.visible = not self.menu.visible

    def _close_menu_outside(self, event):
        target = event.target
        if not getattr(target, "closest", None):
            return
        if self.menu.visible and not target.closest(".anvil-role-avatar, .ui-menu .ui-seg"):
            self.menu.visible = False
        if self.suggest_box.visible and not target.closest(".td-cmd"):
            self.suggest_box.visible = False

    def _key(self, event):
        # Chrome autofill fires "keydown" as a plain Event with no key
        key = getattr(event, "key", None)
        if key == "Escape":
            self.menu.visible = False
            return
        if not key or event.ctrlKey or event.metaKey or event.altKey or event.defaultPrevented:
            return
        active = window.document.activeElement
        tag = str(getattr(active, "tagName", "") or "").upper()
        if tag in ("INPUT", "TEXTAREA", "SELECT", "BUTTON") or getattr(active, "isContentEditable", False):
            return
        if window.document.querySelector(".anvil-modal.in, .anvil-modal[style*='block'], #lk-root [role=dialog]"):
            return
        if key == "/" or (len(key) == 1 and key.isalnum()):
            event.preventDefault()
            getattr(state.control(self.cmd_box), "focus")()
            if key != "/":
                self.cmd_box.text = key.upper()
                self._suggest()

    @handle("", "show")
    def form_show(self, **event_args):
        window.document.addEventListener("click", self._outside, True)
        window.document.addEventListener("keydown", self._keys)

    @handle("", "hide")
    def form_hide(self, **event_args):
        window.document.removeEventListener("click", self._outside, True)
        window.document.removeEventListener("keydown", self._keys)

    def theme_click(self, event):
        state.set_theme(event.currentTarget.getAttribute("data-theme-set"))
        self._show_theme()

    def feedback_click(self, event):
        self.menu.visible = False
        state.feedback()

    def sign_out_click(self, event):
        auth.sign_out()
        state.toast("Signed out. See you soon!")
        router.go("landing")

    def _show_theme(self):
        t = state.theme()
        for name, el in zip(THEMES, [self.theme_auto, self.theme_light, self.theme_dark]):
            el.classes["on"] = name == t
