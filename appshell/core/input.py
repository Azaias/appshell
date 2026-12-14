"""
Polling input, for continuous things ("is W held?") where events ("W was just pressed") are
the wrong shape. The state is built from the same events layers receive, so it is the same
whatever the windowing backend, and it follows every OS window the application owns.
"""
from ._codes import CursorMode, Key, Mod, MouseButton
from .event import (
    Event, KeyPressEvent, KeyReleaseEvent, MouseButtonPressEvent, MouseButtonReleaseEvent, MouseMoveEvent,
    MouseScrollEvent, WindowFocusEvent,
)

__all__ = ["Input", "InputState", "Key", "Mod", "MouseButton", "CursorMode"]


class InputState:
    """ What is held down right now, and what changed since the frame began. """

    def __init__(self):
        self.keys_down: set[int] = set()
        self.keys_pressed: set[int] = set()
        self.keys_released: set[int] = set()
        self.buttons_down: set[int] = set()
        self.buttons_pressed: set[int] = set()
        self.buttons_released: set[int] = set()
        self.mouse_position: tuple[float, float] = (0.0, 0.0)
        self.mouse_delta: tuple[float, float] = (0.0, 0.0)
        self.scroll: tuple[float, float] = (0.0, 0.0)

    def begin_frame(self) -> None:
        """ Forget the per-frame changes; call before polling the window's events. """
        self.keys_pressed.clear()
        self.keys_released.clear()
        self.buttons_pressed.clear()
        self.buttons_released.clear()
        self.mouse_delta = (0.0, 0.0)
        self.scroll = (0.0, 0.0)

    def feed(self, event: Event) -> None:
        match event:
            case KeyPressEvent(key=key, repeat=False):
                self.keys_down.add(key)
                self.keys_pressed.add(key)
            case KeyReleaseEvent(key=key):
                self.keys_down.discard(key)
                self.keys_released.add(key)
            case MouseButtonPressEvent(button=button):
                self.buttons_down.add(button)
                self.buttons_pressed.add(button)
            case MouseButtonReleaseEvent(button=button):
                self.buttons_down.discard(button)
                self.buttons_released.add(button)
            case MouseMoveEvent(x=x, y=y, dx=dx, dy=dy):
                self.mouse_position = (x, y)
                self.mouse_delta = (self.mouse_delta[0] + dx, self.mouse_delta[1] + dy)
            case MouseScrollEvent(dx=dx, dy=dy):
                self.scroll = (self.scroll[0] + dx, self.scroll[1] + dy)
            case WindowFocusEvent(focused=False):
                # The releases of keys held while focus is lost go to another program.
                self.keys_released |= self.keys_down
                self.buttons_released |= self.buttons_down
                self.keys_down.clear()
                self.buttons_down.clear()


class Input:
    """
    Static access to the running application's input:

        if appshell.Input.is_key_down(appshell.Key.W):
            self.position += forward * speed * dt

    Everything reads as "nothing pressed" while no application exists.
    """

    @staticmethod
    def _state() -> InputState | None:
        from ._application import Application
        app = Application.instance()
        return app.input if app is not None else None

    @classmethod
    def is_key_down(cls, key: Key) -> bool:
        """ Whether the key is held. """
        state = cls._state()
        return state is not None and key in state.keys_down

    @classmethod
    def is_key_pressed(cls, key: Key) -> bool:
        """ Whether the key went down this frame. """
        state = cls._state()
        return state is not None and key in state.keys_pressed

    @classmethod
    def is_key_released(cls, key: Key) -> bool:
        state = cls._state()
        return state is not None and key in state.keys_released

    @classmethod
    def is_mouse_button_down(cls, button: MouseButton = MouseButton.LEFT) -> bool:
        state = cls._state()
        return state is not None and button in state.buttons_down

    @classmethod
    def is_mouse_button_pressed(cls, button: MouseButton = MouseButton.LEFT) -> bool:
        state = cls._state()
        return state is not None and button in state.buttons_pressed

    @classmethod
    def is_mouse_button_released(cls, button: MouseButton = MouseButton.LEFT) -> bool:
        state = cls._state()
        return state is not None and button in state.buttons_released

    @classmethod
    def mouse_position(cls) -> tuple[float, float]:
        """ In the main window's client area, y down. """
        state = cls._state()
        return state.mouse_position if state is not None else (0.0, 0.0)

    @classmethod
    def mouse_delta(cls) -> tuple[float, float]:
        """ Mouse movement this frame. """
        state = cls._state()
        return state.mouse_delta if state is not None else (0.0, 0.0)

    @classmethod
    def scroll(cls) -> tuple[float, float]:
        """ Wheel movement this frame. """
        state = cls._state()
        return state.scroll if state is not None else (0.0, 0.0)

    @staticmethod
    def set_cursor_mode(mode: CursorMode) -> None:
        from ._application import Application
        app = Application.instance()
        if app is not None:
            app.window.set_cursor_mode(mode)

    @staticmethod
    def cursor_mode() -> CursorMode:
        from ._application import Application
        app = Application.instance()
        return app.window.get_cursor_mode() if app is not None else CursorMode.NORMAL
