"""
The application's own title bar: the main menu bar drawn taller, with a logo, the menus, the
window title in the middle and minimize / maximize / close buttons on the right.

The window is created without the OS title bar (`WindowSpec.custom_titlebar`); the OS still
provides the resize borders. It asks, for every mouse move, whether the cursor is over
draggable title bar space: answering yes over empty space gives native dragging, snapping
and double-click to maximize. The answer comes from the previous frame's hover state, which
is current enough at frame rate.

Where a custom title bar isn't available (or is turned off) the same menus appear in an
ordinary menu bar under the OS title bar.

Menus are registered rather than drawn by one layer, so several layers can each contribute:

    def on_attach(self):
        self.ui.menus.add("File", self.draw_file_menu, owner=self)

    def draw_file_menu(self):
        if imgui.menu_item("Open...", "Ctrl+O", False)[0]:
            ...

    def on_detach(self):
        self.ui.menus.remove_all(self)
"""
from dataclasses import dataclass
from typing import Any, Callable

from imgui_bundle import imgui

from .. import appearance, widgets

_CLOSE_HOVERED = (0.77, 0.17, 0.11, 1.0)     # the close button's red on Windows
_CLOSE_ACTIVE = (0.62, 0.14, 0.09, 1.0)


@dataclass(eq=False)
class MenuEntry:
    label: str                      # empty: `draw` puts widgets straight into the bar
    draw: Callable[[], Any]
    order: float = 0.0
    owner: Any = None
    enabled: Callable[[], bool] | None = None
    visible: Callable[[], bool] | None = None

    @property
    def shown(self) -> bool:
        return self.visible is None or bool(self.visible())


class MenuBar:
    """ The menus of the title bar (or menu bar), in `order`, then in the order they were added. """

    def __init__(self):
        self._entries: list[MenuEntry] = []

    def add(self, label: str, draw: Callable[[], Any], order: float = 0.0, owner: Any = None,
            enabled: Callable[[], bool] | None = None, visible: Callable[[], bool] | None = None) -> MenuEntry:
        """
        A drop-down menu; `draw()` runs while it is open and adds the items. `enabled()`
        greys it out and `visible()` hides it, both asked every frame.
        """
        entry = MenuEntry(label, draw, order, owner, enabled, visible)
        self._entries.append(entry)
        self._entries.sort(key=lambda e: e.order)       # stable
        return entry

    def add_widget(self, draw: Callable[[], Any], order: float = 0.0, owner: Any = None) -> MenuEntry:
        """ Widgets drawn directly in the bar, among the menus (a button, a mode switch). """
        return self.add("", draw, order, owner)

    def remove(self, entry: "MenuEntry | str") -> None:
        self._entries = [e for e in self._entries if e is not entry and (not e.label or e.label != entry)]

    def remove_all(self, owner: Any) -> None:
        self._entries = [e for e in self._entries if e.owner is not owner]

    def __len__(self) -> int:
        return len(self._entries)

    def __iter__(self):
        return iter(self._entries)

    def any_shown(self) -> bool:
        return any(entry.shown for entry in self._entries)

    def draw(self) -> None:
        for entry in list(self._entries):
            if not entry.shown:
                continue
            if not entry.label:
                entry.draw()
            elif imgui.begin_menu(entry.label, entry.enabled() if entry.enabled is not None else True):
                try:
                    entry.draw()
                finally:
                    imgui.end_menu()


def reserve_hidden_edges(window) -> None:
    """
    Claim the strips a maximized window has off-screen (`Window.get_hidden_insets`) before
    anything else is laid out, so the title bar, the panels and the status bar stay visible.
    """
    left, top, right, bottom = window.get_hidden_insets()
    if not (left or top or right or bottom):
        return
    viewport = imgui.get_main_viewport()
    flags = (imgui.WindowFlags_.no_decoration.value | imgui.WindowFlags_.no_inputs.value
             | imgui.WindowFlags_.no_saved_settings.value | imgui.WindowFlags_.no_nav.value
             | imgui.WindowFlags_.no_background.value)
    for name, direction, size in (("top", imgui.Dir.up, top), ("bottom", imgui.Dir.down, bottom),
                                  ("left", imgui.Dir.left, left), ("right", imgui.Dir.right, right)):
        if size > 0:
            imgui.internal.begin_viewport_side_bar(f"##hidden_{name}", viewport, direction, float(size), flags)
            imgui.end()


