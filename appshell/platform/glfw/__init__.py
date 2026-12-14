"""
The GLFW window. Importing this package loads GLFW only; `GlfwWindow` (and with it
ModernGL) loads on first access.
"""
from ._lib import glfw, supports_custom_titlebar

__all__ = ["GlfwWindow", "glfw", "supports_custom_titlebar"]


def __getattr__(name: str):
    if name == "GlfwWindow":
        from .window import GlfwWindow
        return GlfwWindow
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(globals()) | {"GlfwWindow"})
