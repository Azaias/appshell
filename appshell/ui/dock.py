"""
The dock space that fills the window between the title bar and the status bar, and its
default layout.

Panels say where they belong by slot name ("left", "right", "top", "bottom", "center"); the
first time the application runs (and on Reset Layout) the dock space is split accordingly.
After that the user's own arrangement is what is saved and restored.

    app.ui.dock.ratios["left"] = 0.22            # fraction of the window the left slot takes
    app.ui.dock.assign("My Window", "bottom")    # a window drawn with imgui.begin, not a Panel

For a layout the slots can't express, build it yourself:

    def build(dock):
        left, rest = dock.split(dock.id, "left", 0.2)
        top, bottom = dock.split(left, "up", 0.5)
        dock.place("Outline", top)
        dock.place("Layers", bottom)
        dock.place("Canvas", rest)

    app.ui.dock.builder = build
"""
from typing import Callable

from imgui_bundle import imgui

SLOTS = ("left", "right", "top", "bottom", "center")
_DIRECTIONS = {"left": imgui.Dir.left, "right": imgui.Dir.right, "up": imgui.Dir.up, "top": imgui.Dir.up,
               "down": imgui.Dir.down, "bottom": imgui.Dir.down}


class DockSpace:
    def __init__(self, passthrough: bool = True):
        self.id = 0                                 # the dock space's node id, once drawn
        self.passthrough = passthrough
        self.ratios: dict[str, float] = {"left": 0.20, "right": 0.25, "top": 0.25, "bottom": 0.28}
        self.builder: Callable[["DockSpace"], None] | None = None
        self._assigned: dict[str, str] = {}         # window name -> slot
        self._nodes: dict[str, int] = {}            # slot -> node id, for the layout built this run
        self._rebuild = False

    def assign(self, window_name: str, slot: str | None) -> None:
        """ Where a window goes in the default layout (None: it floats). """
        if slot is None:
            self._assigned.pop(window_name, None)
            return
        if slot not in SLOTS:
            raise ValueError(f"Unknown dock slot {slot!r}; use one of {', '.join(SLOTS)}")
        self._assigned[window_name] = slot

    def reset(self) -> None:
        """ Rebuild the default layout at the start of the next frame. """
        self._rebuild = True

    def node(self, slot: str | None) -> int:
        """
        The dock node to put a new window of that slot in: the slot's own node when the
        layout was built this run, else the dock space (ImGui then picks its central node).
        """
        if slot is None:
            return 0
        return self._nodes.get(slot, self.id)

    def central_rect(self) -> tuple[float, float, float, float] | None:
        """
        (x, y, width, height) of the central node, in window coordinates from the top left:
        the part of the window no side panel covers. None before the first frame.
        """
        if not self.id:
            return None
        node = imgui.internal.dock_builder_get_central_node(self.id)
        if node is None:
            return None
        origin = imgui.get_main_viewport().pos
        return (node.pos.x - origin.x, node.pos.y - origin.y, node.size.x, node.size.y)

    # ---------- For custom builders ---------- #
    def split(self, node: int, direction: str, ratio: float) -> tuple[int, int]:
        """ Split a node; returns (the new node on that side, the rest). """
        _, at_direction, rest = imgui.internal.dock_builder_split_node_py(node, _DIRECTIONS[direction], ratio)
        return at_direction, rest

    def place(self, window_name: str, node: int) -> None:
        imgui.internal.dock_builder_dock_window(window_name, node)

    # ---------- Drawing ---------- #
    def draw(self) -> None:
        flags = imgui.DockNodeFlags_.passthru_central_node.value if self.passthrough else 0
        self.id = imgui.dock_space_over_viewport(0, imgui.get_main_viewport(), flags)
        if self._rebuild:
            self._rebuild = False
            self._build()

    def _build(self) -> None:
        internal = imgui.internal
        root = self.id
        internal.dock_builder_remove_node(root)
        internal.dock_builder_add_node(root, internal.DockNodeFlagsPrivate_.dock_space.value)
        internal.dock_builder_set_node_size(root, imgui.get_main_viewport().work_size)
        self._nodes = {}
        if self.builder is not None:
            self.builder(self)
        else:
            used = set(self._assigned.values())
            rest = root
            # Left and right take the full height; top and bottom split what is between them.
            # Ratios are fractions of the window, so each split is of what is left by then.
            remaining = {"left": 1.0, "top": 1.0}
            for slot in ("left", "right", "top", "bottom"):
                if slot in used:
                    axis = "left" if slot in ("left", "right") else "top"
                    ratio = max(0.05, min(0.9, self.ratios[slot] / max(remaining[axis], 0.05)))
                    self._nodes[slot], rest = self.split(rest, slot, ratio)
                    remaining[axis] -= self.ratios[slot]
            self._nodes["center"] = rest
            for window_name, slot in self._assigned.items():
                internal.dock_builder_dock_window(window_name, self._nodes[slot])
        internal.dock_builder_finish(root)
