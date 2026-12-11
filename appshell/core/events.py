"""
Events: structured notifications pushed to layers the moment something happens.

An event's type is its class. Layers receive events top to bottom and consume one by
returning True from `Layer.on_event` (or from a handler given to `EventDispatcher`), which
stops it from reaching the layers underneath.

Define your own by subclassing `Event`:

    @dataclass
    class DocumentSaved(appshell.Event):
        path: str

    app.raise_event(DocumentSaved("notes.txt"))

There are three ways to react to one, all equivalent:

    def on_event(self, event):                       # 1. a dispatcher
        dispatcher = appshell.EventDispatcher(event)
        dispatcher.dispatch(appshell.MouseButtonPressEvent, self.on_click)
        dispatcher.dispatch(appshell.KeyPressEvent, self.on_key)

    def on_event(self, event):                       # 2. structural pattern matching
        match event:
            case appshell.KeyPressEvent(key=appshell.Key.ESCAPE):
                self.app.stop()
                return True

    @appshell.on(appshell.MouseButtonPressEvent)         # 3. decorated methods
    def on_click(self, event):
        return True
"""
from dataclasses import dataclass, field
from enum import IntEnum, IntFlag, auto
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


class Mod(IntFlag):
    """ Keyboard modifiers held during a key or mouse event (GLFW's bit values). """
    NONE = 0
    SHIFT = 0x0001
    CTRL = 0x0002
    ALT = 0x0004
    SUPER = 0x0008
    CAPS_LOCK = 0x0010
    NUM_LOCK = 0x0020


class MouseButton(IntEnum):
    LEFT = 0
    RIGHT = 1
    MIDDLE = 2
    BUTTON_4 = 3
    BUTTON_5 = 4
    BUTTON_6 = 5
    BUTTON_7 = 6
    BUTTON_8 = 7


class CursorMode(IntEnum):
    NORMAL = 0x00034001
    HIDDEN = 0x00034002      # invisible over the window, otherwise normal
    CAPTURED = 0x00034003    # hidden and locked to the window; only relative motion is meaningful


class Key(IntEnum):
    """ Keyboard keys, named for the US layout (GLFW's key codes). """
    UNKNOWN = -1
    SPACE = 32
    APOSTROPHE = 39
    COMMA = 44
    MINUS = 45
    PERIOD = 46
    SLASH = 47
    NUM_0 = 48
    NUM_1 = 49
    NUM_2 = 50
    NUM_3 = 51
    NUM_4 = 52
    NUM_5 = 53
    NUM_6 = 54
    NUM_7 = 55
    NUM_8 = 56
    NUM_9 = 57
    SEMICOLON = 59
    EQUAL = 61
    A = 65
    B = 66
    C = 67
    D = 68
    E = 69
    F = 70
    G = 71
    H = 72
    I = 73  # noqa: E741
    J = 74
    K = 75
    L = 76
    M = 77
    N = 78
    O = 79  # noqa: E741
    P = 80
    Q = 81
    R = 82
    S = 83
    T = 84
    U = 85
    V = 86
    W = 87
    X = 88
    Y = 89
    Z = 90
    LEFT_BRACKET = 91
    BACKSLASH = 92
    RIGHT_BRACKET = 93
    GRAVE_ACCENT = 96
    ESCAPE = 256
    ENTER = 257
    TAB = 258
    BACKSPACE = 259
    INSERT = 260
    DELETE = 261
    RIGHT = 262
    LEFT = 263
    DOWN = 264
    UP = 265
    PAGE_UP = 266
    PAGE_DOWN = 267
    HOME = 268
    END = 269
    CAPS_LOCK = 280
    SCROLL_LOCK = 281
    NUM_LOCK = 282
    PRINT_SCREEN = 283
    PAUSE = 284
    F1 = 290
    F2 = 291
    F3 = 292
    F4 = 293
    F5 = 294
    F6 = 295
    F7 = 296
    F8 = 297
    F9 = 298
    F10 = 299
    F11 = 300
    F12 = 301
    KP_0 = 320
    KP_1 = 321
    KP_2 = 322
    KP_3 = 323
    KP_4 = 324
    KP_5 = 325
    KP_6 = 326
    KP_7 = 327
    KP_8 = 328
    KP_9 = 329
    KP_DECIMAL = 330
    KP_DIVIDE = 331
    KP_MULTIPLY = 332
    KP_SUBTRACT = 333
    KP_ADD = 334
    KP_ENTER = 335
    KP_EQUAL = 336
    LEFT_SHIFT = 340
    LEFT_CTRL = 341
    LEFT_ALT = 342
    LEFT_SUPER = 343
    RIGHT_SHIFT = 344
    RIGHT_CTRL = 345
    RIGHT_ALT = 346
    RIGHT_SUPER = 347
    MENU = 348

    @classmethod
    def _missing_(cls, value):
        return cls.UNKNOWN


