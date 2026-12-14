"""
Small ImGui building blocks, so buttons, toggles, search fields and empty states look the
same everywhere. All of them are plain functions to call between `imgui.begin` and
`imgui.end` (or in a `Panel.draw`).
"""
import math
import time
from contextlib import contextmanager

from imgui_bundle import imgui

from . import appearance, icons


# ---------- Colours and scopes ---------- #
def col32(r: float, g: float, b: float, a: float = 1.0) -> int:
    return imgui.color_convert_float4_to_u32(imgui.ImVec4(r, g, b, a))


def style_color(col) -> imgui.ImVec4:
    """ A colour of the current style: `style_color(imgui.Col_.text_disabled)`. """
    return imgui.get_style_color_vec4(col.value)


@contextmanager
def font(which):
    """ `with widgets.font(appearance.fonts.bold): ...` (does nothing for None, i.e. before fonts are built). """
    if which is None:
        yield
        return
    imgui.push_font(which)
    try:
        yield
    finally:
        imgui.pop_font()


@contextmanager
def colors(**overrides):
    """ `with widgets.colors(button=vec4, text=vec4): ...` using `imgui.Col_` names. """
    for name, value in overrides.items():
        imgui.push_style_color(getattr(imgui.Col_, name).value, value)
    try:
        yield
    finally:
        imgui.pop_style_color(len(overrides))


@contextmanager
def style(**overrides):
    """ `with widgets.style(frame_rounding=8.0, item_spacing=(4, 4)): ...` using `imgui.StyleVar_` names. """
    for name, value in overrides.items():
        if isinstance(value, (tuple, list)):
            value = imgui.ImVec2(*value)
        imgui.push_style_var(getattr(imgui.StyleVar_, name).value, value)
    try:
        yield
    finally:
        imgui.pop_style_var(len(overrides))


@contextmanager
def disabled(condition: bool = True):
    imgui.begin_disabled(condition)
    try:
        yield
    finally:
        imgui.end_disabled()


# ---------- Text ---------- #
def tooltip(text: str) -> None:
    """ A tooltip for the item just drawn. """
    if text:
        imgui.set_item_tooltip(text)


def text_size(font_, size: float, text: str) -> imgui.ImVec2:
    """ Size of `text` drawn in `font_` at pixel `size`. """
    if font_ is None:
        return imgui.calc_text_size(text)
    imgui.push_font(font_)
    measured, native = imgui.calc_text_size(text), imgui.get_font_size()
    imgui.pop_font()
    k = size / max(native, 1.0)
    return imgui.ImVec2(measured.x * k, measured.y * k)


def ellipsize(text: str, width: float) -> str:
    """ `text` shortened with "…" to fit `width` pixels. """
    if width <= 0 or imgui.calc_text_size(text).x <= width:
        return text
    ellipsis = "…"
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if imgui.calc_text_size(text[:mid] + ellipsis).x <= width:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo] + ellipsis


def centered_text(text: str, color: imgui.ImVec4 | None = None) -> None:
    """ A line of text centred in the window. """
    width = imgui.calc_text_size(text).x
    imgui.set_cursor_pos_x(max(imgui.get_cursor_pos_x(), (imgui.get_window_width() - width) * 0.5))
    if color is not None:
        imgui.text_colored(color, text)
    else:
        imgui.text(text)


def heading(text: str) -> None:
    """ A line in the title font. """
    with font(appearance.fonts.title):
        imgui.text(text)


def section(title: str) -> None:
    """ A separator with a semibold title, for grouping fields. """
    with font(appearance.fonts.bold):
        imgui.separator_text(title)


def badge(text: str, color: imgui.ImVec4 | None = None) -> None:
    """ A small rounded label: a count, a state, a tag. """
    color = color or appearance.accent()
    pad_x, pad_y = appearance.em(0.45), appearance.em(0.1)
    size = imgui.calc_text_size(text)
    pos = imgui.get_cursor_screen_pos()
    # Where text would be drawn on this line (lower after `align_text_to_frame_padding`).
    text_y = pos.y + imgui.internal.get_current_window().dc.curr_line_text_base_offset
    lo = imgui.ImVec2(pos.x, text_y - pad_y)
    hi = imgui.ImVec2(lo.x + size.x + pad_x * 2, text_y + size.y + pad_y)
    draw_list = imgui.get_window_draw_list()
    draw_list.add_rect_filled(lo, hi, imgui.color_convert_float4_to_u32(imgui.ImVec4(color.x, color.y, color.z, 0.18)),
                              (hi.y - lo.y) * 0.5)
    draw_list.add_text(imgui.ImVec2(lo.x + pad_x, text_y), imgui.color_convert_float4_to_u32(color), text)
    imgui.dummy(imgui.ImVec2(hi.x - lo.x, size.y))


