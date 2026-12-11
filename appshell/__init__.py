"""
appshell: layered desktop applications in Python.

An application is a window, a main loop and a stack of layers; layers hold everything that
makes a particular program what it is, and talk to each other through events. On top of
that sits an optional ImGui-based UI kit (`appshell.ui`) with a custom title bar, docking,
themes, crisp fonts, toasts, shortcuts and dialogs.

    import appshell

    class Hello(appshell.Layer):
        def on_ui_render(self):
            from imgui_bundle import imgui
            imgui.begin("Hello")
            imgui.text(f"{self.app.fps:.0f} fps")
            imgui.end()

    app = appshell.Application(appshell.ApplicationSpec(name="Hello"))
    app.push_layer(Hello)
    app.run()
"""
# GLFW first: whichever glfw3 library a process loads first is the one everything uses,
# and the build with custom title bar support has to win over the one imgui_bundle ships.
try:
    from .platform.glfw import _lib as _glfw_lib   # noqa: F401
except ImportError:     # no GLFW at all: only HeadlessWindow will work
    pass

from ._version import __version__
from .core import filedialog, log, paths
from .core.application import Application
from .core.clock import Clock
from .core.events import (
    CursorMode, Event, EventCategory, EventDispatcher, FileDropEvent, Key, KeyEvent, KeyPressEvent,
    KeyReleaseEvent, Mod, MouseButton, MouseButtonEvent, MouseButtonPressEvent, MouseButtonReleaseEvent,
    MouseEvent, MouseMoveEvent, MouseScrollEvent, TextInputEvent, WindowCloseEvent, WindowContentScaleEvent,
    WindowEvent, WindowFocusEvent, WindowMaximizeEvent, WindowMinimizeEvent, WindowMoveEvent,
    WindowResizeEvent, on,
)
from .core.input import Input, InputState
from .core.layer import Layer
from .core.layer_stack import LayerStack
from .core.paths import app_home, app_root, data_path, resource_path, user_dir
from .core.spec import ApplicationSpec, FontSpec, GraphicsSpec, UISpec, WindowSpec
from .core.window import Window
from .platform.headless import HeadlessWindow
from .settings import Settings

get_app = Application.get


def get_window() -> Window:
    """ The running application's window. """
    return Application.get().window


def __getattr__(name: str):
    # `appshell.ui` loads on first use, so an application without a UI never imports ImGui.
    if name == "ui":
        import importlib
        return importlib.import_module(".ui", __name__)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "Application", "ApplicationSpec", "Clock", "CursorMode", "Event", "EventCategory", "EventDispatcher",
    "FileDropEvent", "FontSpec", "GraphicsSpec", "HeadlessWindow", "Input", "InputState", "Key", "KeyEvent",
    "KeyPressEvent", "KeyReleaseEvent", "Layer", "LayerStack", "Mod", "MouseButton", "MouseButtonEvent",
    "MouseButtonPressEvent", "MouseButtonReleaseEvent", "MouseEvent", "MouseMoveEvent", "MouseScrollEvent",
    "Settings", "TextInputEvent", "UISpec", "Window", "WindowCloseEvent", "WindowContentScaleEvent",
    "WindowEvent", "WindowFocusEvent", "WindowMaximizeEvent", "WindowMinimizeEvent", "WindowMoveEvent",
    "WindowResizeEvent", "WindowSpec", "__version__", "app_home", "app_root", "data_path", "filedialog",
    "get_app", "get_window", "log", "on", "paths", "resource_path", "user_dir",
]
