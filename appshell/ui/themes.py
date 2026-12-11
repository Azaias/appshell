"""
Themes: a small palette that is mapped onto all of ImGui's colours, so a new look is a dozen
colours rather than sixty.

    from appshell.ui import themes

    themes.register(themes.Theme(
        name="forest", dark=True,
        text="#DDE5DC", text_dim="#7F8C7E", window="#1B211C", chrome="#141915", backdrop="#101411",
        popup="#222A23", border="#2F3A30", border_soft="#283229",
        frame=("#263027", "#2E3A2F", "#364437"), button=("#2A352B", "#354236", "#404F41"),
        accent=(0.36, 0.78, 0.47),
    ))
    app.ui.theme = "forest"

A theme can also be a function that sets up `imgui.get_style()` itself:
`themes.register_style("mine", lambda style: ...)`.
"""
from dataclasses import dataclass, replace
from typing import Callable

from imgui_bundle import imgui

RGB = tuple[float, float, float]


def rgb(color: "str | tuple") -> RGB:
    """ "#RRGGBB" (or an RGB tuple) as floats. """
    if isinstance(color, str):
        h = color.lstrip("#")
        return (int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255)
    return (float(color[0]), float(color[1]), float(color[2]))


def vec4(color: "str | tuple", alpha: float = 1.0) -> imgui.ImVec4:
    return imgui.ImVec4(*rgb(color), alpha)


def mix(a: "str | tuple", b: "str | tuple", t: float) -> RGB:
    """ `a` moved the fraction `t` towards `b`. """
    a, b = rgb(a), rgb(b)
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def luminance(color: "str | tuple") -> float:
    r, g, b = rgb(color)
    return 0.299 * r + 0.587 * g + 0.114 * b


@dataclass(frozen=True)
class Theme:
    name: str
    dark: bool
    text: str
    text_dim: str
    window: str               # panels and windows
    chrome: str               # title bar, menu bar, tab strip, status bar
    backdrop: str             # behind everything: the empty dock space, the framebuffer clear
    popup: str                # menus, tooltips, dialogs
    border: str
    border_soft: str          # table lines
    frame: tuple[str, str, str]       # input fields: idle, hovered, active
    button: tuple[str, str, str]      # buttons: idle, hovered, active
    accent: RGB = (0.26, 0.59, 0.98)  # selection, focus, the primary action
    success: RGB = (0.45, 0.80, 0.50)
    warning: RGB = (1.00, 0.78, 0.30)
    error: RGB = (1.00, 0.42, 0.38)
    info: RGB = (0.62, 0.74, 0.92)


DARK = Theme(
    name="dark", dark=True,
    text="#DCDFE4", text_dim="#80848C", window="#1E1F22", chrome="#17181A", backdrop="#141516",
    popup="#25272B", border="#34363B", border_soft="#2A2C30",
    frame=("#2B2D31", "#33363B", "#3A3D43"), button=("#2F3136", "#3A3D43", "#45484F"),
)

LIGHT = Theme(
    name="light", dark=False,
    text="#1F2328", text_dim="#6B7480", window="#F6F7F9", chrome="#E8EAEE", backdrop="#DADDE2",
    popup="#FFFFFF", border="#CDD1D8", border_soft="#DFE2E7",
    frame=("#FFFFFF", "#EEF0F4", "#E2E5EA"), button=("#E2E5EA", "#D5D9E0", "#C6CBD4"),
    accent=(0.13, 0.45, 0.90),
    success=(0.13, 0.55, 0.25), warning=(0.72, 0.47, 0.00), error=(0.80, 0.18, 0.15), info=(0.15, 0.40, 0.75),
)

MIDNIGHT = Theme(
    name="midnight", dark=True,
    text="#D6DCE8", text_dim="#7A8499", window="#161A23", chrome="#10131A", backdrop="#0C0E14",
    popup="#1C212C", border="#2A3142", border_soft="#222836",
    frame=("#202634", "#28303F", "#303A4C"), button=("#252C3B", "#2F384A", "#3A455A"),
    accent=(0.49, 0.55, 1.00),
)

