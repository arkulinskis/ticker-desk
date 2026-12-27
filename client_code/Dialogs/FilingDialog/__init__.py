from anvil import *
import anvil.server
from anvil.js import window

from ._anvil_designer import FilingDialogTemplate
from ... import state

SEC = "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=%s&type=%s&dateb=&owner=exclude&count=40"
REGISTERS = {  # Yahoo suffix -> the official register's own front page
    "TO": ("https://www.sedarplus.ca/", "SEDAR+, Canada"), "V": ("https://www.sedarplus.ca/", "SEDAR+, Canada"), "CN": ("https://www.sedarplus.ca/", "SEDAR+, Canada"),
    "NE": ("https://www.sedarplus.ca/", "SEDAR+, Canada"), "L": ("https://data.fca.org.uk/", "the FCA's storage mechanism, UK"), "HK": ("https://www.hkexnews.hk/", "HKEXnews, Hong Kong"),
    "T": ("https://disclosure2.edinet-fsa.go.jp/", "EDINET, Japan"), "PA": ("https://www.info-financiere.gouv.fr/", "Info-financi\u00e8re, France"),
    "DE": ("https://www.unternehmensregister.de/", "Unternehmensregister, Germany"), "KS": ("https://dart.fss.or.kr/", "DART, South Korea"), "KQ": ("https://dart.fss.or.kr/", "DART, South Korea")}


def register_for(sym, kind=""):
    """(address, name, True when it opens this company's own list) of the official filing register, or None (indices, currencies, coins ...)."""
    s = (sym or "").upper()
    if not s or s.startswith("^") or "=" in s or s.endswith("-USD"):
        return None
    if "." in s:
        reg = REGISTERS.get(s.split(".")[-1])
        return (reg[0], reg[1], False) if reg else None
    return SEC % (window.encodeURIComponent(s), kind), "SEC EDGAR", True


class FilingDialog(FilingDialogTemplate):
    """Pin a quote from an official filing. The member opens the filing in their own browser, copies a sentence and says where it stands.
    club_id fixes the room; without it a dropdown offers the member's rooms. Returns True when saved."""

    def __init__(self, symbol="", club_id=None, **properties):
        super().__init__(**properties)
        state.heading(self.title_label, 2)
        self.club_id = club_id
        self.symbol_box.text = symbol
        rooms = [] if club_id else ((state.call_quiet("club_list") or {}).get("rooms") or [])
        self.room_drop.items = [("Only me", "")] + [(r["name"], r["id"]) for r in rooms if r["write"]]
        self.room_drop.selected_value = ""
        self.room_box.visible = len(self.room_drop.items) > 1
        for box, name in ((self.symbol_box, "Symbol"), (self.url_box, "Link of the filing"), (self.quote_box, "Quote"), (self.place_box, "Section or page"),
                          (self.name_box, "Which filing"), (self.room_drop, "For")):
            state.set_control_attr(box, "aria-label", name)
        state.set_control_attr(self.symbol_box, "autocapitalize", "characters")
        self.symbol_box_lost_focus()

    @handle("", "show")
    def form_show(self, **event_args):
        state.focus(self.url_box if self.symbol_box.text else self.symbol_box)

    @handle("symbol_box", "lost_focus")
    def symbol_box_lost_focus(self, **event_args):
        s = (self.symbol_box.text or "").strip().upper()
        years, any_ = register_for(s, "10-K"), register_for(s)
        self.where.visible = bool(any_)
        if any_:
            state.set_attr(self.annual_link, "href", years[0])
            state.set_attr(self.all_link, "href", any_[0])
            self.annual_part.visible = any_[2]
            state.set_text(self.all_link, "all filings at " + any_[1] if any_[2] else any_[1])

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        r = anvil.server.call("filing_pin", self.symbol_box.text, self.url_box.text or "", self.quote_box.text or "", self.place_box.text or "", self.name_box.text or "",
                              self.club_id or self.room_drop.selected_value or None)
        if r.get("ok"):
            self.raise_event("x-close-alert", value=True)
        else:
            self.message.text, self.message.visible = r.get("error") or "That didn't work.", True

    @handle("cancel_button", "click")
    def cancel_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)