# ---------- Base ---------- #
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


# ---------- Window ---------- #
@dataclass(slots=True, eq=False)
class WindowEvent(Event):
    category: ClassVar[EventCategory] = EventCategory.APPLICATION | EventCategory.WINDOW


@dataclass(slots=True, eq=False)
class WindowCloseEvent(WindowEvent):
    """
    The user asked to close the window (or `Application.request_close()` was called).
    Consume it to keep the application open, for instance to ask about unsaved changes
    first; call `Application.stop()` once it really should quit.
    """


@dataclass(slots=True, eq=False)
class WindowResizeEvent(WindowEvent):
    """ The client area changed size (screen coordinates). """
    width: int
    height: int

    @property
    def size(self) -> tuple[int, int]:
        return (self.width, self.height)


@dataclass(slots=True, eq=False)
class WindowMoveEvent(WindowEvent):
    x: int
    y: int


@dataclass(slots=True, eq=False)
class WindowFocusEvent(WindowEvent):
    focused: bool


@dataclass(slots=True, eq=False)
class WindowMinimizeEvent(WindowEvent):
    minimized: bool


@dataclass(slots=True, eq=False)
class WindowMaximizeEvent(WindowEvent):
    maximized: bool


@dataclass(slots=True, eq=False)
class WindowContentScaleEvent(WindowEvent):
    """ The window moved to a monitor with a different DPI scale (1.0 = 96 dpi). """
    scale: float


@dataclass(slots=True, eq=False)
class FileDropEvent(WindowEvent):
    """ Files or folders dragged from the OS and dropped onto the window. """
    paths: list[str]
    x: float = 0.0
    y: float = 0.0

    @property
    def position(self) -> tuple[float, float]:
        return (self.x, self.y)


# ---------- Keyboard ---------- #
@dataclass(slots=True, eq=False)
class KeyEvent(Event):
    category: ClassVar[EventCategory] = EventCategory.INPUT | EventCategory.KEYBOARD
    key: Key
    mods: Mod = Mod.NONE

    @property
    def ctrl(self) -> bool:
        return bool(self.mods & Mod.CTRL)

    @property
    def shift(self) -> bool:
        return bool(self.mods & Mod.SHIFT)

    @property
    def alt(self) -> bool:
        return bool(self.mods & Mod.ALT)


@dataclass(slots=True, eq=False)
class KeyPressEvent(KeyEvent):
    """ A key went down; `repeat` is True for the repeats the OS sends while it is held. """
    repeat: bool = False


@dataclass(slots=True, eq=False)
class KeyReleaseEvent(KeyEvent):
    pass


@dataclass(slots=True, eq=False)
class TextInputEvent(Event):
    """ A character was typed (after keyboard layout and dead keys). """
    category: ClassVar[EventCategory] = EventCategory.INPUT | EventCategory.KEYBOARD
    text: str


# ---------- Mouse ---------- #
@dataclass(slots=True, eq=False)
class MouseEvent(Event):
    """ Positions are in the main window's client area, in screen coordinates, y down. """
    category: ClassVar[EventCategory] = EventCategory.INPUT | EventCategory.MOUSE
    x: float
    y: float

    @property
    def position(self) -> tuple[float, float]:
        return (self.x, self.y)


@dataclass(slots=True, eq=False)
class MouseMoveEvent(MouseEvent):
    dx: float = 0.0
    dy: float = 0.0


@dataclass(slots=True, eq=False)
class MouseScrollEvent(MouseEvent):
    dx: float = 0.0
    dy: float = 0.0


@dataclass(slots=True, eq=False)
class MouseButtonEvent(MouseEvent):
    category: ClassVar[EventCategory] = EventCategory.INPUT | EventCategory.MOUSE | EventCategory.MOUSE_BUTTON
    button: MouseButton = MouseButton.LEFT
    mods: Mod = Mod.NONE


@dataclass(slots=True, eq=False)
class MouseButtonPressEvent(MouseButtonEvent):
    pass


@dataclass(slots=True, eq=False)
class MouseButtonReleaseEvent(MouseButtonEvent):
    pass