_themes: dict[str, "Theme | Callable"] = {}


def register(theme: Theme) -> Theme:
    """ Make a palette theme available under its name. """
    _themes[theme.name] = theme
    return theme


def register_style(name: str, setup: Callable[[imgui.Style], None]) -> None:
    """ Make a theme available that styles ImGui with its own function (called with the style). """
    _themes[name] = setup


def names() -> list[str]:
    return list(_themes)


def get(name: str) -> "Theme | Callable":
    if name not in _themes:
        raise KeyError(f"Unknown theme {name!r}; available: {', '.join(_themes)}")
    return _themes[name]


for _theme in (DARK, LIGHT, MIDNIGHT):
    register(_theme)
register_style("imgui_dark", lambda style: imgui.style_colors_dark(style))
register_style("imgui_light", lambda style: imgui.style_colors_light(style))
register_style("imgui_classic", lambda style: imgui.style_colors_classic(style))


def apply(name: str, accent: RGB | None = None) -> Theme:
    """
    Set ImGui's style to the theme (sizes at 100% scale; the caller scales them). Returns the
    palette in effect, which for a function-styled theme is read back from the style.
    """
    theme = get(name)
    style = imgui.get_style()
    if isinstance(theme, Theme):
        if accent is not None:
            theme = replace(theme, accent=tuple(accent))
        _apply_metrics(style)
        _apply_palette(style, theme)
    else:
        theme(style)
        theme = _palette_from_style(name, style, accent)
    # Every theme gets opaque windows (a see-through floating window is rarely wanted), and
    # square window corners, which windows dragged out of the main one need.
    style.alpha = 1.0
    style.window_rounding = 0.0
    for col in (imgui.Col_.window_bg, imgui.Col_.popup_bg):
        c = style.color_(col.value)
        style.set_color_(col.value, imgui.ImVec4(c.x, c.y, c.z, 1.0))
    return theme


def _apply_metrics(style) -> None:
    """ Spacing and rounding: compact, slightly rounded, one-pixel borders. """
    metrics = {
        "window_padding": imgui.ImVec2(8, 8), "frame_padding": imgui.ImVec2(6, 4),
        "cell_padding": imgui.ImVec2(6, 3), "item_spacing": imgui.ImVec2(8, 5),
        "item_inner_spacing": imgui.ImVec2(5, 4), "indent_spacing": 16.0, "scrollbar_size": 12.0,
        "grab_min_size": 10.0, "window_border_size": 1.0, "child_border_size": 1.0, "popup_border_size": 1.0,
        "frame_border_size": 0.0, "tab_border_size": 0.0, "child_rounding": 4.0, "frame_rounding": 3.0,
        "popup_rounding": 4.0, "scrollbar_rounding": 6.0, "grab_rounding": 3.0, "tab_rounding": 4.0,
        "window_title_align": imgui.ImVec2(0.0, 0.5), "docking_separator_size": 2.0,
        "tab_bar_border_size": 1.0, "tab_bar_overline_size": 2.0, "separator_text_border_size": 1.0,
        "separator_text_padding": imgui.ImVec2(0, 4), "disabled_alpha": 0.45,
    }
    for name, value in metrics.items():
        try:
            setattr(style, name, value)
        except Exception:
            pass
    # The dock node's window-menu triangle only offers "hide tab bar"; it's clutter.
    style.window_menu_button_position = imgui.Dir.none


