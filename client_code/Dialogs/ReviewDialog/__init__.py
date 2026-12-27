from anvil import *
import anvil.server

from ._anvil_designer import ReviewDialogTemplate
from ... import state

ANSWERS = [("The reason held", "held"), ("The reason was wrong", "wrong"), ("It moved for another reason", "luck"), ("Too early to say, ask me again in 90 days", "early")]


class ReviewDialog(ReviewDialogTemplate):
    """90 days later: did the reason for this practice trade hold? Returns the server's reply when answered."""

    def __init__(self, trade=None, **properties):
        super().__init__(**properties)
        self.t = trade or {}
        self.title_label.text = "%s: did your reason hold?" % self.t["symbol"]
        state.heading(self.title_label, 2)
        self.facts.text = "%s, %s. Since then %s, the index %s." % (self.t["what"], state.long_date(self.t["created"]), self.t["ret_s"], self.t["bench_s"])
        self.reason.text = "\u201c%s\u201d" % self.t["reason"]
        self.answer_drop.items = ANSWERS
        self.answer_drop.include_placeholder, self.answer_drop.placeholder = True, "Pick an answer"
        state.set_control_attr(self.answer_drop, "aria-label", "Your answer")
        state.set_control_attr(self.text_box, "aria-label", "What happened?")

    @handle("save_button", "click")
    def save_button_click(self, **event_args):
        r = anvil.server.call("paper_review", self.t["id"], self.answer_drop.selected_value, self.text_box.text or "")
        if r.get("ok"):
            self.raise_event("x-close-alert", value=r)
        else:
            self.message.text, self.message.visible = r.get("error") or "That didn't work.", True

    @handle("cancel_button", "click")
    def cancel_button_click(self, **event_args):
        self.raise_event("x-close-alert", value=None)
