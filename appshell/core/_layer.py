"""
Layers: self-contained slices of an application.

A layer owns one state or concern of the program (a main menu, the document view, a debug
overlay): its resources, its per-frame logic, its drawing and its reactions to events.
Switching state is switching layers, which replaces a `switch (state)` in the main loop.
"""
from typing import TYPE_CHECKING, TypeVar

from .event import Event, EventDispatcher

if TYPE_CHECKING:
    from ._application import Application

_L = TypeVar("_L", bound="Layer")


class Layer:
    """
    Subclass and override the hooks you need; all of them are optional.

    Lifetime. Python has no deterministic destructors, so resources are tied to a pair of
    hooks instead of the constructor and destructor: create them in `on_attach` (the window
    and its OpenGL context exist by then) and release them in `on_detach`. A layer that is
    transitioned away from is detached; coming back constructs and attaches a fresh one, so
    state resets by itself.

    Order. Events and updates go top to bottom (overlays first), rendering goes bottom to
    top (overlays draw last, over everything else).

        class GameLayer(appshell.Layer):
            def on_attach(self):
                self.shader = make_shader()

            def on_detach(self):
                self.shader.release()

            def on_update(self, dt):
                self.time += dt

            def on_event(self, event):
                match event:
                    case appshell.KeyPressEvent(key=appshell.Key.ESCAPE):
                        self.transition_to(MenuLayer)
                        return True
    """

    # Class-level defaults, so subclasses need not call `super().__init__()`.
    _attached_: bool = False
    _suspended_: bool = False
    _handlers_: tuple = ()

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        # Methods marked with `@appshell.on(...)`, base classes first, each name once. They are
        # looked up by name when called, so a subclass can override one without marking it again.
        handlers: dict[str, tuple] = {}
        for klass in reversed(cls.__mro__):
            for name, member in vars(klass).items():
                types = getattr(member, "_appshell_handles_", None)
                if types:
                    handlers[name] = types
        cls._handlers_ = tuple(handlers.items())

    # ---------- Hooks ---------- #
    def on_attach(self) -> None:
        """ The layer joined the running application. Create resources here. """

    def on_detach(self) -> None:
        """ The layer left the application (or it is shutting down). Release resources here. """

    def on_suspend(self) -> None:
        """ Another layer took this one's place, but this one is kept alive (see `suspend_to`). """

    def on_resume(self) -> None:
        """ The layer is back in the stack after being suspended. """

    def on_event(self, event: Event) -> bool | None:
        """
        Something happened. Return True to consume the event, so layers below never see it.

        The default calls the methods marked with `@appshell.on(...)`. Override it to handle
        events yourself (call `super().on_event(event)` to keep the marked methods working).
        """
        if self._handlers_:
            dispatcher = EventDispatcher(event)
            for name, types in self._handlers_:
                dispatcher.dispatch(types, getattr(self, name))
            return event.handled
        return False

    def on_update(self, dt: float) -> None:
        """ Advance logic by `dt` seconds. Every layer updates before any layer renders. """

    def on_render(self) -> None:
        """ Draw with OpenGL into the window's framebuffer (already cleared). """

    def on_ui_render(self) -> None:
        """ Draw ImGui windows and widgets. Only called when the UI is enabled. """

    # ---------- State ---------- #
    @property
    def app(self) -> "Application":
        from ._application import Application
        return Application.get()

    @property
    def ui(self):
        """ The application's `appshell.ui.UI`, or None when the UI is disabled. """
        return self.app.ui

    @property
    def is_attached(self) -> bool:
        return self._attached_

    @property
    def is_suspended(self) -> bool:
        return self._suspended_

    # ---------- Control ---------- #
    def transition_to(self, layer: "type[_L] | _L", *args, **kwargs) -> _L:
        """
        Replace this layer, in its slot of the stack, with another. `layer` is a class (built
        with `*args, **kwargs`) or an instance; passing a suspended instance resumes it.

        This layer is detached and gone afterwards. The swap happens at the start of the next
        frame, never in the middle of the current one, so it is safe to call from any hook
        and to keep using `self` until the hook returns. Transitioning to the layer's own
        class is the way to restart it.
        """
        return self.app.transition(self, layer, *args, **kwargs)

    def suspend_to(self, layer: "type[_L] | _L", *args, **kwargs) -> _L:
        """
        Like `transition_to`, but this layer stays alive: it keeps its state and resources,
        gets `on_suspend`, and receives nothing until something transitions back to it
        (`other.transition_to(this_instance)`), which calls `on_resume`.
        """
        return self.app.transition(self, layer, *args, suspend=True, **kwargs)

    def remove(self) -> None:
        """ Take this layer out of the stack (at the start of the next frame). """
        self.app.pop_layer(self)

    def raise_event(self, event: Event) -> bool:
        """ Send an event through the layer stack now. Returns whether a layer consumed it. """
        return self.app.raise_event(event)

    def __repr__(self) -> str:
        state = "suspended" if self._suspended_ else "attached" if self._attached_ else "detached"
        return f"<{type(self).__name__} {state}>"