def _apply_palette(style, t: Theme) -> None:
    c = imgui.Col_
    clear = imgui.ImVec4(0, 0, 0, 0)
    tint = "#FFFFFF" if t.dark else "#000000"       # what hovering lays over a surface

    def accent(alpha: float = 1.0) -> imgui.ImVec4:
        return imgui.ImVec4(*t.accent, alpha)

    grab = t.frame[2]
    colors = {
        c.text: vec4(t.text), c.text_disabled: vec4(t.text_dim),
        c.window_bg: vec4(t.window), c.child_bg: clear, c.popup_bg: vec4(t.popup),
        c.border: vec4(t.border), c.border_shadow: clear,
        c.frame_bg: vec4(t.frame[0]), c.frame_bg_hovered: vec4(t.frame[1]), c.frame_bg_active: vec4(t.frame[2]),
        c.title_bg: vec4(t.chrome), c.title_bg_active: vec4(t.chrome), c.title_bg_collapsed: vec4(t.chrome),
        c.menu_bar_bg: vec4(t.chrome),
        c.scrollbar_bg: clear, c.scrollbar_grab: vec4(grab),
        c.scrollbar_grab_hovered: vec4(mix(grab, t.text, 0.12)), c.scrollbar_grab_active: vec4(mix(grab, t.text, 0.24)),
        c.check_mark: accent(), c.slider_grab: accent(0.75), c.slider_grab_active: accent(),
        c.button: vec4(t.button[0]), c.button_hovered: vec4(t.button[1]), c.button_active: vec4(t.button[2]),
        c.header: accent(0.38 if t.dark else 0.28), c.header_hovered: vec4(tint, 0.06), c.header_active: accent(0.5 if t.dark else 0.4),
        c.separator: vec4(t.border), c.separator_hovered: accent(0.6), c.separator_active: accent(),
        c.resize_grip: clear, c.resize_grip_hovered: accent(0.6), c.resize_grip_active: accent(),
        c.tab: vec4(t.chrome), c.tab_hovered: vec4(t.frame[0] if t.dark else t.window), c.tab_selected: vec4(t.window),
        c.tab_selected_overline: accent(), c.tab_dimmed: vec4(t.chrome),
        c.tab_dimmed_selected: vec4(t.window), c.tab_dimmed_selected_overline: vec4(mix(t.border, t.text, 0.15)),
        c.docking_preview: accent(0.45), c.docking_empty_bg: vec4(t.backdrop),
        c.plot_lines: vec4(mix(t.text_dim, t.text, 0.4)), c.plot_lines_hovered: accent(),
        c.plot_histogram: accent(0.8), c.plot_histogram_hovered: accent(),
        c.table_header_bg: vec4(t.popup if t.dark else t.chrome), c.table_border_strong: vec4(t.border),
        c.table_border_light: vec4(t.border_soft), c.table_row_bg: clear, c.table_row_bg_alt: vec4(tint, 0.025),
        c.text_link: accent(), c.text_selected_bg: accent(0.35), c.drag_drop_target: accent(),
        c.nav_cursor: accent(), c.nav_windowing_highlight: vec4(tint, 0.7),
        c.nav_windowing_dim_bg: vec4("#000000", 0.4 if t.dark else 0.25),
        c.modal_window_dim_bg: vec4("#000000", 0.5 if t.dark else 0.3),
    }
    for col, value in colors.items():
        style.set_color_(col.value, value)


def _palette_from_style(name: str, style, accent: RGB | None) -> Theme:
    """ A palette describing a function-styled theme, for the widgets that draw their own colours. """
    def hexed(col) -> str:
        c = style.color_(col.value)
        return "#{:02X}{:02X}{:02X}".format(*(round(max(0.0, min(1.0, v)) * 255) for v in (c.x, c.y, c.z)))

    c = imgui.Col_
    dark = luminance(hexed(c.window_bg)) < 0.5
    mark = style.color_(c.check_mark.value)
    base = DARK if dark else LIGHT
    return Theme(
        name=name, dark=dark, text=hexed(c.text), text_dim=hexed(c.text_disabled), window=hexed(c.window_bg),
        chrome=hexed(c.menu_bar_bg), backdrop=hexed(c.docking_empty_bg), popup=hexed(c.popup_bg),
        border=hexed(c.border), border_soft=hexed(c.table_border_light),
        frame=(hexed(c.frame_bg), hexed(c.frame_bg_hovered), hexed(c.frame_bg_active)),
        button=(hexed(c.button), hexed(c.button_hovered), hexed(c.button_active)),
        accent=tuple(accent) if accent is not None else (mark.x, mark.y, mark.z),
        success=base.success, warning=base.warning, error=base.error, info=base.info,
    )