def help_marker(text: str) -> None:
    """ A dimmed (?) that explains the thing before it when hovered. """
    imgui.same_line()
    imgui.text_disabled(icons.HELP)
    if imgui.is_item_hovered():
        imgui.set_next_window_size_constraints(imgui.ImVec2(0, 0), imgui.ImVec2(appearance.em(22), 10000))
        if imgui.begin_tooltip():
            imgui.push_text_wrap_pos(appearance.em(21))
            imgui.text_unformatted(text)
            imgui.pop_text_wrap_pos()
            imgui.end_tooltip()


# ---------- Buttons ---------- #
def icon_button(icon: str, tip: str = "", *, active: bool = False, id: str = "",
                size: imgui.ImVec2 | None = None, color: imgui.ImVec4 | None = None) -> bool:
    """ A frameless icon button; `active` shows it pressed (for tool and toggle buttons). """
    overrides = {"button": style_color(imgui.Col_.button_active) if active else imgui.ImVec4(0, 0, 0, 0)}
    if active:
        overrides["text"] = appearance.accent()
    elif color is not None:
        overrides["text"] = color
    with colors(**overrides):
        clicked = imgui.button(f"{icon}##{id or tip or icon}", size or imgui.ImVec2(0, 0))
    tooltip(tip)
    return clicked


def toggle_button(icon: str, value: bool, tip: str = "", id: str = "") -> tuple[bool, bool]:
    """ An icon button that stays pressed while `value` is true. Returns (changed, value). """
    if icon_button(icon, tip, active=value, id=id):
        return True, not value
    return False, value


def primary_button(label: str, size: imgui.ImVec2 | None = None) -> bool:
    """ A button in the accent colour: the one action a dialog or a form is there for. """
    text = imgui.ImVec4(1, 1, 1, 1) if _luminance(appearance.theme.accent) < 0.6 else imgui.ImVec4(0, 0, 0, 1)
    with colors(button=appearance.accent(0.88), button_hovered=appearance.accent(1.0),
                button_active=appearance.accent(0.72), text=text):
        return imgui.button(label, size or imgui.ImVec2(0, 0))


def danger_button(label: str, size: imgui.ImVec2 | None = None) -> bool:
    """ A button for something destructive. """
    r, g, b = (0.78, 0.20, 0.18)
    with colors(button=imgui.ImVec4(r, g, b, 0.9), button_hovered=imgui.ImVec4(r * 1.1, g * 1.1, b * 1.1, 1.0),
                button_active=imgui.ImVec4(r * 0.85, g * 0.85, b * 0.85, 1.0), text=imgui.ImVec4(1, 1, 1, 1)):
        return imgui.button(label, size or imgui.ImVec2(0, 0))


def _luminance(rgb) -> float:
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


def toggle(label: str, value: bool) -> tuple[bool, bool]:
    """ A switch with its label to the right. Returns (changed, value). """
    height = imgui.get_frame_height() * 0.8
    width = round(height * 1.8)
    pos = imgui.get_cursor_screen_pos()
    y = pos.y + (imgui.get_frame_height() - height) * 0.5
    label_text = label.split("##")[0]
    label_width = imgui.calc_text_size(label_text).x
    spacing = imgui.get_style().item_inner_spacing.x if label_text else 0
    clicked = imgui.invisible_button(label, imgui.ImVec2(width + spacing + label_width, imgui.get_frame_height()))
    if clicked:
        value = not value
    hovered = imgui.is_item_hovered()
    draw_list = imgui.get_window_draw_list()
    if value:
        track = appearance.accent(1.0 if hovered else 0.88)
    else:
        # The dimmed text colour reads as "off" on dark and light themes alike.
        track = appearance.color("text_dim", 0.55 if hovered else 0.42)
    radius = height * 0.5
    draw_list.add_rect_filled(imgui.ImVec2(pos.x, y), imgui.ImVec2(pos.x + width, y + height),
                              imgui.color_convert_float4_to_u32(track), radius)
    knob_x = pos.x + (width - radius if value else radius)
    draw_list.add_circle_filled(imgui.ImVec2(knob_x, y + radius), radius - max(2.0, height * 0.12), col32(1, 1, 1, 1))
    if label_text:
        text_y = pos.y + (imgui.get_frame_height() - imgui.get_font_size()) * 0.5
        draw_list.add_text(imgui.ImVec2(pos.x + width + spacing, text_y), imgui.get_color_u32(imgui.Col_.text.value),
                           label_text)
    return clicked, value


# ---------- Fields ---------- #
def search_box(id: str, text: str, hint: str = "Search", width: float = -1.0) -> tuple[bool, str]:
    """ A text field with a search icon and a clear button. Returns (changed, text). """
    imgui.set_next_item_width(width)
    changed, text = imgui.input_text_with_hint(f"##{id}", f"{icons.SEARCH}  {hint}", text)
    if text:
        # The clear button is drawn over the right end of the field.
        lo, hi = imgui.get_item_rect_min(), imgui.get_item_rect_max()
        size = hi.y - lo.y
        backup = imgui.get_cursor_screen_pos()
        imgui.set_cursor_screen_pos(imgui.ImVec2(hi.x - size, lo.y))
        with colors(button=imgui.ImVec4(0, 0, 0, 0)):
            if imgui.button(f"{icons.CLOSE}##clear_{id}", imgui.ImVec2(size, size)):
                text, changed = "", True
        imgui.set_cursor_screen_pos(backup)
    return changed, text


