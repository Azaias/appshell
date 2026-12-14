"""
Every keyboard shortcut in one registry: it dispatches them, labels menu items with them
and feeds the cheat sheet (F1), so the three can't drift apart.

    save = app.ui.shortcuts.add("Ctrl+S", "Save", self.save, allow_while_typing=True)
    app.ui.shortcuts.add("Delete", "Delete the selected item", self.delete, scope="Outline")
    ...
    if imgui.begin_menu("File"):
        save.menu_item()

Shortcuts are matched against `KeyPressEvent`s before layers see them; a shortcut that runs
consumes its key press. Actions run between frames (not inside an ImGui window), so they
should change state rather than draw.
"""
from dataclasses import dataclass, field
from typing import Any, Callable

from imgui_bundle import imgui

from ..core.event import KeyPressEvent
from ..core.input import Key
from . import appearance, widgets

GLOBAL = "General"      # heading of unscoped shortcuts in the cheat sheet

_KEY_ALIASES = {
    "ESC": Key.ESCAPE, "RETURN": Key.ENTER, "DEL": Key.DELETE, "INS": Key.INSERT, "PGUP": Key.PAGE_UP,
    "PGDN": Key.PAGE_DOWN, "PLUS": Key.EQUAL, "=": Key.EQUAL, "-": Key.MINUS, ",": Key.COMMA, ".": Key.PERIOD,
    "/": Key.SLASH, "\\": Key.BACKSLASH, ";": Key.SEMICOLON, "'": Key.APOSTROPHE, "`": Key.GRAVE_ACCENT,
    "[": Key.LEFT_BRACKET, "]": Key.RIGHT_BRACKET,
}
_KEY_LABELS = {
    Key.EQUAL: "=", Key.MINUS: "-", Key.COMMA: ",", Key.PERIOD: ".", Key.SLASH: "/", Key.BACKSLASH: "\\",
    Key.SEMICOLON: ";", Key.APOSTROPHE: "'", Key.GRAVE_ACCENT: "`", Key.LEFT_BRACKET: "[", Key.RIGHT_BRACKET: "]",
    Key.ESCAPE: "Esc", Key.DELETE: "Del",
}


def parse_chord(chord: str) -> tuple[Key, bool, bool, bool]:
    """ "Ctrl+Shift+S" as (key, ctrl, shift, alt). """
    ctrl = shift = alt = False
    text = chord.replace(" ", "")
    parts = [p for p in text.split("+") if p]
    if text.endswith("++") or text == "+":  # "Ctrl++": the plus key itself
        parts.append("PLUS")
    key = None
    for part in parts:
        upper = part.upper()
        if upper in ("CTRL", "CONTROL", "CMD"):
            ctrl = True
        elif upper == "SHIFT":
            shift = True
        elif upper in ("ALT", "OPTION"):
            alt = True
        elif upper in _KEY_ALIASES:
            key = _KEY_ALIASES[upper]
        elif upper.isdigit() and len(upper) == 1:
            key = Key[f"NUM_{upper}"]
        elif upper in Key.__members__:
            key = Key[upper]
        else:
            raise ValueError(f"Unknown key {part!r} in shortcut {chord!r}")
    if key is None:
        raise ValueError(f"Shortcut {chord!r} names no key")
    return key, ctrl, shift, alt


def key_label(key: Key) -> str:
    if key in _KEY_LABELS:
        return _KEY_LABELS[key]
    name = key.name
    if name.startswith("NUM_") and name[4:].isdigit():
        return name[4:]
    if name.startswith("KP_"):
        return "Num " + name[3:].replace("_", " ").title()
    return name.replace("_", " ").title()


@dataclass(eq=False)
class Shortcut:
    key: Key
    description: str
    action: Callable[[], Any]
    ctrl: bool = False
    shift: bool = False
    alt: bool = False
    # None: works anywhere. Otherwise only while that scope is active: by default while the
    # panel with that title has focus (see `ShortcutRegistry.activate`).
    scope: str | None = None
    enabled: Callable[[], bool] = field(default=lambda: True)
    # Most shortcuts must not fire while the user types in a text field (which has its own
    # undo, copy and paste); saving is the usual exception.
    allow_while_typing: bool = False
    repeat: bool = False             # also fire on key repeat while held
    owner: Any = None                # whoever registered it, for `remove_all(owner)`

    @property
    def keys(self) -> str:
        """ "Ctrl+Shift+S" """
        mods = [name for name, on in (("Ctrl", self.ctrl), ("Shift", self.shift), ("Alt", self.alt)) if on]
        return "+".join([*mods, key_label(self.key)])

    def matches(self, event: KeyPressEvent) -> bool:
        return (event.key == self.key and event.ctrl == self.ctrl and event.shift == self.shift
                and event.alt == self.alt and (self.repeat or not event.repeat))

    def menu_item(self, label: str | None = None, selected: bool = False) -> bool:
        """ A menu item for this shortcut, showing its keys; runs the action when chosen. """
        chosen, _ = imgui.menu_item(label or self.description, self.keys, selected, bool(self.enabled()))
        if chosen:
            self.action()
        return chosen


