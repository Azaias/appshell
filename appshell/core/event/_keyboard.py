""" Key presses and releases, and typed text. """
from dataclasses import dataclass
from typing import ClassVar

from .._codes import Key, Mod
from ._base import Event, EventCategory


@dataclass(slots=True, eq=False)
class KeyEvent(Event):
    category: ClassVar[EventCategory] = EventCategory.INPUT | EventCategory.KEYBOARD
    key: Key
    mods: Mod = Mod.NONE

    @property
    def ctrl(self) -> bool:
        return bool(self.mods & Mod.CTRL)

    @property
    def shift(self) -> bool:
        return bool(self.mods & Mod.SHIFT)

    @property
    def alt(self) -> bool:
        return bool(self.mods & Mod.ALT)


@dataclass(slots=True, eq=False)
class KeyPressEvent(KeyEvent):
    """ A key went down; `repeat` is True for the repeats the OS sends while it is held. """
    repeat: bool = False


@dataclass(slots=True, eq=False)
class KeyReleaseEvent(KeyEvent):
    pass


@dataclass(slots=True, eq=False)
class TextInputEvent(Event):
    """ A character was typed (after keyboard layout and dead keys). """
    category: ClassVar[EventCategory] = EventCategory.INPUT | EventCategory.KEYBOARD
    text: str
