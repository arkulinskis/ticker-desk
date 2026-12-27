from anvil import *
import anvil.js
from anvil.js import window

from ._anvil_designer import LandingTemplate
from ... import state

# The app's pitch video on the Addanapp YouTube channel (APP_MAKER/youtube/manifest.json), shown in the Watch section.
YT_VIDEO = "UcmjEi3HVz4"
# The step-by-step how-to video (APP_MAKER/youtube/watch_both.py), the second frame in the Watch section.
YT_HOWTO = "utWsYXyAmRM"


class Landing(LandingTemplate):
    """#landing, the front page for visitors: the promise, how it works, features, FAQ. Static copy lives in the
    template (edit it in the Anvil designer or the HTML); only the signed-in variations and the Watch section's
    click-to-play videos are set here."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        me = state.me()
        self.guest_cta.visible = not me
        self.member_cta.visible = bool(me)
        self._soon = anvil.js.report_exceptions(self._load_relief)
        window.setTimeout(self._soon, 30)
        self.dom_nodes["yt_cover"].addEventListener("click", self._play)
        self.dom_nodes["yt_cover_howto"].addEventListener("click", self._play_howto)

    def _load_relief(self, *args):
        """Real quotes for the hero, after the page is up. Without them the hero says so: no invented picture of a market."""
        d = state.call_quiet("get_relief")
        if d:
            self.relief.json = d["relief"]
            self.relief_note.text = "40 large US companies. %s. Source: Yahoo Finance; World markets shows the delay of every price." % d["ages"]
        else:
            self.relief_note.text = "Prices aren't available right now, so there is no map to show. The rest of the desk still opens."

        c = state.call_quiet("club_example")
        rows = (c or {}).get("pitches") or []
        self.club_panel.items = rows[:2]
        self.club_note.text = "Made-up pitches at the real prices of those days, against %s." % c["index"] if rows else "The example needs prices, and the feed has none right now."

    def _frame(self, node, video_id, title):
        """Swap a video's cover for YouTube's player (privacy-enhanced); nothing loads from YouTube before this click."""
        self.dom_nodes[node].innerHTML = (
            '<iframe src="https://www.youtube-nocookie.com/embed/' + video_id + '?autoplay=1&rel=0&playsinline=1" '
            'title="' + title + '" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" '
            'allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe>')

    def _play(self, event):
        self._frame("yt_frame", YT_VIDEO, "Ticker Desk video")

    def _play_howto(self, event):
        self._frame("yt_frame_howto", YT_HOWTO, "Ticker Desk how-to video")
