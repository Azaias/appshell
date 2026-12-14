import ctypes

from imgui_bundle import imgui

from ...core.spec import UISpec
from ..imgui_backend import UIBackend
from ._lib import glfw

_capsule_name = ctypes.pythonapi.PyCapsule_GetName
_capsule_name.restype = ctypes.c_char_p
_capsule_name.argtypes = [ctypes.py_object]
_capsule_pointer = ctypes.pythonapi.PyCapsule_GetPointer
_capsule_pointer.restype = ctypes.c_void_p
_capsule_pointer.argtypes = [ctypes.py_object, ctypes.c_char_p]


def address(window) -> int:
    """ A GLFW window handle as the integer address ImGui's backend functions take. """
    return ctypes.cast(window, ctypes.c_void_p).value


def viewport_window(viewport) -> int | None:
    """ Address of the GLFW window an ImGui viewport is shown in (None until its OS window exists). """
    handle = viewport.platform_handle       # a capsule in imgui_bundle
    if handle is None:
        return None
    return _capsule_pointer(handle, _capsule_name(handle)) or None


class GlfwImGuiBackend(UIBackend):
    """
    ImGui on a GLFW window with the OpenGL 3 renderer.

    ImGui's own GLFW callbacks are not installed: the window forwards input here, which lets
    it decide what the UI gets to see (nothing while the cursor is captured, for instance)
    and feed the same input to the application's events.
    """
    supports_viewports = True

    def __init__(self, spec: UISpec, window, glsl_version: str = "#version 330"):
        super().__init__(spec)
        self._window = window
        self._glsl_version = glsl_version
        self._froze_cursor = False

    def _init_platform(self) -> None:
        imgui.backends.glfw_init_for_opengl(address(self._window), False)
        imgui.backends.opengl3_init(self._glsl_version)

    def _shutdown_platform(self) -> None:
        imgui.backends.opengl3_shutdown()
        imgui.backends.glfw_shutdown()

    def new_frame(self) -> None:
        imgui.backends.opengl3_new_frame()
        imgui.backends.glfw_new_frame()
        imgui.new_frame()

    def render(self) -> None:
        imgui.render()
        imgui.backends.opengl3_render_draw_data(imgui.get_draw_data())
        if imgui.get_io().config_flags & imgui.ConfigFlags_.viewports_enable.value:
            # Rendering the other OS windows switches the OpenGL context; put ours back.
            current = glfw.get_current_context()
            imgui.update_platform_windows()
            imgui.render_platform_windows_default()
            glfw.make_context_current(current)

    def refresh_fonts(self) -> None:
        imgui.backends.opengl3_destroy_fonts_texture()
        imgui.backends.opengl3_create_fonts_texture()

    def platform_windows(self) -> list[tuple[int, int]]:
        if not self.active or not imgui.get_io().config_flags & imgui.ConfigFlags_.viewports_enable.value:
            return []
        main = imgui.get_main_viewport().id_
        windows = []
        for viewport in imgui.get_platform_io().viewports:
            window = viewport_window(viewport) if viewport.id_ != main else None
            if window is not None:
                windows.append((viewport.id_, window))
        return windows

    def set_cursor_captured(self, captured: bool) -> None:
        # While the cursor is captured ImGui must not set cursor shapes or modes itself.
        if not self.active:
            return
        flag = imgui.ConfigFlags_.no_mouse_cursor_change.value
        io = imgui.get_io()
        if captured and not io.config_flags & flag:
            io.config_flags |= flag
            self._froze_cursor = True
        elif not captured and self._froze_cursor:
            io.config_flags &= ~flag
            self._froze_cursor = False

    # ---------- Input, forwarded by the window ---------- #
    def key(self, window, key, scancode, action, mods) -> None:
        if self.active and self.forward_input:
            imgui.backends.glfw_key_callback(address(window), key, scancode, action, mods)

    def char(self, window, codepoint) -> None:
        if self.active and self.forward_input:
            imgui.backends.glfw_char_callback(address(window), codepoint)

    def cursor_pos(self, window, x, y) -> None:
        if self.active and self.forward_input:
            imgui.backends.glfw_cursor_pos_callback(address(window), x, y)

    def mouse_button(self, window, button, action, mods) -> None:
        if self.active and self.forward_input:
            imgui.backends.glfw_mouse_button_callback(address(window), button, action, mods)

    def scroll(self, window, dx, dy) -> None:
        if self.active and self.forward_input:
            imgui.backends.glfw_scroll_callback(address(window), dx, dy)

    def cursor_enter(self, window, entered) -> None:
        if self.active and self.forward_input:
            imgui.backends.glfw_cursor_enter_callback(address(window), entered)

    def window_focus(self, window, focused) -> None:
        if self.active and self.forward_input:
            imgui.backends.glfw_window_focus_callback(address(window), focused)
