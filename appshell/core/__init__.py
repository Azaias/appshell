"""
The application model: configuration, paths, the main loop, layers, events, input and the window
contract. Everything here works with any window implementation, headless included, and
with the UI turned off.

    from appshell.core import Application, Layer, LayerStack, paths
    from appshell.core.event import KeyPressEvent, on
    from appshell.core.input import Input, Key
    from appshell.core.spec import WindowSpec, UISpec

A backend author implements `Window` (see `appshell.platform` for the shipped ones).
"""
from . import event, input, paths, spec
from ._application import Application
from ._clock import Clock
from ._layer import Layer
from ._layer_stack import LayerStack
from ._window import Window
from .spec import ApplicationSpec

__all__ = [
    "Application", "ApplicationSpec", "Layer", "LayerStack", "Clock", "Window",
    "event", "input", "paths", "spec",
]
