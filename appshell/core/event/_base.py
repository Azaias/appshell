"""
The base of every event, and the ways a layer reacts to one.
"""
from dataclasses import dataclass, field
from enum import IntFlag, auto
from typing import Callable, ClassVar, TypeVar


class EventCategory(IntFlag):
    """ Bit flags for filtering whole families of events cheaply (`event.in_category`). """
    NONE = 0
    APPLICATION = auto()
    WINDOW = auto()
    INPUT = auto()
    KEYBOARD = auto()
    MOUSE = auto()
    MOUSE_BUTTON = auto()
    CUSTOM = auto()


@dataclass(slots=True, eq=False)
class Event:
    """
    Base class of every event. `handled` is set once a layer consumes the event; it then
    stops propagating.

    Your own events subclass it (as `@dataclass(slots=True, eq=False)` when they carry data)
    and are in the CUSTOM category unless they set another.
    """
    category: ClassVar[EventCategory] = EventCategory.CUSTOM
    handled: bool = field(default=False, init=False, repr=False)

    @property
    def name(self) -> str:
        return type(self).__name__

    def in_category(self, category: EventCategory) -> bool:
        return bool(self.category & category)


_E = TypeVar("_E", bound=Event)


class EventDispatcher:
    """
    Routes one event to the handler for its type:

        dispatcher = EventDispatcher(event)
        dispatcher.dispatch(MouseButtonPressEvent, self.on_mouse_pressed)

    The handler runs if the event is an instance of the given class (so a base class such as
    `KeyEvent` catches all its subclasses) and nothing consumed it yet. A truthy return
    consumes the event.
    """
    __slots__ = ("event",)

    def __init__(self, event: Event):
        self.event = event

    def dispatch(self, event_type: type[_E] | tuple[type, ...], handler: Callable[[_E], object]) -> bool:
        """ Returns whether the handler ran. """
        event = self.event
        if event.handled or not isinstance(event, event_type):
            return False
        if handler(event):
            event.handled = True
        return True


def on(*event_types: type[Event]):
    """
    Mark a `Layer` method as the handler for one or more event types. The base
    `Layer.on_event` calls the marked methods (in definition order, base classes first);
    returning True consumes the event.
    """
    if not event_types or not all(isinstance(t, type) and issubclass(t, Event) for t in event_types):
        raise TypeError("@on(...) takes one or more Event classes")

    def decorate(method):
        method._appshell_handles_ = getattr(method, "_appshell_handles_", ()) + tuple(event_types)
        return method
    return decorate
