"""
A window that isn't one: no OS window, no OpenGL. For unit tests and tools.

    from appshell.core.event import KeyPressEvent
    from appshell.core.input import Key
    from appshell.platform import HeadlessWindow

    spec = appshell.ApplicationSpec(window_class=HeadlessWindow)
    app = appshell.Application(spec)
    app.window.post(KeyPressEvent(Key.A))     # delivered at the next poll
    app.run(max_frames=3)

With the UI enabled it runs real ImGui frames (laid out, never drawn), so panels, menus and
shortcuts can be exercised without a display.
"""
from ..core._codes import CursorMode
from ..core._window import Color, Window
from ..core.event import Event
from ..core.spec import UISpec, WindowSpec


class HeadlessWindow(Window):
    def __init__(self, spec: WindowSpec | None = None, ui_spec: UISpec | None = None):
        super().__init__(spec, ui_spec)
        self._pending: list[Event] = []
        self._size = (self.spec.width, self.spec.height)
        self._position = (0, 0)
        self._minimized = False
        self._maximized = False
        self._cursor_mode = CursorMode.NORMAL
        self._clipboard = ""
        self.created = False
        self.visible = False
        self.frames_presented = 0
        self.last_clear_color: Color | None = None

    def post(self, event: Event) -> None:
        """ Queue an event as if the OS had produced it; `poll_events` emits it. """
        self._pending.append(event)

    def refresh(self) -> None:
        """ Ask for a redraw, as the OS does during a live resize. """
        if self._refresh_callback is not None:
            self._refresh_callback()

    # ---------- Lifetime ---------- #
    def create(self) -> None:
        self.created = True
        if self.ui_spec.enabled:
            from .imgui_backend import UIBackend
            self.ui_backend = UIBackend(self.ui_spec)
            self.ui_backend.display_size = self._size
            self.ui_backend.init()

    def destroy(self) -> None:
        if self.ui_backend is not None:
            self.ui_backend.shutdown()
            self.ui_backend = None
        self.created = False

    def show(self) -> None:
        self.visible = True

    def poll_events(self) -> None:
        pending, self._pending = self._pending, []
        for event in pending:
            self.emit(event)

    # ---------- Frame ---------- #
    def begin_frame(self, clear_color: Color) -> None:
        self.last_clear_color = clear_color

    def bind_framebuffer(self) -> None:
        pass

    def swap_buffers(self) -> None:
        self.frames_presented += 1

    # ---------- Geometry and state ---------- #
    def get_size(self) -> tuple[int, int]:
        return self._size

    def set_size(self, width: int, height: int) -> None:
        self._size = (int(width), int(height))
        if self.ui_backend is not None:
            self.ui_backend.display_size = self._size

    def get_framebuffer_size(self) -> tuple[int, int]:
        return self._size

    def get_position(self) -> tuple[int, int]:
        return self._position

    def set_position(self, x: int, y: int) -> None:
        self._position = (int(x), int(y))

    def get_title(self) -> str:
        return self.spec.title

    def set_title(self, title: str) -> None:
        self.spec.title = title

    def is_minimized(self) -> bool:
        return self._minimized

    def minimize(self) -> None:
        self._minimized = True

    def is_maximized(self) -> bool:
        return self._maximized

    def maximize(self) -> None:
        self._maximized, self._minimized = True, False

    def restore(self) -> None:
        self._maximized = self._minimized = False

    # ---------- Input ---------- #
    def set_cursor_mode(self, mode: CursorMode) -> None:
        self._cursor_mode = mode

    def get_cursor_mode(self) -> CursorMode:
        return self._cursor_mode

    def get_clipboard(self) -> str:
        return self._clipboard

    def set_clipboard(self, text: str) -> None:
        self._clipboard = text
