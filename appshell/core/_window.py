"""
The window abstraction.

`Application` talks to an OS window only through this interface, and a window knows nothing
about the application: it reports what happens by calling the event callback it was given.
That keeps the windowing library swappable (GLFW is the one implementation shipped, plus a
headless one for tests) and leaves room for more than one window.
"""
from abc import ABC, abstractmethod
from typing import Any, Callable

from ._codes import CursorMode
from .event import Event, WindowCloseEvent
from .spec import UISpec, WindowSpec

Color = tuple[float, float, float, float]


class Window(ABC):
    def __init__(self, spec: WindowSpec | None = None, ui_spec: UISpec | None = None):
        self.spec = spec if spec is not None else WindowSpec()
        self.ui_spec = ui_spec if ui_spec is not None else UISpec(enabled=False)
        # The ImGui backend bound to this window (a `appshell.platform.imgui_backend.UIBackend`), created
        # in `create()` when the UI is enabled.
        self.ui_backend = None
        self._event_callback: Callable[[Event], Any] | None = None
        self._refresh_callback: Callable[[], Any] | None = None

    # ---------- Wiring ---------- #
    def set_event_callback(self, callback: Callable[[Event], Any] | None) -> None:
        """ Who to tell about events. The application installs its `raise_event` here. """
        self._event_callback = callback

    def set_refresh_callback(self, callback: Callable[[], Any] | None) -> None:
        """ Called when the OS wants the window redrawn while `poll_events` is blocked (a live resize). """
        self._refresh_callback = callback

    def emit(self, event: Event) -> None:
        if self._event_callback is not None:
            self._event_callback(event)

    def request_close(self) -> None:
        """ Ask to close, as if the user had clicked the close button: raises `WindowCloseEvent`. """
        self.emit(WindowCloseEvent())

    def cancel_close(self) -> None:
        """ The close request was refused; forget it. """

    # ---------- Lifetime ---------- #
    @abstractmethod
    def create(self) -> None:
        """ Open the window (hidden) with a current OpenGL context. """

    @abstractmethod
    def destroy(self) -> None: ...

    @abstractmethod
    def show(self) -> None: ...

    @abstractmethod
    def poll_events(self) -> None:
        """ Process pending OS events, emitting an event for each. """

    # ---------- Frame ---------- #
    @abstractmethod
    def begin_frame(self, clear_color: Color) -> None:
        """ Bind the window's framebuffer, size the viewport to it and clear. """

    @abstractmethod
    def bind_framebuffer(self) -> None:
        """ Bind the window's framebuffer again (layers may have rendered to their own). """

    @abstractmethod
    def swap_buffers(self) -> None:
        """ Present the frame. With vsync this is where the loop waits for the display. """

    def read_pixels(self) -> tuple[bytes, tuple[int, int]]:
        """ The frame just rendered as (RGB bytes, top row first; (width, height)). """
        raise NotImplementedError(f"{type(self).__name__} cannot read back its framebuffer")

    # ---------- Geometry and state ---------- #
    @abstractmethod
    def get_size(self) -> tuple[int, int]:
        """ Client area in screen coordinates. """

    @abstractmethod
    def set_size(self, width: int, height: int) -> None: ...

    @abstractmethod
    def get_framebuffer_size(self) -> tuple[int, int]:
        """ Client area in pixels. """

    @abstractmethod
    def get_position(self) -> tuple[int, int]: ...

    @abstractmethod
    def set_position(self, x: int, y: int) -> None: ...

    @abstractmethod
    def get_title(self) -> str: ...

    @abstractmethod
    def set_title(self, title: str) -> None: ...

    @abstractmethod
    def is_minimized(self) -> bool: ...

    @abstractmethod
    def minimize(self) -> None: ...

    @abstractmethod
    def is_maximized(self) -> bool: ...

    @abstractmethod
    def maximize(self) -> None: ...

    @abstractmethod
    def restore(self) -> None: ...

    def toggle_maximized(self) -> None:
        self.restore() if self.is_maximized() else self.maximize()

    def is_focused(self) -> bool:
        return True

    def focus(self) -> None:
        pass

    def get_content_scale(self) -> float:
        """ The DPI scale of the monitor the window is on (1.0 = 96 dpi). """
        return 1.0

    def set_vsync(self, enabled: bool) -> None:
        self.spec.vsync = enabled

    def set_icon(self, path) -> None:
        pass

    def set_dark_mode(self, dark: bool) -> None:
        """ Hint for OS-drawn decorations (the native title bar) to match a dark or light theme. """

    def get_placement(self) -> dict | None:
        """ Size, position and maximized state to restore next run (`set_placement`). """
        return None

    def set_placement(self, placement: dict) -> None:
        pass

    # ---------- Custom title bar ---------- #
    @property
    def has_custom_titlebar(self) -> bool:
        """ Whether the OS title bar was left out, so the application must draw its own. """
        return False

    def set_titlebar_hit_test(self, callback: Callable[[], bool] | None) -> None:
        """
        `callback()` tells the OS whether the cursor is over draggable title bar space; where
        it says yes the window can be dragged, snapped and double-clicked to maximize.
        """

    def get_hidden_insets(self) -> tuple[int, int, int, int]:
        """ Parts of the client area that are off-screen, as (left, top, right, bottom). """
        return (0, 0, 0, 0)

    # ---------- Input ---------- #
    def set_cursor_mode(self, mode: CursorMode) -> None:
        pass

    def get_cursor_mode(self) -> CursorMode:
        return CursorMode.NORMAL

    def get_clipboard(self) -> str:
        return ""

    def set_clipboard(self, text: str) -> None:
        pass

    # ---------- Native ---------- #
    @property
    def handle(self):
        """ The backend's window object (a GLFW window). """
        return None

    @property
    def native_handle(self) -> int | None:
        """ The OS window handle (an HWND on Windows), where available. """
        return None
