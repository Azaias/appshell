"""
Window implementations of `appshell.core.Window`, and the ImGui backend they share.

    from appshell.platform import HeadlessWindow        # no display: tests and tools
    from appshell.platform.glfw import GlfwWindow        # the default desktop window

`imgui_backend.UIBackend` is the base for a backend author's own ImGui binding.
"""
from .headless import HeadlessWindow

__all__ = ["HeadlessWindow"]
