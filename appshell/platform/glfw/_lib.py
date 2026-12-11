"""
Loads GLFW, as `glfw`.

`glfw_extended` is pyGLFW built around a GLFW fork that can leave out the OS title bar while
keeping native window dragging, snapping and resizing (a hint plus a hit-test callback). It
is a dependency of this package on Windows, the one platform it has a library for. Where it
is missing or does not load, stock pyGLFW is used and windows keep the OS title bar.

A process uses whichever glfw3 library it loads first, for everything. imgui_bundle ships a
stock one and points the `PYGLFW_LIBRARY` environment variable at it (child processes
inherit that), so this module must be imported before imgui_bundle for the fork to win;
`import appshell` takes care of it.
"""
import os
import sys
from importlib.util import find_spec


def _release_foreign_library_pin() -> None:
    """
    While this process has no GLFW library yet, drop a `PYGLFW_LIBRARY` that points anywhere
    but at the fork. Once one is loaded (imgui_bundle was imported first), keep it: two GLFW
    libraries in one process would break ImGui's backend.
    """
    if any(name in sys.modules for name in ("glfw_extended", "glfw", "imgui_bundle")):
        return
    library = os.environ.get("PYGLFW_LIBRARY", "")
    if library and "glfw_extended" not in library.replace("\\", "/").split("/"):
        del os.environ["PYGLFW_LIBRARY"]


glfw = None
if find_spec("glfw_extended") is not None:
    _release_foreign_library_pin()
    try:
        import glfw_extended as glfw
    except (ImportError, OSError, AttributeError):      # installed, but its library does not load here
        glfw = None
if glfw is None:
    import glfw                 # noqa: F811


def supports_custom_titlebar() -> bool:
    """ Whether the loaded GLFW library is the fork with title bar hit testing (Windows). """
    if sys.platform != "win32" or not hasattr(glfw, "set_titlebar_hit_test_callback") or not hasattr(glfw, "TITLEBAR"):
        return False
    library = getattr(glfw, "_glfw", None)
    return library is not None and hasattr(library, "glfwSetTitlebarHitTestCallback")
