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

The rest is grouped by who needs it:

    appshell.core          the application model: Application, Layer, LayerStack, Clock,
                           Window, and the `event`, `input` and `spec` namespaces
    appshell.platform      window implementations (HeadlessWindow; GlfwWindow in .glfw)
    appshell.storage       Settings and file locations (`paths`)
    appshell.log           logging helpers and the buffer behind the log panel
    appshell.filedialog    the operating system's file dialogs, blocking
    appshell.ui            the UI kit (loads ImGui, so it is imported on first use)
"""
# GLFW first: whichever glfw3 library a process loads first is the one everything uses,
# and the build with custom title bar support has to win over the one imgui_bundle ships.
try:
    from .platform.glfw import _lib as _glfw_lib   # noqa: F401
except ImportError:     # no GLFW at all: only HeadlessWindow will work
    pass

from typing import TYPE_CHECKING

from . import core, filedialog, log, platform, storage
from ._version import __version__
from .core import Application, ApplicationSpec, Layer

if TYPE_CHECKING:
    from . import ui
del TYPE_CHECKING


def __getattr__(name: str):
    # `appshell.ui` loads on first use, so an application without a UI never imports ImGui.
    if name == "ui":
        import importlib
        return importlib.import_module(".ui", __name__)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(globals()) | {"ui"})


__all__ = [
    "Application", "ApplicationSpec", "Layer", "__version__",
    "core", "filedialog", "log", "platform", "storage",
]
