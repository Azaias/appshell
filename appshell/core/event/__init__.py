"""
Events: structured notifications pushed to layers the moment something happens.

An event's type is its class. Layers receive events top to bottom and consume one by
returning True from `Layer.on_event` (or from a handler given to `EventDispatcher`), which
stops it from reaching the layers underneath.

    from appshell.core import event
    from appshell.core.event import KeyPressEvent, on

Every built-in event is importable from here, whichever file defines it. Define your own by
subclassing `Event`; no registration is needed:

    @dataclass(slots=True, eq=False)
    class DocumentSaved(event.Event):
        path: str

    app.raise_event(DocumentSaved("notes.txt"))

There are three ways to react to one, all equivalent:

    def on_event(self, e):                           # 1. a dispatcher
        dispatcher = event.EventDispatcher(e)
        dispatcher.dispatch(event.MouseButtonPressEvent, self.on_click)
        dispatcher.dispatch(event.KeyPressEvent, self.on_key)

    def on_event(self, e):                           # 2. structural pattern matching
        match e:
            case event.KeyPressEvent(key=Key.ESCAPE):
                self.app.stop()
                return True

    @on(event.MouseButtonPressEvent)                 # 3. decorated methods
    def on_click(self, e):
        return True
"""
from ._base import Event, EventCategory, EventDispatcher, on
from ._keyboard import KeyEvent, KeyPressEvent, KeyReleaseEvent, TextInputEvent
from ._mouse import (
    MouseButtonEvent, MouseButtonPressEvent, MouseButtonReleaseEvent, MouseEvent, MouseMoveEvent,
    MouseScrollEvent,
)
from ._window import (
    FileDropEvent, WindowCloseEvent, WindowContentScaleEvent, WindowEvent, WindowFocusEvent,
    WindowMaximizeEvent, WindowMinimizeEvent, WindowMoveEvent, WindowResizeEvent,
)

__all__ = [
    "Event", "EventCategory", "EventDispatcher", "on",
    "KeyEvent", "KeyPressEvent", "KeyReleaseEvent", "TextInputEvent",
    "MouseEvent", "MouseMoveEvent", "MouseScrollEvent", "MouseButtonEvent",
    "MouseButtonPressEvent", "MouseButtonReleaseEvent",
    "WindowEvent", "WindowCloseEvent", "WindowResizeEvent", "WindowMoveEvent",
    "WindowFocusEvent", "WindowMinimizeEvent", "WindowMaximizeEvent",
    "WindowContentScaleEvent", "FileDropEvent",
]
