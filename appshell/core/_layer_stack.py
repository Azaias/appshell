"""
The layer stack: an ordered list of layers, with overlays kept above ordinary layers.

"Stack" describes the ordering, not the container: it is a list, iterated forwards to
render (bottom to top, like layers in an image editor) and backwards to deliver events and
updates (the topmost layer gets the first say).
"""
import logging
from typing import Iterator, TypeVar

from .event import Event
from ._layer import Layer

_log = logging.getLogger("appshell")
_L = TypeVar("_L", bound=Layer)


def make_layer(layer, args=(), kwargs=None) -> Layer:
    """ `layer` itself if it is an instance, else an instance built from the class. """
    if isinstance(layer, type):
        if not issubclass(layer, Layer):
            raise TypeError(f"{layer.__name__} is not a Layer subclass")
        return layer(*args, **(kwargs or {}))
    if not isinstance(layer, Layer):
        raise TypeError(f"Expected a Layer or a Layer subclass, got {layer!r}")
    if args or kwargs:
        raise TypeError("Constructor arguments were given along with a layer instance")
    return layer


class LayerStack:
    """
    One flat list. Indices below `_overlay_start` are layers, the rest are overlays, so an
    overlay always sits above every layer however late the layer was pushed.

    The stack is "live" between `attach_all` and `detach_all` (while the application runs):
    layers entering a live stack are attached, layers leaving it are detached. Outside of
    that the stack only records what was pushed, because `on_attach` must not run before the
    window exists.
    """

    def __init__(self):
        self._layers: list[Layer] = []
        self._overlay_start = 0
        self._suspended: list[Layer] = []
        self._live = False

    # ---------- Inspection ---------- #
    @property
    def is_live(self) -> bool:
        return self._live

    @property
    def layers(self) -> tuple[Layer, ...]:
        return tuple(self._layers[:self._overlay_start])

    @property
    def overlays(self) -> tuple[Layer, ...]:
        return tuple(self._layers[self._overlay_start:])

    @property
    def suspended(self) -> tuple[Layer, ...]:
        return tuple(self._suspended)

    def get(self, layer: "type[_L] | _L", include_suspended: bool = False) -> _L | None:
        """
        The topmost layer or overlay that is `layer` (an instance) or an instance of it (a
        class). Looking up by class assumes one layer of that class; keep your own reference
        when there are several.
        """
        candidates = list(reversed(self._layers))
        if include_suspended:
            candidates += self._suspended
        for candidate in candidates:
            if candidate is layer or (isinstance(layer, type) and isinstance(candidate, layer)):
                return candidate
        return None

    def is_overlay(self, layer: Layer) -> bool:
        return self._index(layer) >= self._overlay_start

    def _index(self, layer: Layer) -> int:
        for i, candidate in enumerate(self._layers):
            if candidate is layer:
                return i
        raise ValueError(f"{layer!r} is not in the layer stack")

    def __iter__(self) -> Iterator[Layer]:
        return iter(tuple(self._layers))

    def __reversed__(self) -> Iterator[Layer]:
        return reversed(tuple(self._layers))

    def __len__(self) -> int:
        return len(self._layers)

    def __contains__(self, layer) -> bool:
        return any(candidate is layer for candidate in self._layers)

    # ---------- Mutation ---------- #
    def push_layer(self, layer: Layer) -> Layer:
        """ Add above the other layers, below every overlay. """
        self._check_new(layer)
        self._layers.insert(self._overlay_start, layer)
        self._overlay_start += 1
        self._enter(layer)
        return layer

    def push_overlay(self, layer: Layer) -> Layer:
        """ Add on top of everything. """
        self._check_new(layer)
        self._layers.append(layer)
        self._enter(layer)
        return layer

    def pop_layer(self) -> Layer | None:
        """ Remove the topmost layer (not an overlay). """
        if self._overlay_start == 0:
            return None
        return self.remove(self._layers[self._overlay_start - 1])

    def pop_overlay(self) -> Layer | None:
        """ Remove the topmost overlay. """
        if self._overlay_start >= len(self._layers):
            return None
        return self.remove(self._layers[-1])

    def remove(self, layer: "Layer | type[Layer]") -> Layer | None:
        """ Remove (and detach) a layer or overlay, also a suspended one. None if it isn't here. """
        found = self.get(layer, include_suspended=True)
        if found is None:
            return None
        if found._suspended_:
            self._suspended.remove(found)
            found._suspended_ = False
        else:
            index = self._index(found)
            del self._layers[index]
            if index < self._overlay_start:
                self._overlay_start -= 1
        self._detach(found)
        return found

    def replace(self, old: "Layer | type[Layer]", new: Layer, suspend: bool = False) -> bool:
        """
        Put `new` in `old`'s slot. `old` is detached, or with `suspend` kept alive off the
        stack. A `new` that was suspended is resumed rather than attached again. Returns False
        (and changes nothing) when `old` is not in the stack.
        """
        current = self.get(old)
        if current is None:
            return False
        if new is current:
            return True
        resuming = new._suspended_ and any(layer is new for layer in self._suspended)
        if not resuming:
            self._check_new(new)
        index = self._index(current)

        if suspend:
            current._suspended_ = True
            self._suspended.append(current)
            if self._live:
                current.on_suspend()
        self._layers[index] = new
        if not suspend:
            self._detach(current)

        if resuming:
            self._suspended.remove(new)
            new._suspended_ = False
            if self._live:
                self._attach(new)       # no-op if it is still attached from before
                new.on_resume()
        else:
            self._enter(new)
        return True

    def raise_to_top(self, layer: "Layer | type[Layer]") -> bool:
        """ Move a layer above the other layers (an overlay above the other overlays). """
        found = self.get(layer)
        if found is None:
            return False
        index = self._index(found)
        del self._layers[index]
        if index < self._overlay_start:
            self._layers.insert(self._overlay_start - 1, found)
        else:
            self._layers.append(found)
        return True

    def _check_new(self, layer: Layer) -> None:
        if layer in self or any(candidate is layer for candidate in self._suspended):
            raise ValueError(f"{layer!r} is already in the layer stack")

    # ---------- Lifetime ---------- #
    def attach_all(self) -> None:
        """ Go live: attach everything pushed so far, bottom to top. """
        self._live = True
        for layer in tuple(self._layers):
            self._attach(layer)

    def detach_all(self) -> None:
        """
        Shut down: detach everything top to bottom (the reverse of attaching), suspended
        layers included. One layer failing to tear down must not strand the others, so errors
        are logged and the sweep goes on.
        """
        for layer in [*reversed(self._layers), *reversed(self._suspended)]:
            try:
                self._detach(layer)
            except Exception:
                _log.exception("Error detaching %s", type(layer).__name__)
        self._live = False

    def _enter(self, layer: Layer) -> None:
        if self._live:
            self._attach(layer)

    @staticmethod
    def _attach(layer: Layer) -> None:
        if layer._attached_:
            return
        # Marked before the call: an `on_attach` that raises halfway may already hold
        # resources, and only `on_detach` can release them.
        layer._attached_ = True
        layer.on_attach()

    @staticmethod
    def _detach(layer: Layer) -> None:
        if not layer._attached_:
            return
        layer._attached_ = False
        layer.on_detach()

    # ---------- Per frame ---------- #
    def dispatch_event(self, event: Event) -> bool:
        """ Offer the event to each layer, top to bottom, until one consumes it. """
        for layer in reversed(tuple(self._layers)):
            if event.handled:
                break
            if layer.on_event(event):
                event.handled = True
        return event.handled

    def update(self, dt: float) -> None:
        for layer in reversed(tuple(self._layers)):
            layer.on_update(dt)

    def render(self) -> None:
        for layer in tuple(self._layers):
            layer.on_render()

    def ui_render(self) -> None:
        for layer in tuple(self._layers):
            layer.on_ui_render()
