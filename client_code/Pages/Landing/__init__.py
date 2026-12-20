from anvil import *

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
        self.dom_nodes["yt_cover"].addEventListener("click", self._play)
        self.dom_nodes["yt_cover_howto"].addEventListener("click", self._play_howto)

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