class Titlebar:
    def __init__(self):
        self.custom = False
        # Whether the cursor is over draggable title bar space (what the OS hit test reads).
        self.caption_hovered = False
        # Screen rectangles of the window buttons as drawn this frame, by name
        # ("minimize", "maximize", "close"): for UI tests and tutorials.
        self.button_rects: dict[str, tuple[imgui.ImVec2, imgui.ImVec2]] = {}
        self.height = 0.0               # as drawn this frame; 0 when there is no bar
        self.show_title = True

    def attach(self, window) -> None:
        self.custom = window.has_custom_titlebar
        if self.custom:
            window.set_titlebar_hit_test(lambda: self.caption_hovered)

    def draw(self, window, menus: MenuBar, request_close: Callable[[], Any], logo: int | None = None) -> None:
        if not self.custom:
            self.height = 0.0
            if menus.any_shown() and imgui.begin_main_menu_bar():
                self.height = imgui.get_window_height()
                menus.draw()
                imgui.end_main_menu_bar()
            return

        height = float(round(appearance.fonts.size * 2.25))
        style = imgui.get_style()
        # The menu bar takes its height from the frame padding at Begin, and centres the menu
        # labels with it.
        imgui.push_style_var(imgui.StyleVar_.frame_padding.value,
                             imgui.ImVec2(style.frame_padding.x, (height - imgui.get_font_size()) * 0.5))
        opened = imgui.begin_main_menu_bar()
        imgui.pop_style_var()
        if not opened:
            self.caption_hovered = False
            self.height = 0.0
            return
        self.height = height

        focused = window.is_focused()
        top_left = imgui.get_window_pos()
        width = imgui.get_window_width()
        draw_list = imgui.get_window_draw_list()

        # The logo, in a square as tall as the bar; without one the menus start at the edge.
        if logo is not None:
            size = round(height * 0.52)
            lo = imgui.ImVec2(top_left.x + round((height - size) * 0.5), top_left.y + round((height - size) * 0.5))
            draw_list.add_image(logo, lo, imgui.ImVec2(lo.x + size, lo.y + size), imgui.ImVec2(0, 0),
                                imgui.ImVec2(1, 1), widgets.col32(1, 1, 1, 1.0 if focused else 0.55))
            imgui.set_cursor_pos_x(height - style.item_spacing.x)
        menus.draw()
        menus_end = imgui.get_cursor_screen_pos().x

        button_width = round(46 * appearance.fonts.scale)
        buttons_x = top_left.x + width - button_width * 3
        if self.show_title:
            self._draw_title(draw_list, window.get_title(), top_left, width, height, menus_end, buttons_x, focused)
        maximized = window.is_maximized()
        self.button_rects = {}
        if self._button("minimize", buttons_x, top_left.y, button_width, height, focused):
            window.minimize()
        if self._button("restore" if maximized else "maximize", buttons_x + button_width, top_left.y,
                        button_width, height, focused):
            window.restore() if maximized else window.maximize()
        if self._button("close", buttons_x + button_width * 2, top_left.y, button_width, height, focused):
            request_close()     # the polite path: a layer may still ask about unsaved changes

        # Draggable: inside the bar, left of the buttons, not over a menu or a widget, and no
        # menu open. A modal dialog blocks ImGui hovering, but dragging the window should
        # still work then.
        modal = imgui.internal.get_top_most_popup_modal() is not None
        any_popup = imgui.is_popup_open("", imgui.PopupFlags_.any_popup_id.value | imgui.PopupFlags_.any_popup_level.value)
        self.caption_hovered = (
            imgui.is_window_hovered(imgui.HoveredFlags_.allow_when_blocked_by_popup.value)
            and imgui.get_mouse_pos().x < buttons_x
            and not imgui.is_any_item_hovered()
            and (modal or not any_popup)
        )
        imgui.end_main_menu_bar()

    @staticmethod
    def _draw_title(draw_list, title: str, top_left, width: float, height: float, menus_end: float,
                    buttons_x: float, focused: bool) -> None:
        """ Centred on the window, but never over the menus or the buttons. """
        margin = appearance.em(1.0)
        room = buttons_x - menus_end - margin * 2
        if not title or room < appearance.em(2.5):
            return
        text = widgets.ellipsize(title, room)
        text_width = imgui.calc_text_size(text).x
        x = top_left.x + (width - text_width) * 0.5
        x = max(menus_end + margin, min(x, buttons_x - margin - text_width))
        y = top_left.y + (height - imgui.get_font_size()) * 0.5
        color = imgui.get_color_u32(imgui.Col_.text.value if focused else imgui.Col_.text_disabled.value, 0.85)
        draw_list.add_text(imgui.ImVec2(round(x), round(y)), color, text)

    def _button(self, kind: str, x: float, y: float, width: float, height: float, focused: bool) -> bool:
        imgui.set_cursor_screen_pos(imgui.ImVec2(x, y))
        clicked = imgui.invisible_button(f"##titlebar_{kind}", imgui.ImVec2(width, height))
        hovered, held = imgui.is_item_hovered(), imgui.is_item_active()
        lo, hi = imgui.get_item_rect_min(), imgui.get_item_rect_max()
        self.button_rects["maximize" if kind == "restore" else kind] = (lo, hi)
        draw_list = imgui.get_window_draw_list()
        close = kind == "close"
        if hovered or held:
            if close:
                fill = widgets.col32(*(_CLOSE_ACTIVE if held else _CLOSE_HOVERED))
            else:
                # A veil of the text colour: lightens a dark bar, darkens a light one.
                tint = 1.0 if appearance.theme.dark else 0.0
                fill = widgets.col32(tint, tint, tint, 0.14 if held else 0.08)
            draw_list.add_rect_filled(lo, hi, fill)
        if close and (hovered or held):
            color = widgets.col32(1.0, 1.0, 1.0, 1.0)
        else:
            color = imgui.get_color_u32(imgui.Col_.text.value if focused else imgui.Col_.text_disabled.value)
        _draw_glyph(draw_list, kind, (lo.x + hi.x) * 0.5, (lo.y + hi.y) * 0.5, color)
        return clicked


