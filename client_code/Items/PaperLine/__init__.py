from anvil import *

from ._anvil_designer import PaperLineTemplate
from ... import router, state


class PaperLine(PaperLineTemplate):
    """A practice trade with its reason, its numbers since and the answers given later. item = Paper._out. Raises x-answer."""

    def __init__(self, **properties):
        super().__init__(**properties)
        it = self.item
        state.set_attr(self.link, "href", router.href("chart", it["symbol"]))
        self.what.text = it["what"]
        self.meta.text = "%s. Price: %s." % (state.long_date(it["created"]), it["src_s"])
        self.since.text = "No prices to compare with right now." if it["ret_s"] == "\u2013" else "Since then %s, the index %s" % (it["ret_s"], it["bench_s"])
        self.diff.text = it["diff_s"]
        self.diff.role = ["qr-num", "cb-diff", "t-" + it["diff_tone"]]
        said = ["%s (%s%s). %s" % (v["verdict_s"], state.long_date(v["when"]), ", then at %s, index %s" % (v["ret_s"], v["bench_s"]) if v.get("ret_s") else "", v["text"]) for v in it["reviews"]]
        self.said.text = "\n".join(said)
        self.said.visible = bool(said)
        self.next.text = "" if it["asking"] else "The desk asks about this reason on %s." % it["due_s"] if it["due_s"] else ""
        self.next.visible = bool(self.next.text)
        self.ask_box.visible = it["asking"]
        state.set_control_attr(self.answer_button, "aria-label", "Answer: did the reason for %s hold?" % it["symbol"])

    @handle("answer_button", "click")
    def answer_button_click(self, **event_args):
        self.parent.raise_event("x-answer", item=self.item)
