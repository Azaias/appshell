""" Mouse motion, scrolling and buttons. """
from dataclasses import dataclass
from typing import ClassVar

from .._codes import Mod, MouseButton
from ._base import Event, EventCategory


@dataclass(slots=True, eq=False)
class MouseEvent(Event):
    """ Positions are in the main window's client area, in screen coordinates, y down. """
    category: ClassVar[EventCategory] = EventCategory.INPUT | EventCategory.MOUSE
    x: float
    y: float

    @property
    def position(self) -> tuple[float, float]:
        return (self.x, self.y)


@dataclass(slots=True, eq=False)
class MouseMoveEvent(MouseEvent):
    dx: float = 0.0
    dy: float = 0.0


@dataclass(slots=True, eq=False)
class MouseScrollEvent(MouseEvent):
    dx: float = 0.0
    dy: float = 0.0


@dataclass(slots=True, eq=False)
class MouseButtonEvent(MouseEvent):
    category: ClassVar[EventCategory] = EventCategory.INPUT | EventCategory.MOUSE | EventCategory.MOUSE_BUTTON
    button: MouseButton = MouseButton.LEFT
    mods: Mod = Mod.NONE


@dataclass(slots=True, eq=False)
class MouseButtonPressEvent(MouseButtonEvent):
    pass


@dataclass(slots=True, eq=False)
class MouseButtonReleaseEvent(MouseButtonEvent):
    pass