def label_column_width() -> float:
    """
    Width of a form's label column: 7.5 em, but at most 40% of a narrow panel (never under
    4 em), so the values keep room at large UI scales. Call at a line start.
    """
    size = appearance.fonts.size
    return round(min(size * 7.5, max(size * 4.0, imgui.get_content_region_avail().x * 0.4)))


def label(text: str, tip: str = "") -> None:
    """
    The left half of a form row: draws the label and leaves the next widget filling the rest
    of the line. Give that widget a hidden label:

        widgets.label("Speed")
        changed, speed = imgui.slider_float("##speed", speed, 0.0, 10.0)
    """
    column = label_column_width()
    start = imgui.get_cursor_pos_x()
    imgui.align_text_to_frame_padding()
    imgui.text(ellipsize(text, column - imgui.get_style().item_spacing.x))
    tooltip(tip)
    imgui.same_line(start + column)
    imgui.set_next_item_width(-1)


# ---------- Feedback ---------- #
def empty_state(icon: str, title: str, hint: str = "") -> None:
    """ A large faded icon with a line or two of text, centred in the space that is left. """
    avail = imgui.get_content_region_avail()
    fonts = appearance.fonts
    big = fonts.large_icons if fonts.large_icons is not None and _has_glyph(fonts.large_icons, icon) else fonts.title
    icon_size = fonts.size * 2.5
    height = icon_size + imgui.get_text_line_height_with_spacing() * (2 if hint else 1) + 8
    start = imgui.get_cursor_pos()
    imgui.set_cursor_pos_y(start.y + max(0.0, (avail.y - height) * 0.4))
    faded = style_color(imgui.Col_.text_disabled)
    if big is not None:
        pos = imgui.get_cursor_screen_pos()
        x = pos.x + (avail.x - text_size(big, icon_size, icon).x) * 0.5
        imgui.get_window_draw_list().add_text(big, icon_size, imgui.ImVec2(x, pos.y),
                                              imgui.color_convert_float4_to_u32(faded), icon)
        imgui.dummy(imgui.ImVec2(avail.x, icon_size + 8))
    centered_text(title, faded)
    if hint:
        centered_text(hint, imgui.ImVec4(faded.x, faded.y, faded.z, faded.w * 0.8))


def _has_glyph(font_, text: str) -> bool:
    try:
        return bool(text) and font_.find_glyph_no_fallback(ord(text[0])) is not None
    except Exception:
        return False


def spinner(radius: float | None = None, thickness: float | None = None, color: imgui.ImVec4 | None = None) -> None:
    """ An animated arc, for work in progress. Sized to the text line by default. """
    radius = radius if radius is not None else imgui.get_font_size() * 0.45
    thickness = thickness if thickness is not None else max(1.5, radius * 0.25)
    pos = imgui.get_cursor_screen_pos()
    # Centred on where text sits on this line (lower beside framed widgets and in menu bars).
    text_y = pos.y + imgui.internal.get_current_window().dc.curr_line_text_base_offset
    imgui.dummy(imgui.ImVec2(radius * 2, max(radius * 2, imgui.get_font_size())))
    center = imgui.ImVec2(pos.x + radius, text_y + max(radius, imgui.get_font_size() * 0.5))
    start = time.monotonic() * 6.0
    draw_list = imgui.get_window_draw_list()
    draw_list.path_clear()
    for i in range(24):
        a = start + (i / 24) * math.pi * 1.5
        draw_list.path_line_to(imgui.ImVec2(center.x + math.cos(a) * radius, center.y + math.sin(a) * radius))
    draw_list.path_stroke(imgui.color_convert_float4_to_u32(color or appearance.accent()), 0, thickness)


def progress_bar(fraction: float, text: str = "", height: float | None = None) -> None:
    """ A thin rounded progress bar in the accent colour, across the available width. """
    height = height if height is not None else max(4.0, appearance.fonts.size * 0.35)
    width = imgui.get_content_region_avail().x
    pos = imgui.get_cursor_screen_pos()
    draw_list = imgui.get_window_draw_list()
    draw_list.add_rect_filled(pos, imgui.ImVec2(pos.x + width, pos.y + height),
                              imgui.get_color_u32(imgui.Col_.frame_bg.value), height * 0.5)
    fraction = max(0.0, min(1.0, fraction))
    if fraction > 0:
        draw_list.add_rect_filled(pos, imgui.ImVec2(pos.x + max(height, width * fraction), pos.y + height),
                                  imgui.color_convert_float4_to_u32(appearance.accent()), height * 0.5)
    imgui.dummy(imgui.ImVec2(width, height))
    if text:
        imgui.text_disabled(text)