class ShortcutRegistry:
    def __init__(self):
        self._shortcuts: list[Shortcut] = []
        self._scopes: set[str] = set()          # active this frame
        self._next_scopes: set[str] = set()
        self.window = ShortcutsWindow(self)
        # The key that opens the cheat sheet, unless a shortcut of yours uses it. None: no key.
        self.help_key: Key | None = Key.F1

    def add(self, keys: "str | Key", description: str, action: Callable[[], Any], **options) -> Shortcut:
        """ `keys` is a chord like "Ctrl+Shift+S" or a `Key` (then pass `ctrl=True` etc.). """
        if isinstance(keys, str):
            key, ctrl, shift, alt = parse_chord(keys)
            options = {"ctrl": ctrl, "shift": shift, "alt": alt, **options}
        else:
            key = keys
        shortcut = Shortcut(key, description, action, **options)
        self._shortcuts.append(shortcut)
        return shortcut

    def remove(self, shortcut: Shortcut) -> None:
        if shortcut in self._shortcuts:
            self._shortcuts.remove(shortcut)

    def remove_all(self, owner: Any) -> None:
        """ Remove every shortcut registered with `owner=owner` (a layer in its `on_detach`). """
        self._shortcuts = [s for s in self._shortcuts if s.owner is not owner]

    def __iter__(self):
        return iter(self._shortcuts)

    def __len__(self) -> int:
        return len(self._shortcuts)

    # ---------- Scopes ---------- #
    def activate(self, scope: str) -> None:
        """
        Make a scope's shortcuts available for the next frame's key presses. Call every frame
        the scope applies; focused panels do this for their title by themselves.
        """
        self._next_scopes.add(scope)

    def is_active(self, scope: str | None) -> bool:
        return scope is None or scope in self._scopes

    def end_frame(self) -> None:
        self._scopes, self._next_scopes = self._next_scopes, set()

    # ---------- Dispatch ---------- #
    def handle(self, event: KeyPressEvent, typing: bool = False) -> bool:
        """ Run the shortcut this key press belongs to, if any. Returns whether one ran. """
        candidates = [s for s in self._shortcuts
                      if s.matches(event) and self.is_active(s.scope) and (s.allow_while_typing or not typing)]
        # A panel's own shortcut wins over a global one on the same keys; newer wins over older.
        for shortcut in sorted(reversed(candidates), key=lambda s: s.scope is None):
            if shortcut.enabled():
                shortcut.action()
                return True
        if (self.help_key is not None and event.key == self.help_key and not event.repeat
                and not (event.ctrl or event.shift or event.alt) and not typing):
            self.window.open = not self.window.open
            return True
        return False

    def by_scope(self) -> dict[str, list[Shortcut]]:
        groups: dict[str, list[Shortcut]] = {}
        for shortcut in self._shortcuts:
            groups.setdefault(shortcut.scope or GLOBAL, []).append(shortcut)
        return groups


class ShortcutsWindow:
    """ The cheat sheet: every registered shortcut, grouped by scope. """
    TITLE = "Keyboard Shortcuts"

    def __init__(self, registry: ShortcutRegistry):
        self.registry = registry
        self.open = False
        # More rows to list, e.g. mouse gestures: {"Mouse": [("Wheel", "Zoom"), ...]}
        self.extra: dict[str, list[tuple[str, str]]] = {}

    def draw(self) -> None:
        if not self.open:
            return
        viewport = imgui.get_main_viewport()
        imgui.set_next_window_size(imgui.ImVec2(appearance.em(28), appearance.em(30)), imgui.Cond_.first_use_ever.value)
        imgui.set_next_window_pos(viewport.get_work_center(), imgui.Cond_.first_use_ever.value, imgui.ImVec2(0.5, 0.5))
        visible, self.open = imgui.begin(self.TITLE, self.open, imgui.WindowFlags_.no_docking.value
                                         | imgui.WindowFlags_.no_collapse.value)
        if visible:
            groups = self.registry.by_scope()
            if not groups and not self.extra:
                widgets.empty_state("", "No keyboard shortcuts")
            for scope in sorted(groups, key=lambda s: s != GLOBAL):
                widgets.section(scope)
                self._table(scope, [(s.keys, s.description) for s in groups[scope]])
            for title, rows in self.extra.items():
                widgets.section(title)
                self._table(title, rows)
        imgui.end()

    @staticmethod
    def _table(id: str, rows: list[tuple[str, str]]) -> None:
        if not imgui.begin_table(f"##{id}", 2, imgui.TableFlags_.row_bg.value):
            return
        imgui.table_setup_column("keys", imgui.TableColumnFlags_.width_fixed.value, appearance.em(10))
        imgui.table_setup_column("what", imgui.TableColumnFlags_.width_stretch.value)
        for keys, description in rows:
            imgui.table_next_row()
            imgui.table_next_column()
            with widgets.font(appearance.fonts.bold):
                imgui.text(keys)
            imgui.table_next_column()
            imgui.text(description)
        imgui.end_table()
