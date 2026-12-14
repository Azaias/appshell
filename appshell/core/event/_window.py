""" What happened to a window: closing, geometry, focus, scale and dropped files. """
from dataclasses import dataclass
from typing import ClassVar

from ._base import Event, EventCategory


@dataclass(slots=True, eq=False)
class WindowEvent(Event):
    category: ClassVar[EventCategory] = EventCategory.APPLICATION | EventCategory.WINDOW


@dataclass(slots=True, eq=False)
class WindowCloseEvent(WindowEvent):
    """
    The user asked to close the window (or `Application.request_close()` was called).
    Consume it to keep the application open, for instance to ask about unsaved changes
    first; call `Application.stop()` once it really should quit.
    """


@dataclass(slots=True, eq=False)
class WindowResizeEvent(WindowEvent):
    """ The client area changed size (screen coordinates). """
    width: int
    height: int

    @property
    def size(self) -> tuple[int, int]:
        return (self.width, self.height)


@dataclass(slots=True, eq=False)
class WindowMoveEvent(WindowEvent):
    x: int
    y: int


@dataclass(slots=True, eq=False)
class WindowFocusEvent(WindowEvent):
    focused: bool


@dataclass(slots=True, eq=False)
class WindowMinimizeEvent(WindowEvent):
    minimized: bool


@dataclass(slots=True, eq=False)
class WindowMaximizeEvent(WindowEvent):
    maximized: bool


@dataclass(slots=True, eq=False)
class WindowContentScaleEvent(WindowEvent):
    """ The window moved to a monitor with a different DPI scale (1.0 = 96 dpi). """
    scale: float


@dataclass(slots=True, eq=False)
class FileDropEvent(WindowEvent):
    """ Files or folders dragged from the OS and dropped onto the window. """
    paths: list[str]
    x: float = 0.0
    y: float = 0.0

    @property
    def position(self) -> tuple[float, float]:
        return (self.x, self.y)
