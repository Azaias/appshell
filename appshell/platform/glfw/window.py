import ctypes
import logging
import sys
from typing import Callable

import moderngl

from ...core._codes import CursorMode, Key, Mod, MouseButton
from ...core._window import Color, Window
from ...core.event import (
    FileDropEvent, KeyPressEvent, KeyReleaseEvent, MouseButtonPressEvent, MouseButtonReleaseEvent, MouseMoveEvent,
    MouseScrollEvent, TextInputEvent, WindowCloseEvent, WindowContentScaleEvent, WindowFocusEvent,
    WindowMaximizeEvent, WindowMinimizeEvent, WindowMoveEvent, WindowResizeEvent,
)
from ...core.spec import UISpec, WindowSpec
from ._lib import glfw, supports_custom_titlebar

_log = logging.getLogger("appshell")
_MOD_MASK = 0x3F
_init_count = 0     # windows alive; GLFW is initialised by the first and terminated with the last


def _address(window) -> int:
    return ctypes.cast(window, ctypes.c_void_p).value


def _button(button: int) -> MouseButton:
    try:
        return MouseButton(button)
    except ValueError:
        return MouseButton.BUTTON_8


class GlfwWindow(Window):
    """ A GLFW window with an OpenGL core-profile context (through moderngl). """

    def __init__(self, spec: WindowSpec | None = None, ui_spec: UISpec | None = None):
        super().__init__(spec, ui_spec)
        self._handle = None
        self._address: int | None = None
        self._gl: moderngl.Context | None = None
        self._custom_titlebar = False
        # With a custom title bar, how much larger than requested the client area comes out
        # (measured at creation, see `create`).
        self._client_correction: tuple[int, int] = (0, 0)
        # And how far from where it was put the client area's corner ends up, for the same reason.
        self._position_correction: tuple[int, int] = (0, 0)
        self._hit_test: Callable[[], bool] | None = None
        self._hit_test_trampoline = None
        # Size and position while neither maximized nor minimized, for `get_placement`.
        self._normal_rect: tuple[int, int, int, int] | None = None
        self._last_mouse: tuple[float, float] | None = None
        # OS windows ImGui made for panels dragged out of this one: {address: (viewport id, handle)}.
        self._viewport_windows: dict[int, tuple[int, object]] = {}

    # ---------- Lifetime ---------- #
    def create(self) -> None:
        global _init_count
        spec, graphics = self.spec, self.spec.graphics
        if _init_count == 0 and not glfw.init():
            raise RuntimeError("GLFW could not be initialised")
        _init_count += 1

        glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, graphics.major_version)
        glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, graphics.minor_version)
        glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
        glfw.window_hint(glfw.OPENGL_FORWARD_COMPAT, glfw.TRUE)
        glfw.window_hint(glfw.DEPTH_BITS, graphics.depth_bits)
        glfw.window_hint(glfw.STENCIL_BITS, graphics.stencil_bits)
        glfw.window_hint(glfw.SAMPLES, graphics.samples if graphics.samples > 1 else 0)
        glfw.window_hint(glfw.DECORATED, glfw.TRUE if spec.decorated else glfw.FALSE)
        # Created hidden: the application shows it once the first frames are rendered.
        glfw.window_hint(glfw.VISIBLE, glfw.FALSE)
        self._custom_titlebar = self._wants_custom_titlebar()
        # (A custom title bar keeps the resize frame, which also gives it snapping.)
        glfw.window_hint(glfw.RESIZABLE, glfw.TRUE if (spec.resizable or self._custom_titlebar) else glfw.FALSE)
        if self._custom_titlebar:
            glfw.window_hint(glfw.TITLEBAR, glfw.FALSE)

        self._handle = glfw.create_window(spec.width, spec.height, spec.title, None, None)
        # Hints stick, and ImGui creates the windows of undocked panels later: put back the
        # ones that are about this window only (the OpenGL ones must stay, they share objects).
        # TITLEBAR is the exception: the GLFW build reads it whenever the window's frame is
        # recalculated, not just at creation, so it stays off until the window is destroyed.
        # Putting it back gives the window its OS caption again at the next resize.
        glfw.window_hint(glfw.VISIBLE, glfw.TRUE)
        glfw.window_hint(glfw.RESIZABLE, glfw.TRUE)
        if not self._handle:
            raise RuntimeError(f"Could not create a window with OpenGL {graphics.major_version}.{graphics.minor_version}")
        self._address = _address(self._handle)
        if self._custom_titlebar:
            # GLFW sizes the window as if it had the OS caption, and the fork then hands that
            # strip (and part of the frame) to the client area, so the client comes out larger
            # than asked for. Measure by how much; `set_size` corrects for it. A window
            # created hidden keeps its caption until its frame is next recalculated, so that
            # is forced first: sizes are then the same hidden and shown.
            self._recalculate_frame()
            glfw.set_window_size(self._handle, spec.width, spec.height)
            actual_w, actual_h = glfw.get_window_size(self._handle)
            self._client_correction = (actual_w - spec.width, actual_h - spec.height)
            self._hit_test_trampoline = self._titlebar_hit_test
            glfw.set_titlebar_hit_test_callback(self._handle, self._hit_test_trampoline)

        glfw.make_context_current(self._handle)
        self._gl = moderngl.create_context(require=graphics.version_code)
        self._gl.gc_mode = "auto"
        glfw.swap_interval(1 if spec.vsync else 0)

        if spec.icon:
            self.set_icon(spec.icon)
        self._place_initially()

        if self.ui_spec.enabled:
            from .imgui_backend import GlfwImGuiBackend
            self.ui_backend = GlfwImGuiBackend(self.ui_spec, self._handle, graphics.glsl_version)
            self.ui_backend.init()

        handle = self._handle
        glfw.set_key_callback(handle, self._on_key)
        glfw.set_char_callback(handle, self._on_char)
        glfw.set_cursor_pos_callback(handle, self._on_cursor_pos)
        glfw.set_mouse_button_callback(handle, self._on_mouse_button)
        glfw.set_scroll_callback(handle, self._on_scroll)
        glfw.set_cursor_enter_callback(handle, self._on_cursor_enter)
        glfw.set_window_focus_callback(handle, self._on_focus)
        glfw.set_window_size_callback(handle, self._on_size)
        glfw.set_window_pos_callback(handle, self._on_pos)
        glfw.set_window_close_callback(handle, self._on_close)
        glfw.set_window_iconify_callback(handle, self._on_iconify)
        glfw.set_window_maximize_callback(handle, self._on_maximize)
        glfw.set_window_content_scale_callback(handle, self._on_content_scale)
        glfw.set_window_refresh_callback(handle, self._on_refresh)
        glfw.set_drop_callback(handle, self._on_drop)

        if spec.maximized:
            glfw.maximize_window(handle)

    def _recalculate_frame(self) -> None:
        hwnd = self.native_handle
        if sys.platform != "win32" or not hwnd:
            return
        SWP_NOSIZE, SWP_NOMOVE, SWP_NOZORDER, SWP_NOACTIVATE, SWP_FRAMECHANGED = 0x1, 0x2, 0x4, 0x10, 0x20
        user32 = ctypes.windll.user32
        user32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_uint]
        user32.SetWindowPos(hwnd, None, 0, 0, 0, 0,
                            SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED)

    def _wants_custom_titlebar(self) -> bool:
        spec = self.spec
        wanted = spec.custom_titlebar
        if wanted is None:
            wanted = self.ui_spec.enabled and self.ui_spec.titlebar
        if not wanted or not spec.decorated:
            return False
        if supports_custom_titlebar():
            return True
        if spec.custom_titlebar:      # asked for explicitly
            _log.warning("custom_titlebar needs the glfw_extended GLFW build on Windows, loaded before any other "
                         "GLFW (import appshell before imgui_bundle); using the OS title bar")
        return False

    def _place_initially(self) -> None:
        """ Size for the monitor's DPI scale, fit into its work area and centre. """
        spec = self.spec
        scale = self.get_content_scale() if spec.scale_to_monitor else 1.0
        width, height = round(spec.width * scale), round(spec.height * scale)
        work = self._work_area()
        if work is not None:
            left, top, right, bottom = (0, 0, 0, 0) if self._custom_titlebar else glfw.get_window_frame_size(self._handle)
            width = max(200, min(width, work[2] - left - right))
            height = max(150, min(height, work[3] - top - bottom))
        self.set_size(width, height)
        if spec.min_width > 0 or spec.min_height > 0:
            glfw.set_window_size_limits(
                self._handle,
                round(spec.min_width * scale) if spec.min_width > 0 else glfw.DONT_CARE,
                round(spec.min_height * scale) if spec.min_height > 0 else glfw.DONT_CARE,
                glfw.DONT_CARE, glfw.DONT_CARE)
        if spec.centered and work is not None:
            self.set_position(work[0] + max(0, (work[2] - width) // 2),
                              work[1] + max(top if not self._custom_titlebar else 0, (work[3] - height) // 2))
        self._normal_rect = (*glfw.get_window_pos(self._handle), *glfw.get_window_size(self._handle))

    @staticmethod
    def _work_area() -> tuple[int, int, int, int] | None:
        monitor = glfw.get_primary_monitor()
        return tuple(glfw.get_monitor_workarea(monitor)) if monitor else None

    def destroy(self) -> None:
        global _init_count
        if self._handle is None:
            return
        try:
            if self.ui_backend is not None:
                self.ui_backend.shutdown()
            self._viewport_windows.clear()
            if self._gl is not None:
                # Objects collected after this must not issue OpenGL calls into a dead context.
                self._gl.gc_mode = None
            glfw.destroy_window(self._handle)
            if self._custom_titlebar:
                glfw.window_hint(glfw.TITLEBAR, glfw.TRUE)      # for whatever window comes next
        finally:
            self._handle = None
            self._gl = None
            _init_count -= 1
            if _init_count == 0:
                glfw.terminate()

    def show(self) -> None:
        glfw.show_window(self._handle)

    def poll_events(self) -> None:
        self._hook_viewport_windows()
        glfw.poll_events()

    def cancel_close(self) -> None:
        glfw.set_window_should_close(self._handle, False)

    # ---------- Frame ---------- #
    @property
    def gl(self) -> moderngl.Context:
        """ The moderngl context (also `moderngl.get_context()`). """
        return self._gl

    def begin_frame(self, clear_color: Color) -> None:
        screen = self._gl.screen
        screen.use()
        screen.viewport = (0, 0, *glfw.get_framebuffer_size(self._handle))
        screen.clear(*clear_color)

    def bind_framebuffer(self) -> None:
        screen = self._gl.screen
        screen.use()
        screen.viewport = (0, 0, *glfw.get_framebuffer_size(self._handle))

    def swap_buffers(self) -> None:
        glfw.swap_buffers(self._handle)

    def read_pixels(self) -> tuple[bytes, tuple[int, int]]:
        width, height = glfw.get_framebuffer_size(self._handle)
        self._gl.screen.use()
        data = self._gl.screen.read(viewport=(0, 0, width, height), components=3, alignment=1)
        stride = width * 3
        rows = [data[i:i + stride] for i in range(0, len(data), stride)]
        return b"".join(reversed(rows)), (width, height)       # OpenGL's first row is the bottom one

    # ---------- Geometry and state ---------- #
    def get_size(self) -> tuple[int, int]:
        return glfw.get_window_size(self._handle)

    def set_size(self, width: int, height: int) -> None:
        width, height = int(width), int(height)
        dx, dy = self._client_correction
        glfw.set_window_size(self._handle, width - dx, height - dy)
        if self._custom_titlebar and not self.is_maximized():
            # The correction follows the monitor's DPI (the caption it stands for scales):
            # if the result is a little off, learn the new one and set the size again.
            actual_w, actual_h = glfw.get_window_size(self._handle)
            off_x, off_y = actual_w - width, actual_h - height
            if (off_x or off_y) and abs(off_x) <= 64 and abs(off_y) <= 64:
                self._client_correction = (dx + off_x, dy + off_y)
                glfw.set_window_size(self._handle, width - dx - off_x, height - dy - off_y)

    def get_framebuffer_size(self) -> tuple[int, int]:
        return glfw.get_framebuffer_size(self._handle)

    def get_position(self) -> tuple[int, int]:
        return glfw.get_window_pos(self._handle)

    def set_position(self, x: int, y: int) -> None:
        x, y = int(x), int(y)
        dx, dy = self._position_correction
        glfw.set_window_pos(self._handle, x - dx, y - dy)
        if self._custom_titlebar and not self.is_maximized():
            # GLFW places the window as if the OS caption were still above the client area.
            actual_x, actual_y = glfw.get_window_pos(self._handle)
            off_x, off_y = actual_x - x, actual_y - y
            if (off_x or off_y) and abs(off_x) <= 64 and abs(off_y) <= 64:
                self._position_correction = (dx + off_x, dy + off_y)
                glfw.set_window_pos(self._handle, x - dx - off_x, y - dy - off_y)

    def get_title(self) -> str:
        return self.spec.title

    def set_title(self, title: str) -> None:
        if title != self.spec.title:
            self.spec.title = title
            glfw.set_window_title(self._handle, title)

    def is_minimized(self) -> bool:
        return bool(glfw.get_window_attrib(self._handle, glfw.ICONIFIED))

    def minimize(self) -> None:
        glfw.iconify_window(self._handle)

    def is_maximized(self) -> bool:
        return bool(glfw.get_window_attrib(self._handle, glfw.MAXIMIZED))

    def maximize(self) -> None:
        glfw.maximize_window(self._handle)

    def restore(self) -> None:
        glfw.restore_window(self._handle)

    def is_focused(self) -> bool:
        return bool(glfw.get_window_attrib(self._handle, glfw.FOCUSED))

    def focus(self) -> None:
        glfw.focus_window(self._handle)

    def get_content_scale(self) -> float:
        x, y = glfw.get_window_content_scale(self._handle)
        return max(x, y) or 1.0

    def set_vsync(self, enabled: bool) -> None:
        self.spec.vsync = enabled
        glfw.swap_interval(1 if enabled else 0)

    def set_icon(self, path) -> None:
        from PIL import Image
        with Image.open(path) as image:
            image = image.convert("RGBA")
        sizes = [size for size in (16, 32, 48, 256) if size <= max(image.size)] or [max(image.size)]
        glfw.set_window_icon(self._handle, len(sizes), [image.resize((size, size), Image.Resampling.LANCZOS)
                                                        for size in sizes])

    def set_dark_mode(self, dark: bool) -> None:
        if sys.platform != "win32" or self._custom_titlebar:
            return
        try:    # DWMWA_USE_IMMERSIVE_DARK_MODE: a dark OS title bar on Windows 10 2004+ and 11
            value = ctypes.c_int(1 if dark else 0)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(self.native_handle), 20,
                                                       ctypes.byref(value), ctypes.sizeof(value))
        except Exception:
            pass

    def get_placement(self) -> dict | None:
        if self._handle is None or self._normal_rect is None:
            return None
        x, y, width, height = self._normal_rect
        return {"x": x, "y": y, "width": width, "height": height, "maximized": self.is_maximized()}

    def set_placement(self, placement: dict) -> None:
        try:
            x, y = int(placement["x"]), int(placement["y"])
            width, height = int(placement["width"]), int(placement["height"])
        except (KeyError, TypeError, ValueError):
            return
        if width >= 200 and height >= 150:
            self.set_size(width, height)
            # Only go back to where it was if that is still on a screen (monitors come and go).
            grab_x, grab_y = x + width // 2, y + 8
            for monitor in glfw.get_monitors() or []:
                mx, my, mw, mh = glfw.get_monitor_workarea(monitor)
                if mx <= grab_x < mx + mw and my - 32 <= grab_y < my + mh:
                    self.set_position(x, y)
                    break
            self._normal_rect = (*glfw.get_window_pos(self._handle), *glfw.get_window_size(self._handle))
        if placement.get("maximized"):
            self.maximize()

    # ---------- Custom title bar ---------- #
    @property
    def has_custom_titlebar(self) -> bool:
        return self._custom_titlebar

    def set_titlebar_hit_test(self, callback: Callable[[], bool] | None) -> None:
        self._hit_test = callback

    def _titlebar_hit_test(self, window, x, y, hit) -> None:
        # Called by the OS for every mouse move over the window; must not raise.
        try:
            hit[0] = 1 if (self._hit_test is not None and self._hit_test()) else 0
        except Exception:
            hit[0] = 0

    def get_hidden_insets(self) -> tuple[int, int, int, int]:
        """
        Only a maximized custom-title-bar window has any: Windows maximizes it as if it still
        had a frame, so its edges hang past the monitor's work area. Keep UI out of them.
        """
        if not (self._custom_titlebar and self.is_maximized()):
            return (0, 0, 0, 0)
        x, y = glfw.get_window_pos(self._handle)
        w, h = glfw.get_window_size(self._handle)
        cx, cy = x + w / 2, y + h / 2
        for monitor in glfw.get_monitors() or []:
            mx, my, mw, mh = glfw.get_monitor_workarea(monitor)
            if mx <= cx < mx + mw and my <= cy < my + mh:
                return (max(0, mx - x), max(0, my - y), max(0, x + w - (mx + mw)), max(0, y + h - (my + mh)))
        return (0, 0, 0, 0)

    # ---------- Input ---------- #
    def set_cursor_mode(self, mode: CursorMode) -> None:
        glfw.set_input_mode(self._handle, glfw.CURSOR, int(mode))
        self._last_mouse = None         # captured positions are virtual: no jump in the next delta

    def get_cursor_mode(self) -> CursorMode:
        return CursorMode(glfw.get_input_mode(self._handle, glfw.CURSOR))

    def get_clipboard(self) -> str:
        text = glfw.get_clipboard_string(self._handle)
        if isinstance(text, bytes):
            text = text.decode("utf-8", "replace")
        return text or ""

    def set_clipboard(self, text: str) -> None:
        glfw.set_clipboard_string(self._handle, text)

    # ---------- Native ---------- #
    @property
    def handle(self):
        return self._handle

    @property
    def native_handle(self) -> int | None:
        if sys.platform == "win32" and self._handle is not None:
            return glfw.get_win32_window(self._handle)
        return None

    # ---------- Secondary windows ---------- #
    def _hook_viewport_windows(self) -> None:
        """
        ImGui's backend gives the OS windows of panels dragged out of this one its own
        callbacks, so their keys and clicks would only ever reach ImGui. Install this window's
        instead: they pass input on to ImGui the same way and raise the application's events.
        Keyed by viewport id as well, because GLFW reuses window addresses.
        """
        if self.ui_backend is None:
            return
        current = {window: viewport_id for viewport_id, window in self.ui_backend.platform_windows()}
        for window in [w for w in self._viewport_windows if w not in current]:
            del self._viewport_windows[window]
        for window, viewport_id in current.items():
            known = self._viewport_windows.get(window)
            if known is not None and known[0] == viewport_id:
                continue
            handle = ctypes.cast(window, ctypes.POINTER(glfw._GLFWwindow))
            glfw.set_key_callback(handle, self._on_key)
            glfw.set_char_callback(handle, self._on_char)
            glfw.set_cursor_pos_callback(handle, self._on_cursor_pos)
            glfw.set_mouse_button_callback(handle, self._on_mouse_button)
            glfw.set_scroll_callback(handle, self._on_scroll)
            self._viewport_windows[window] = (viewport_id, handle)

    def _to_client(self, window, x: float, y: float) -> tuple[float, float]:
        """ A position in one of our OS windows, in this window's client coordinates. """
        if _address(window) == self._address:
            return (x, y)
        wx, wy = glfw.get_window_pos(window)
        mx, my = glfw.get_window_pos(self._handle)
        return (x + wx - mx, y + wy - my)

    @staticmethod
    def _cursor_captured(window) -> bool:
        """
        A captured cursor's position is a virtual one that wanders off as the mouse moves, so
        it and its clicks belong to the application, not to the UI.
        """
        return glfw.get_input_mode(window, glfw.CURSOR) == glfw.CURSOR_DISABLED

    # ---------- GLFW callbacks ---------- #
    def _on_key(self, window, key, scancode, action, mods) -> None:
        if self.ui_backend is not None:
            self.ui_backend.key(window, key, scancode, action, mods)
        if action == glfw.RELEASE:
            self.emit(KeyReleaseEvent(Key(key), Mod(mods & _MOD_MASK)))
        else:
            self.emit(KeyPressEvent(Key(key), Mod(mods & _MOD_MASK), action == glfw.REPEAT))

    def _on_char(self, window, codepoint) -> None:
        if self.ui_backend is not None:
            self.ui_backend.char(window, codepoint)
        self.emit(TextInputEvent(chr(codepoint)))

    def _on_cursor_pos(self, window, x, y) -> None:
        if self.ui_backend is not None and not self._cursor_captured(window):
            self.ui_backend.cursor_pos(window, x, y)
        x, y = self._to_client(window, x, y)
        last = self._last_mouse
        dx, dy = (x - last[0], y - last[1]) if last is not None else (0.0, 0.0)
        self._last_mouse = (x, y)
        self.emit(MouseMoveEvent(x, y, dx, dy))

    def _on_mouse_button(self, window, button, action, mods) -> None:
        # Releases always reach the UI, which may have seen the press before the cursor was captured.
        if self.ui_backend is not None and (action == glfw.RELEASE or not self._cursor_captured(window)):
            self.ui_backend.mouse_button(window, button, action, mods)
        x, y = self._to_client(window, *glfw.get_cursor_pos(window))
        event_type = MouseButtonPressEvent if action == glfw.PRESS else MouseButtonReleaseEvent
        self.emit(event_type(x, y, _button(button), Mod(mods & _MOD_MASK)))

    def _on_scroll(self, window, dx, dy) -> None:
        if self.ui_backend is not None and not self._cursor_captured(window):
            self.ui_backend.scroll(window, dx, dy)
        x, y = self._to_client(window, *glfw.get_cursor_pos(window))
        self.emit(MouseScrollEvent(x, y, dx, dy))

    def _on_cursor_enter(self, window, entered) -> None:
        if self.ui_backend is not None:
            self.ui_backend.cursor_enter(window, entered)

    def _on_focus(self, window, focused) -> None:
        if self.ui_backend is not None:
            self.ui_backend.window_focus(window, focused)
        self.emit(WindowFocusEvent(bool(focused)))

    def _track_normal_rect(self) -> None:
        if not self.is_maximized() and not self.is_minimized():
            self._normal_rect = (*glfw.get_window_pos(self._handle), *glfw.get_window_size(self._handle))

    def _on_size(self, window, width, height) -> None:
        self._track_normal_rect()
        self.emit(WindowResizeEvent(width, height))

    def _on_pos(self, window, x, y) -> None:
        self._track_normal_rect()
        self.emit(WindowMoveEvent(x, y))

    def _on_close(self, window) -> None:
        self.emit(WindowCloseEvent())

    def _on_iconify(self, window, iconified) -> None:
        self.emit(WindowMinimizeEvent(bool(iconified)))

    def _on_maximize(self, window, maximized) -> None:
        self.emit(WindowMaximizeEvent(bool(maximized)))

    def _on_content_scale(self, window, x_scale, y_scale) -> None:
        self.emit(WindowContentScaleEvent(max(x_scale, y_scale) or 1.0))

    def _on_refresh(self, window) -> None:
        if self._refresh_callback is not None:
            self._refresh_callback()

    def _on_drop(self, window, paths) -> None:
        x, y = glfw.get_cursor_pos(window)
        self.emit(FileDropEvent([str(path) for path in paths], x, y))
