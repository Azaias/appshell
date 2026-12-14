"""
The strip along the bottom of the window: state on the left, a passing message in the
middle, small readouts on the right.

    bar = app.ui.statusbar
    bar.add_text(lambda: f"{len(doc.lines)} lines", side="right")
    bar.add_text(lambda: f"{app.fps:.0f} fps", side="right")
    bar.add(self.draw_state)                 # any widgets, on the left
    bar.message("Saved notes.txt", "success")

The bar only appears once something was put in it.
"""
import time
from dataclasses import dataclass
from typing import Any, Callable

from imgui_bundle import imgui

from .. import appearance, icons, widgets

_ICONS = {"info": icons.INFO, "success": icons.CHECK, "warning": icons.WARNING, "error": icons.ERROR}


@dataclass(eq=False)
class StatusItem:
    draw: Callable[[], Any]
    side: str = "left"
    order: float = 0.0
    owner: Any = None


class StatusBar:
    def __init__(self):
        self._items: list[StatusItem] = []
        self._message: tuple[str, str, float] | None = None     # text, kind, expires at
        self._used = False
        self._right_width = 0.0
        self.height = 0.0           # as drawn this frame; 0 while hidden

    # ---------- Content ---------- #
    def add(self, draw: Callable[[], Any], side: str = "left", order: float = 0.0, owner: Any = None) -> StatusItem:
        """ Widgets drawn in the bar every frame, on the "left" or the "right". """
        if side not in ("left", "right"):
            raise ValueError('side must be "left" or "right"')
        item = StatusItem(draw, side, order, owner)
        self._items.append(item)
        self._items.sort(key=lambda i: i.order)
        self._used = True
        return item

    def add_text(self, text: "str | Callable[[], str]", side: str = "left", *, tooltip: str = "",
                 on_click: Callable[[], Any] | None = None, color: "str | None" = "text_dim",
                 order: float = 0.0, owner: Any = None) -> StatusItem:
        """
        A piece of text, fixed or computed each frame (an empty string draws nothing).
        `color` is a palette name ("text", "text_dim", "accent", "warning"...); `on_click`
        makes it clickable.
        """
        def draw():
            value = text() if callable(text) else text
            if not value:
                return
            tint = appearance.color(color) if color else widgets.style_color(imgui.Col_.text)
            if on_click is None:
                imgui.text_colored(tint, value)
            else:
                with widgets.colors(text=tint):
                    if imgui.selectable(f"{value}##status_{id(draw)}", False, 0,
                                        imgui.ImVec2(imgui.calc_text_size(value).x, 0))[0]:
                        on_click()
            widgets.tooltip(tooltip)

        return self.add(draw, side, order, owner)

    def remove(self, item: StatusItem) -> None:
        if item in self._items:
            self._items.remove(item)

    def remove_all(self, owner: Any) -> None:
        self._items = [i for i in self._items if i.owner is not owner]

    def message(self, text: str, kind: str = "", duration: float = 5.0) -> None:
        """ Show `text` in the middle of the bar for `duration` seconds (0: until replaced). """
        self._used = True
        self._message = (text, kind, time.monotonic() + duration if duration > 0 else float("inf")) if text else None

    @property
    def visible(self) -> bool:
        return self._used

    # ---------- Drawing ---------- #
    def draw(self) -> None:
        self.height = 0.0
        if not self._used:
            return
        viewport = imgui.get_main_viewport()
        height = imgui.get_frame_height() + round(appearance.fonts.size * 0.25)
        flags = (imgui.WindowFlags_.no_scrollbar.value | imgui.WindowFlags_.no_saved_settings.value
                 | imgui.WindowFlags_.menu_bar.value | imgui.WindowFlags_.no_nav.value)
        pad = imgui.ImVec2(appearance.em(0.5), (height - imgui.get_font_size()) * 0.5)
        imgui.push_style_var(imgui.StyleVar_.frame_padding.value, pad)
        visible = imgui.internal.begin_viewport_side_bar("##appshell_status_bar", viewport, imgui.Dir.down, height, flags)
        imgui.pop_style_var()
        if visible and imgui.begin_menu_bar():
            self.height = height
            try:
                self._draw_contents()
            finally:
                imgui.end_menu_bar()
        imgui.end()

    def _draw_contents(self) -> None:
        spacing = imgui.get_style().item_spacing.x
        for item in [i for i in self._items if i.side == "left"]:
            item.draw()

        right = [i for i in self._items if i.side == "right"]
        # The right-hand group is placed from the width it had last frame.
        right_start = imgui.get_window_width() - self._right_width - appearance.em(0.5)

        if self._message is not None:
            text, kind, expires = self._message
            if time.monotonic() >= expires:
                self._message = None
            else:
                available = right_start - imgui.get_cursor_pos_x() - spacing * 2
                if available > appearance.em(3):
                    icon = _ICONS.get(kind, "")
                    first_line = text.splitlines()[0] if text else ""
                    shown = widgets.ellipsize(f"{icon}  {first_line}" if icon else first_line, available)
                    tint = appearance.color(kind) if kind in _ICONS else widgets.style_color(imgui.Col_.text)
                    imgui.text_colored(tint, shown)
                    if shown.endswith("…") or "\n" in text:
                        widgets.tooltip(text)

        if right:
            imgui.set_cursor_pos_x(max(imgui.get_cursor_pos_x(), right_start))
            start = imgui.get_cursor_pos_x()
            for item in right:
                item.draw()
            self._right_width = imgui.get_cursor_pos_x() - start
        else:
            self._right_width = 0.0
