from anvil import *

from ._anvil_designer import LandingTemplate
from ... import state


class Landing(LandingTemplate):
    """#landing, the front page for visitors: the promise, how it works, features, FAQ. Static copy lives in the
    template (edit it in the Anvil designer or the HTML); only the signed-in variations are set here."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
        me = state.me()
        self.guest_cta.visible = not me
        self.member_cta.visible = bool(me)
