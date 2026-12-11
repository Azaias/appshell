"""
The ImGui context and what binds it to a window and a renderer.

`UIBackend` on its own is a complete headless backend: it runs ImGui frames without
presenting them, which is what `HeadlessWindow` uses so UI code can be tested without a
display. `appshell.platform.glfw.imgui_backend.GlfwImGuiBackend` adds the real platform and
OpenGL renderer.
"""
from imgui_bundle import imgui

from ..core.spec import UISpec


class UIBackend:
    #: Whether panels can leave the main window (needs a real platform backend).
    supports_viewports = False

    def __init__(self, spec: UISpec):
        self.spec = spec
        self.active = False
        # False stops input from reaching ImGui at all (the app events still fire).
        self.forward_input = True
        self.display_size: tuple[int, int] = (1280, 720)

    # ---------- Lifetime ---------- #
    def init(self) -> None:
        imgui.create_context()
        self.active = True
        io = imgui.get_io()
        spec = self.spec
        if spec.keyboard_nav:
            io.config_flags |= imgui.ConfigFlags_.nav_enable_keyboard.value
        if spec.gamepad_nav:
            io.config_flags |= imgui.ConfigFlags_.nav_enable_gamepad.value
        if spec.docking:
            io.config_flags |= imgui.ConfigFlags_.docking_enable.value
        if spec.viewports and self.supports_viewports:
            io.config_flags |= imgui.ConfigFlags_.viewports_enable.value
        # Layout persistence is decided by the UI (it knows the user directory); until then
        # nothing is read from or written to the working directory.
        io.set_ini_filename("")
        self._init_platform()

    def shutdown(self) -> None:
        if not self.active:
            return
        self.active = False
        self._shutdown_platform()
        imgui.destroy_context()

    def _init_platform(self) -> None:
        io = imgui.get_io()
        io.display_size = imgui.ImVec2(*self.display_size)
        io.fonts.build()

    def _shutdown_platform(self) -> None:
        pass

    # ---------- Frame ---------- #
    def new_frame(self) -> None:
        io = imgui.get_io()
        io.display_size = imgui.ImVec2(*self.display_size)
        io.delta_time = 1.0 / 60.0
        imgui.new_frame()

    def render(self) -> None:
        imgui.render()

    def refresh_fonts(self) -> None:
        """ The font atlas was rebuilt: upload it again. """

    # ---------- Platform ---------- #
    def platform_windows(self) -> list[tuple[int, int]]:
        """ (viewport id, OS window address) of the windows ImGui made for panels dragged out of the main one. """
        return []

    def set_cursor_captured(self, captured: bool) -> None:
        pass
