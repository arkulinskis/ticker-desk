from anvil import *
import anvil.js
from anvil.js import window

from ._anvil_designer import LayoutTemplate
from ... import router, screens, state, terminal


class Layout(LayoutTemplate):
    """#layout (LAY): the member's saved layouts and two examples. #layout/NAME: one of them. #layout/s/NAME/PANES: a shared one; the address itself
    holds the screens, so it needs no account and can carry nothing private. Changes to an own layout are saved at once."""

    whole_layout = True  # SAVE NAME here saves all screens, not one

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.name, self.mine, self.defs, self._timer = "", False, [], None
        self._tick = anvil.js.report_exceptions(self._refresh_quietly)
        self.panes_panel.add_event_handler("x-remove", self._remove)
        self.panes_panel.add_event_handler("x-first", self._first)
        self.mine_panel.add_event_handler("x-delete", self._delete)
        for box, name in ((self.add_box, "A command for the new screen"), (self.new_box, "A command for the first screen"), (self.name_box, "Name")):
            state.set_control_attr(box, "aria-label", name)
        state.set_control_attr(self.add_box, "autocapitalize", "characters")
        self.list_box.visible = self.open_box.visible = False
        if len(args) >= 3 and args[0] == "s":
            self.name, self.defs = " ".join(args[1].upper().split())[:24], screens.unpack(args[2])
            self._open()
        elif args:
            self._open_mine(" ".join(args[0].upper().split()))
        else:
            self._list()

    def leave(self):
        if self._timer is not None:
            window.clearInterval(self._timer)
            self._timer = None

    # ---- the list
    def _list(self, note=""):
        self.list_box.visible, self.open_box.visible = True, False
        self.list_note.text, self.list_note.visible = note, bool(note)
        member = bool(state.me())
        self.guest_note.visible, self.new_form.visible = not member, member
        mine = [dict(x) for x in (state.call("my_layouts") or [])] if member else []
        if member:
            terminal.set_layouts([x["name"] for x in mine])
        self.mine_panel.items = mine
        self.mine_box.visible = bool(mine)
        self.example_panel.items = [dict(x, example=True) for x in screens.EXAMPLES]

    @handle("new_box", "pressed_enter")
    @handle("new_button", "click")
    def new_button_click(self, **event_args):
        name = " ".join((self.name_box.text or "").upper().split())
        why, pane = terminal.name_problem(name), screens.from_command(self.new_box.text or "")
        if why or not pane:
            state.toast(why or "The first screen: a ticker, NVDA VS AMD, FX, NVDA N, or a few tickers for a list.", "error")
            return
        if name in terminal.layouts():
            state.toast("You already have a layout %s." % name, "error")
            return
        if state.call("save_layout", name, [pane]):
            terminal.set_layouts(terminal.layouts() + [name])
            router.go("layout", name)

    def _delete(self, item, **event_args):
        if confirm("Delete the layout %s?" % item["name"], title="Delete layout", buttons=[("Cancel", False), ("Delete", True)], role="app-dialog"):
            if state.call("delete_layout", item["name"]):
                self._list()

    # ---- one layout
    def _open_mine(self, name):
        rows = (state.call("my_layouts") or []) if state.me() else []
        hit = [x for x in rows if x["name"] == name]
        if not hit:
            self._list("You have no layout called %s." % name if state.me() else "Sign in to open your layout %s. Shared layouts open without an account through their link." % name)
            return
        self.name, self.mine, self.defs = name, True, [dict(p) for p in hit[0]["panes"]]
        self._open()

    def _open(self):
        self.list_box.visible, self.open_box.visible = False, True
        state.set_text(self.title, self.name or "Layout")
        self.kind_text.text = "Your layout. Type %s anywhere to open it." % self.name if self.mine else "A shared layout: live market screens, chosen by whoever sent the link."
        self.add_form.visible = self.mine
        self.keep_button.visible = not self.mine
        self._draw()
        if self._timer is None:
            self._timer = window.setInterval(self._tick, 120000)

    def _draw(self, quiet=False):
        if not self.defs:
            self.panes_panel.items = []
            self.note.text, self.note.visible = "There is no screen in this layout." if not self.mine else "No screens left. Add one below.", True
            return
        d = state.call_quiet("open_panes", self.defs) if quiet else state.call("open_panes", self.defs)
        if not d or not d.get("ok"):
            if not quiet:
                self.note.text, self.note.visible = "The screens couldn't load. Try again in a minute.", True
            return
        lost = d.get("dropped") or 0
        self.note.text, self.note.visible = "%s in this link can't be shown." % state.plural(lost, "screen"), bool(lost)
        self.defs = [{k: p.get(k) or "" for k in ("k", "s", "r", "o")} for p in d["panes"]]
        n = len(self.defs)
        self.panes_panel.items = [dict(p, i=i, count=n, edit=self.mine) for i, p in enumerate(d["panes"])]
        window.document.title = "%s \u00b7 %s" % (self.name or "Layout", router.APP_NAME)

    def _refresh_quietly(self, *args):
        if not window.document.hidden and not window.document.querySelector(".anvil-modal.in") and anvil.js.get_dom_node(self).isConnected:
            self._draw(quiet=True)

    def panes(self):
        return [dict(p) for p in self.defs]

    def _change(self, defs):
        if not defs:
            state.toast("A layout keeps at least one screen. Delete the layout in the list instead.", "error")
            return
        if state.call("save_layout", self.name, defs):
            self.defs = defs
            self._draw()

    def _remove(self, i, **event_args):
        self._change([p for k, p in enumerate(self.defs) if k != i])

    def _first(self, i, **event_args):
        self._change([self.defs[i]] + [p for k, p in enumerate(self.defs) if k != i])

    @handle("add_box", "pressed_enter")
    @handle("add_button", "click")
    def add_button_click(self, **event_args):
        pane = screens.from_command(self.add_box.text or "")
        if not pane:
            state.toast("Type a ticker, NVDA VS AMD, FX, NVDA N, or a few tickers for a list.", "error")
            return
        if len(self.defs) >= 6:
            state.toast("Six screens at most. Remove one first.", "error")
            return
        self.add_box.text = ""
        self._change(self.defs + [pane])

    @handle("share_button", "click")
    def share_button_click(self, **event_args):
        state.copy_text(router.full_address("layout", "s", self.name or "SHARED", screens.pack(self.defs)), "Link copied. It holds these screens and nothing else of yours.")

    @handle("keep_button", "click")
    def keep_button_click(self, **event_args):
        if not state.me():
            router.remember_after(window.location.hash)
            state.toast("Create a free account to keep it.")
            router.go("auth", "signup")
            return
        name = self.name
        if terminal.name_problem(name) or name in terminal.layouts():
            state.toast("Type SAVE and a new name to keep it: %s is taken." % (name or "this name"), "error")
            return
        if state.call("save_layout", name, self.defs):
            terminal.set_layouts(terminal.layouts() + [name])
            state.toast("Kept. Type %s to open it." % name, "ok")
            router.go("layout", name)
