"""Asks Windows whether the cursor is somewhere one can write. Letters sent to a
web page without a text box would be taken for its shortcuts. For threads of
their own; it takes up to a tenth of a second."""

from __future__ import annotations

from .uia import COMBO, DOCUMENT, EDIT, FRAMEWORK, KIND, READ_ONLY, focused

# Button, tick, link, picture, list entry, menu entry, round tick, slider, tab, tree entry, table row
NOT_FOR_WRITING = {50000, 50002, 50005, 50006, 50007, 50011, 50013, 50015, 50019, 50024, 50029}


def judge(kind, framework, read_only):
    """False only when it is certain that nothing can be written there."""
    if kind in NOT_FOR_WRITING:
        return False
    return not (kind == DOCUMENT and framework == "Chrome" and read_only)  # the page itself, no field on it


def in_field(kind, read_only):
    """True only when it is certain that letters would be written: a text field, or something else that can be edited."""
    return kind in (EDIT, COMBO) or read_only is False


def can_write():
    e = focused()
    return e is None or judge(e.ask(KIND), e.ask(FRAMEWORK), e.ask(READ_ONLY))


def writing():
    e = focused()
    return e is not None and in_field(e.ask(KIND), e.ask(READ_ONLY))
