from anvil import *

from ._anvil_designer import PitchLineTemplate
from ... import router, state


class PitchLine(PitchLineTemplate):
    """One pitch of a club room: who, when, at which price, why, what happened since against the index, and the lesson once it is closed.
    item = Club._pitch_out + {"write", "lead"}. Raises x-close-pitch and x-delete-pitch on the RepeatingPanel."""

    def __init__(self, **properties):
        super().__init__(**properties)
        it = self.item
        state.set_attr(self.link, "href", router.href("chart", it["symbol"]))
        self.side.role = ["cb-tag", "cb-buy"] if it["side"] == "buy" else ["cb-tag", "cb-avoid"]
        self.meta.text = "%s, %s, at %s (%s)%s" % (it["by"], state.long_date(it["day"]), it["price_s"], it["src_s"],
                                                   ". Logged later, on %s" % state.long_date(it["logged"]) if it.get("late") else "")
        if it["ret_s"] == "\u2013":
            self.since.text = "No prices to compare with right now."
        else:
            self.since.text = "%s %s, the index %s" % ("Until it was closed" if it["closed"] else "Since then", it["ret_s"], it["bench_s"])
        self.diff.text = it["diff_s"]
        good = it["diff"] is not None and (it["diff"] > 0) == (it["side"] == "buy")
        self.diff.role = ["qr-num", "cb-diff", "t-" + it["diff_tone"]]
        state.set_attr(self.diff, "title", "Against the index: it went %s way it was pitched" % ("the" if good else "the other") if it["diff"] is not None else "")
        self.now.text = it["now_s"][:1].upper() + it["now_s"][1:]
        self.now.visible = bool(it["now_s"])
        self.lesson_box.visible = bool(it["closed"])
        if it["closed"]:
            self.lesson_head.text = "Closed by %s, %s. What the club learned:" % (it["closed_by"] or "a former member", state.long_date(it["closed"]))
            self.lesson.text = it["lesson"]
        self.close_button.visible = bool(it.get("write")) and not it["closed"]
        self.delete_button.visible = bool(it.get("write")) and bool(it.get("lead") or it["mine"] and it["fresh"])
        self.tools.visible = self.close_button.visible or self.delete_button.visible
        state.set_control_attr(self.close_button, "aria-label", "Close the pitch on %s" % it["symbol"])
        state.set_control_attr(self.delete_button, "aria-label", "Delete the pitch on %s" % it["symbol"])

    @handle("close_button", "click")
    def close_button_click(self, **event_args):
        self.parent.raise_event("x-close-pitch", item=self.item)

    @handle("delete_button", "click")
    def delete_button_click(self, **event_args):
        self.parent.raise_event("x-delete-pitch", item=self.item)