def _draw_glyph(draw_list, kind: str, cx: float, cy: float, color: int) -> None:
    """
    Thin line glyphs in the style of the OS's own caption buttons, crisp at any scale. All of
    them fill the same square of whole pixels, so the X is exactly as big as the window
    square. Straight strokes are filled rectangles on that grid (ImGui's add_line and
    add_rect shift by half a pixel themselves, which smears a 1 px stroke over two rows).
    """
    scale = appearance.fonts.scale
    size = 2 * round(5 * scale)
    t = max(1, round(scale))
    x0, y0 = round(cx - size / 2), round(cy - size / 2)
    x1, y1 = x0 + size, y0 + size

    def fill(ax, ay, bx, by):
        draw_list.add_rect_filled(imgui.ImVec2(ax, ay), imgui.ImVec2(bx, by), color)

    def frame(ax, ay, bx, by):
        fill(ax, ay, bx, ay + t)
        fill(ax, by - t, bx, by)
        fill(ax, ay + t, ax + t, by - t)
        fill(bx - t, ay + t, bx, by - t)

    if kind == "minimize":
        y = y0 + (size - t) // 2
        fill(x0, y, x1, y + t)
    elif kind == "maximize":
        frame(x0, y0, x1, y1)
    elif kind == "restore":
        offset = round(2 * scale)
        # The front square, and the visible corner of the one behind it.
        frame(x0, y0 + offset, x1 - offset, y1)
        fill(x0 + offset, y0, x1, y0 + t)
        fill(x1 - t, y0 + t, x1, y1 - offset)
        fill(x0 + offset, y0 + t, x0 + offset + t, y0 + offset)
        fill(x1 - offset, y1 - offset - t, x1 - t, y1 - offset)
    elif kind == "close":
        # Corner to corner of the square; add_line adds the half pixel that puts these on pixel centres.
        draw_list.add_line(imgui.ImVec2(x0 - 0.5, y0 - 0.5), imgui.ImVec2(x1 - 0.5, y1 - 0.5), color, float(t))
        draw_list.add_line(imgui.ImVec2(x0 - 0.5, y1 - 0.5), imgui.ImVec2(x1 - 0.5, y0 - 0.5), color, float(t))
