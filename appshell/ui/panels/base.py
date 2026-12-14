"""
Panels: dockable windows that the UI draws for you.

    from appshell.ui import Panel, icons

    class Outline(Panel):
        title = "Outline"
        icon = icons.LIST
        dock = "left"

        def draw(self):
            for item in self.document.items:
                imgui.selectable(item.name, False)

    class EditorLayer(appshell.Layer):
        def on_attach(self):
            self.outline = self.ui.panels.add(Outline())

        def on_detach(self):
            self.ui.panels.remove(self.outline)

A function is enough for a simple one:

    @app.ui.panels.panel("Stats", dock="right")
    def stats():
        imgui.text(f"{app.fps:.0f} fps")

Panels are drawn before the layers' `on_ui_render`, in the order they were added. A layer
can just as well call `imgui.begin` itself; panels add the default dock position, the
Window menu entry, focus tracking and shortcut scopes.
"""
from typing import Any, Callable

from imgui_bundle import imgui

from .. import appearance


class Panel:
    title: str = ""                 # tab text; also what identifies the panel (keep it unique)
    icon: str = ""                  # shown before the title
    dock: str | None = "center"     # default slot: "left", "right", "top", "bottom", "center"; None floats
    flags: int = 0                  # extra imgui.WindowFlags_
    padding: tuple[float, float] | None = None      # window padding override; (0, 0) for edge-to-edge content
    closable: bool = True           # has a close button (reopened from the Window menu)
    in_menu: bool = True            # listed in the Window menu
    size: tuple[float, float] = (26, 20)    # first size while floating, in em

    open: bool = True
    focused: bool = False           # as of the last frame it was drawn
    hovered: bool = False
    ui = None                       # the `appshell.ui.UI`, while added to it
    _focus_requested: bool = False

    # ---------- To override ---------- #
    def draw(self) -> None:
        """ The panel's content; called between `imgui.begin` and `imgui.end` while it is visible. """

    def on_attach(self) -> None:
        """ Added to the UI (`self.ui` is set). """

    def on_detach(self) -> None:
        """ Removed from the UI, or the application is shutting down. """

    def on_close(self) -> None:
        """ The user closed the panel with its close button. """

    # ---------- For callers ---------- #
    @property
    def window_name(self) -> str:
        """ The ImGui window name: icon and title to show, the title alone as identity. """
        label = f"{self.icon}  {self.title}" if self.icon else self.title
        return f"{label}###{self.title}"

    def focus(self) -> None:
        """ Open the panel and bring it forward (also from behind other tabs). """
        self.open = True
        self._focus_requested = True

    def toggle(self) -> None:
        if self.open:
            self.open = False
        else:
            self.focus()


class FunctionPanel(Panel):
    def __init__(self, title: str, draw: Callable[[], Any], **options):
        self.title = title
        self._draw = draw
        for name, value in options.items():
            if not hasattr(Panel, name) or name.startswith("_"):
                raise TypeError(f"Unknown panel option {name!r}")
            setattr(self, name, value)

    def draw(self) -> None:
        self._draw()


class PanelManager:
    def __init__(self, ui):
        self._ui = ui
        self._panels: list[Panel] = []

    def add(self, panel: "Panel | type[Panel]", *args, **kwargs) -> Panel:
        """ Add a panel (an instance, or a class built here with the arguments). Returns it. """
        if isinstance(panel, type):
            panel = panel(*args, **kwargs)
        if not panel.title:
            raise ValueError(f"{type(panel).__name__} needs a title")
        if any(p.title == panel.title for p in self._panels):
            raise ValueError(f"There already is a panel titled {panel.title!r}")
        panel.ui = self._ui
        self._panels.append(panel)
        self._ui.dock.assign(panel.window_name, panel.dock)
        panel.on_attach()
        return panel

    def panel(self, title: str, **options) -> Callable[[Callable[[], Any]], Callable[[], Any]]:
        """ Decorator: make a panel out of a draw function. Options are `Panel` attributes. """
        def decorate(draw):
            self.add(FunctionPanel(title, draw, **options))
            return draw
        return decorate

    def remove(self, panel: "Panel | str") -> None:
        panel = self.get(panel) if isinstance(panel, str) else panel
        if panel is None or panel not in self._panels:
            return
        self._panels.remove(panel)
        self._ui.dock.assign(panel.window_name, None)
        try:
            panel.on_detach()
        finally:
            panel.ui = None

    def clear(self) -> None:
        for panel in list(reversed(self._panels)):
            self.remove(panel)

    def get(self, which: "str | type[Panel]") -> Panel | None:
        """ The panel with that title, or of that class. """
        for panel in self._panels:
            if (panel.title == which) if isinstance(which, str) else isinstance(panel, which):
                return panel
        return None

    @property
    def focused(self) -> Panel | None:
        return next((p for p in self._panels if p.focused), None)

    def __iter__(self):
        return iter(self._panels)

    def __len__(self) -> int:
        return len(self._panels)

    def draw(self) -> None:
        ui = self._ui
        for panel in list(self._panels):
            if not panel.open:
                panel.focused = panel.hovered = False
                continue
            node = ui.dock.node(panel.dock) if ui.spec.dockspace else 0
            if node:
                imgui.set_next_window_dock_id(node, imgui.Cond_.first_use_ever.value)
            imgui.set_next_window_size(imgui.ImVec2(appearance.em(panel.size[0]), appearance.em(panel.size[1])),
                                       imgui.Cond_.first_use_ever.value)
            if not node:
                # A floating panel first appears in the middle of the window.
                imgui.set_next_window_pos(imgui.get_main_viewport().get_work_center(),
                                          imgui.Cond_.first_use_ever.value, imgui.ImVec2(0.5, 0.5))
            if panel._focus_requested:
                imgui.set_next_window_focus()
                panel._focus_requested = False
            if panel.padding is not None:
                imgui.push_style_var(imgui.StyleVar_.window_padding.value, imgui.ImVec2(*panel.padding))
            visible, still_open = imgui.begin(panel.window_name, True if panel.closable else None, panel.flags)
            if panel.padding is not None:
                imgui.pop_style_var()
            try:
                if visible:
                    panel.focused = imgui.is_window_focused(imgui.FocusedFlags_.root_and_child_windows.value)
                    panel.hovered = imgui.is_window_hovered(imgui.HoveredFlags_.root_and_child_windows.value)
                    if panel.focused:
                        ui.shortcuts.activate(panel.title)
                    panel.draw()
                else:
                    panel.focused = panel.hovered = False
            finally:
                imgui.end()
            if panel.closable and still_open is False:
                panel.open = False
                panel.on_close()
