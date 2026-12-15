from anvil import *

from ._anvil_designer import HelpTemplate


class Help(HelpTemplate):
    """#help (HELP): the command list and notes on symbols and data. All static HTML."""

    def __init__(self, args=(), **properties):
        super().__init__(**properties)
