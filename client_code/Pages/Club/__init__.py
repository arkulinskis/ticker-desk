from anvil import *
import anvil.js
import anvil.server
from anvil.js import window

from ._anvil_designer import ClubTemplate
from ... import router, state
from ...Dialogs.DateDialog import DateDialog
from ...Dialogs.FilingDialog import FilingDialog
from ...Dialogs.PersonDialog import PersonDialog
from ...Dialogs.TextDialog import TextDialog

TABS = ["pitches", "notes", "dates", "filings", "people"]
SORRY = [("Cancel", False), ("Delete", True)]


class Club(ClubTemplate):
    """#club: the member's club rooms, opening one, joining by code (#club/join/CODE); visitors see a labelled example.
    #club/ID[/TAB]: a room. Everything comes from one call, club_room(); the server decides who reads what. While the page is open it asks again
    every minute, so two people working at once see each other's additions; the boxes somebody types in are never redrawn."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        self.id, self.tab, self.d, self._timer = None, "pitches", {}, None
        self.code = args[1].upper() if len(args) > 1 and args[0] == "join" else ""
        self.side = "buy"
        self._tick = anvil.js.report_exceptions(self._refresh_quietly)
        for box, name in ((self.room_name, "Name of the room"), (self.my_name, "Your name in the room"), (self.code_box, "Room code"), (self.join_name, "Your name in the room"),
                          (self.watch_box, "Symbols for the shared watchlist"), (self.p_symbol, "Symbol"), (self.p_reason, "Reason"), (self.n_symbol, "Symbol"), (self.n_text, "Note")):
            state.set_control_attr(box, "aria-label", name)
        for box in (self.watch_box, self.p_symbol, self.n_symbol, self.code_box):
            state.set_control_attr(box, "autocapitalize", "characters")
        for event, f in (("x-close-pitch", self._pitch_close), ("x-delete-pitch", self._pitch_delete)):
            self.pitch_panel.add_event_handler(event, f)
        for event, f in (("x-edit-note", self._note_edit), ("x-delete-note", self._note_delete)):
            self.note_panel.add_event_handler(event, f)
        for event, f in (("x-confirm-date", self._date_confirm), ("x-delete-date", self._date_delete)):
            self.date_panel.add_event_handler(event, f)
        self.filing_panel.add_event_handler("x-delete", self._filing_delete)
        self.people_panel.add_event_handler("x-person", self._person)
        self.watch_panel.add_event_handler("x-remove", self._watch_remove)
        self.lobby.visible = self.room.visible = False
        state.live(self.sub)
        if args and not self.code and state.me():
            self.id = args[0]
            self.tab = args[1] if len(args) > 1 and args[1] in TABS else "pitches"
            self._load()
            self._timer = window.setInterval(self._tick, 60000)
        else:
            if args and not self.code:  # a room's address, but nobody is signed in
                router.remember_after(window.location.hash)
            self._show_lobby()

    def leave(self):
        if self._timer is not None:
            window.clearInterval(self._timer)
            self._timer = None

    # ---------------------------------------------------------------- lobby
    def _show_lobby(self, problem=""):
        member = bool(state.me())
        self.lobby.visible, self.room.visible = True, False
        self.lobby_note.text, self.lobby_note.visible = problem, bool(problem)
        self.member_box.visible, self.guest_box.visible = member, not member
        self.rooms_box.visible = False
        self.join_step.visible = False
        if member:
            d = state.call("club_list") or {}
            rooms = d.get("rooms") or []
            self.rooms_panel.items = rooms
            self.rooms_box.visible = bool(rooms)
            self.my_name.text = self.join_name.text = d.get("my_name") or ""
            if self.code:
                self.code_box.text = self.code
                self.check_button_click()
        elif self.code:
            router.remember_after(window.location.hash)  # after signing in the invitation opens again
            self.guest_text.text = "You have an invitation to a club room. Create a free account or sign in, and it opens by itself."
        self.example_box.visible = not (member and self.rooms_box.visible)
        if self.example_box.visible:
            c = state.call_quiet("club_example") or {}
            rows = c.get("pitches") or []
            self.example_panel.items = rows
            self.example_note.text = ("Made-up people and pitches, at the real prices of those days. The index is %s." % c["index"]) if rows else "The example needs prices, and the feed has none right now."

    @handle("open_button", "click")
    def open_button_click(self, **event_args):
        r = state.call("club_create", self.room_name.text or "", self.my_name.text or "")
        if r:
            state.toast("The room is open", "ok")
            router.go("club", r["id"], "people")

    @handle("code_box", "pressed_enter")
    @handle("check_button", "click")
    def check_button_click(self, **event_args):
        r = state.call("club_peek", self.code_box.text or "")
        self.join_step.visible = bool(r)
        if not r:
            return
        if r["inside"]:
            router.go("club", r["inside"])
            return
        self.join_text.text = "This code opens %s, %s." % (r["name"], state.plural(r["people"], "person", "people"))
        self.join_name.text = r["my_name"]
        state.focus(self.join_name)

    @handle("join_name", "pressed_enter")
    @handle("join_button", "click")
    def join_button_click(self, **event_args):
        r = state.call("club_join", self.code_box.text or "", self.join_name.text or "")
        if r:
            state.toast("You are in", "ok")
            router.go("club", r["id"])

    # ---------------------------------------------------------------- the room
    def _load(self, quiet=False):
        d = state.call_quiet("club_room", self.id) if quiet else anvil.server.call("club_room", self.id)
        if d is None:
            return
        if not d.get("ok"):
            if not quiet:
                self._show_lobby(d.get("error") or "")
            else:  # removed meanwhile, or the room was deleted
                self.leave()
                self._show_lobby(d.get("error") or "")
            return
        self._show(d)

    def _refresh_quietly(self, *args):
        if window.document.hidden or window.document.querySelector(".anvil-modal.in") or not anvil.js.get_dom_node(self).isConnected:
            return
        self._load(quiet=True)

    def _show(self, d):
        self.d = d
        self.lobby.visible, self.room.visible = False, True
        state.set_text(self.title, d["name"])
        n = len(d["people"])
        self.sub.text = "%s. You are here as %s, %s.%s" % (state.plural(n, "person", "people"), d["my_name"], {"lead": "a lead", "member": "a member"}.get(d["role"], "alumni: you can read everything"),
                                                          " Some prices are older copies." if d["stale"] else "")
        self.invite_button.visible = d["lead"]
        self.invite_box.visible = self.invite_box.visible and d["lead"]
        if d["lead"]:
            self.code_text.text = d["code"]
        self.claim_box.visible = d["can_claim"]
        write = d["write"]
        for form in (self.pitch_form, self.note_form, self.watch_form, self.date_button, self.pin_button):
            form.visible = write
        extra = {"write": write, "lead": d["lead"], "my_name": d["my_name"]}
        self.pitch_panel.items = [dict(p, **extra) for p in d["pitches"]]
        self.pitch_empty.visible = not d["pitches"]
        self.score.text, self.score.visible = d["score"], bool(d["score"])
        self.note_panel.items = [dict(x, **extra) for x in d["notes"]]
        self.note_empty.visible = not d["notes"]
        self.date_panel.items = [dict(x, **extra) for x in d["dates"]]
        self.date_empty.visible = not d["dates"]
        self.filing_panel.items = [dict(x, show_symbol=True) for x in d["quotes"]]
        self.filing_empty.visible = not d["quotes"]
        self.people_panel.items = [dict(x, lead=d["lead"]) for x in d["people"]]
        self.events_panel.items = [{"k": state.long_date(e["created"]), "v": e["text"], "tone": ""} for e in d["events"]]
        self.watch_panel.items = d["watch"]
        self.watch_empty.visible = not d["watch"]
        self.delete_button.visible = d["lead"] and d["alone"]
        self.leave_button.visible = not d["alone"]
        self.index_note.text = "The index is %s. Returns include dividends, in each share's own currency. This is the club's own record, not investment advice." % d["index"]
        counts = {"pitches": len(d["pitches"]), "notes": len(d["notes"]), "dates": len(d["dates"]), "filings": len(d["quotes"]), "people": n}
        names = {"pitches": "Pitches", "notes": "Notes", "dates": "Results dates", "filings": "Filings", "people": "People"}
        for t, el in zip(TABS, self._tab_buttons()):
            state.set_text(el, "%s %d" % (names[t], counts[t]) if counts[t] else names[t])
        self._show_tab()

    def _tab_buttons(self):
        return [self.t_pitches, self.t_notes, self.t_dates, self.t_filings, self.t_people]

    def _show_tab(self):
        for t, el, box in zip(TABS, self._tab_buttons(), (self.pitches_box, self.notes_box, self.dates_box, self.filings_box, self.people_box)):
            on = t == self.tab
            box.visible = on
            el.classes["on"] = on
            state.set_attr(el, "aria-pressed", "true" if on else "false")

    def tab_click(self, event):
        self.tab = event.currentTarget.getAttribute("data-tab")
        router.replace("club", self.id, self.tab)
        self._show_tab()

    # ---- invitation, export, leaving
    @handle("invite_button", "click")
    def invite_button_click(self, **event_args):
        self.invite_box.visible = not self.invite_box.visible

    @handle("copy_link", "click")
    def copy_link_click(self, **event_args):
        state.copy_text(router.full_address("club", "join", self.d["code"]), "Invitation link copied")

    @handle("copy_code", "click")
    def copy_code_click(self, **event_args):
        state.copy_text(self.d["code"], "Code copied")

    @handle("new_code", "click")
    def new_code_click(self, **event_args):
        if confirm("Make a new code? The old code and link stop working. Everybody already in the room stays.", title="New code", buttons=[("Cancel", False), ("New code", True)], role="app-dialog"):
            if state.call("club_code_new", self.id):
                self._load()

    @handle("export_button", "click")
    def export_button_click(self, **event_args):
        state.download(anvil.server.call("club_export", self.id))

    @handle("claim_button", "click")
    def claim_button_click(self, **event_args):
        if state.call("club_claim", self.id):
            state.toast("You are a lead now", "ok")
            self._load()

    @handle("leave_button", "click")
    def leave_button_click(self, **event_args):
        r = alert("What you wrote stays with the club. Should your name stay on it? A lead can invite you back at any time.", title="Leave %s" % self.d["name"],
                  buttons=[("Cancel", None), ("Leave, take my name off", "forget"), ("Leave, keep my name", "keep")], role="app-dialog")
        if r and state.call("club_leave", self.id, r == "forget"):
            state.toast("You left the room")
            router.go("club")

    @handle("delete_button", "click")
    def delete_button_click(self, **event_args):
        r = alert(TextDialog(title="Delete the room", hint="Pitches, notes, dates and quotes go for good. Export them first if anybody may want them. Type the room's name to delete it.",
                             label="Name of the room", ok="Delete the room", short=True, most=60, send=lambda t: anvil.server.call("club_delete", self.id, t)), buttons=[], role="app-dialog")
        if r:
            state.toast("The room is deleted")
            router.go("club")

    # ---- pitches
    def side_click(self, event):
        self.side = event.currentTarget.getAttribute("data-side")
        for el, name in ((self.side_buy, "buy"), (self.side_avoid, "avoid")):
            el.classes["on"] = name == self.side
            state.set_attr(el, "aria-pressed", "true" if name == self.side else "false")

    @handle("p_button", "click")
    def p_button_click(self, **event_args):
        day = getattr(anvil.js.get_dom_node(self.p_day), "value") or None
        r = state.call("club_pitch_add", self.id, self.p_symbol.text or "", self.side, self.p_reason.text or "", day)
        if r:
            self.p_symbol.text = self.p_reason.text = ""
            setattr(anvil.js.get_dom_node(self.p_day), "value", "")
            state.toast("Pitch logged at %s" % r["pitch"]["price_s"], "ok")
            self._load()

    def _pitch_close(self, item, **event_args):
        r = alert(TextDialog(title="Close the pitch on %s" % item["symbol"], hint="The clock stops today: the result stays as it is now. Write what the club learned, for the people who join in three years.",
                             label="What did we learn?", ok="Close the pitch", most=1500, send=lambda t: anvil.server.call("club_pitch_close", self.id, item["id"], t, item["rev"])), buttons=[], role="app-dialog")
        if r:
            state.toast("Somebody closed it at the same moment. Both lessons are kept." if r.get("kept_both") else "Pitch closed", "ok")
            self._load()

    def _pitch_delete(self, item, **event_args):
        if confirm("Delete the pitch on %s? The room's history will say so." % item["symbol"], title="Delete pitch", buttons=SORRY, role="app-dialog"):
            if state.call("club_pitch_delete", self.id, item["id"]):
                self._load()

    # ---- notes
    @handle("n_button", "click")
    def n_button_click(self, **event_args):
        if state.call("club_note_save", self.id, self.n_symbol.text or "", self.n_text.text or ""):
            self.n_symbol.text = self.n_text.text = ""
            state.toast("Note saved", "ok")
            self._load()

    def _note_edit(self, item, **event_args):
        r = alert(TextDialog(title="Note on %s" % item["symbol"], label="Note", value=item["text"], most=2000,
                             send=lambda t: anvil.server.call("club_note_save", self.id, item["symbol"], t, item["id"], item["rev"])), buttons=[], role="app-dialog")
        if r:
            state.toast("Somebody else changed this note while you were writing. Both versions are kept." if r.get("kept_both") else "Note saved", "ok")
            self._load()

    def _note_delete(self, item, **event_args):
        if confirm("Delete this note on %s?" % item["symbol"], title="Delete note", buttons=SORRY, role="app-dialog") and state.call("club_note_delete", self.id, item["id"]):
            self._load()

    # ---- dates and filings
    @handle("date_button", "click")
    def date_button_click(self, **event_args):
        if alert(DateDialog(club_id=self.id), buttons=[], role="app-dialog"):
            self._load()

    def _date_confirm(self, item, **event_args):
        if state.call("date_confirm", item["id"]):
            self._load()

    def _date_delete(self, item, **event_args):
        if confirm("Delete the date of %s?" % item["symbol"], title="Delete date", buttons=SORRY, role="app-dialog") and state.call("date_delete", item["id"]):
            self._load()

    @handle("pin_button", "click")
    def pin_button_click(self, **event_args):
        if alert(FilingDialog(club_id=self.id), buttons=[], role="app-dialog"):
            self._load()

    def _filing_delete(self, item, **event_args):
        if confirm("Take this quote away?", title="Delete quote", buttons=SORRY, role="app-dialog") and state.call("filing_unpin", item["id"]):
            self._load()

    # ---- watchlist and people
    @handle("watch_box", "pressed_enter")
    @handle("watch_button", "click")
    def watch_button_click(self, **event_args):
        if state.call("club_watch_add", self.id, self.watch_box.text or ""):
            self.watch_box.text = ""
            self._load()

    def _watch_remove(self, symbol, **event_args):
        if state.call("club_watch_remove", self.id, symbol):
            state.toast("Removed %s" % symbol, "ok")
            self._load()

    def _person(self, item, **event_args):
        if alert(PersonDialog(club_id=self.id, person=item), buttons=[], role="app-dialog"):
            self._load()
