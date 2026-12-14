"""
The look in effect: theme, UI scale and fonts.

Scaling ImGui's style is cumulative, so the style as it was at start-up is snapshotted and
restored before every re-apply; changing the theme or the scale any number of times never
compounds.

Fonts are rebuilt at the effective scale instead of being stretched, so text stays crisp at
150% or 200%. ImGui locks the font atlas during a frame, so `apply` only marks the fonts
stale and `rebuild_fonts_if_needed` (called between frames) does the work. ImFont handles
change on every rebuild: read them from `fonts` each time, never keep them.
"""
from pathlib import Path

from imgui_bundle import imgui

from ..core.spec import FontSpec
from ..storage.paths import data_path
from . import themes
from .themes import Theme

# Latin-1, general punctuation (… • – —), arrows and the minus sign.
_TEXT_RANGES = [(0x0020, 0x00FF), (0x2000, 0x206F), (0x2190, 0x21FF), (0x2212, 0x2212)]


class Fonts:
    """ The current fonts; replaced on every rebuild. All of them include the icons. """
    regular = None
    bold = None
    title = None            # bold, larger: headings
    mono = None             # the regular font unless FontSpec.mono names one
    large_icons = None      # only the icons listed in FontSpec.large_icons, or None
    size = 16.0             # pixel size of the text fonts at the current scale
    scale = 1.0             # the UI scale the fonts were built for


fonts = Fonts()
theme: Theme = themes.DARK      # the palette in effect

_base_style: dict | None = None
_fonts_scale: float | None = None       # scale the fonts were last built at
_wanted_scale = 1.0
_font_spec = FontSpec()


def accent(alpha: float = 1.0) -> imgui.ImVec4:
    """ The theme's accent colour. """
    return imgui.ImVec4(*theme.accent, alpha)


def color(name: str, alpha: float = 1.0) -> imgui.ImVec4:
    """ A palette colour by name: "success", "warning", "error", "info", "accent", "text", "text_dim"... """
    return themes.vec4(getattr(theme, name), alpha)


def em(count: float = 1.0) -> float:
    """ `count` times the font size: the unit for sizes that should follow the UI scale. """
    return round(fonts.size * count)


def quantize_scale(scale: float) -> float:
    """ A monitor's DPI scale in quarter steps, never below 1. """
    return max(1.0, round(scale * 4) / 4)


def _style_fields(style) -> dict:
    fields = {}
    for name in dir(style):
        if name.startswith("_"):
            continue
        try:
            value = getattr(style, name)
        except Exception:
            continue
        if isinstance(value, (bool, int, float)):
            fields[name] = value
        elif isinstance(value, imgui.ImVec2):
            fields[name] = imgui.ImVec2(value.x, value.y)
    return fields


def apply(theme_name: str, scale: float, accent_color=None, font_spec: FontSpec | None = None) -> Theme:
    """ Set the theme and scale now; the fonts follow at the next `rebuild_fonts_if_needed`. """
    global _base_style, _wanted_scale, _font_spec, _fonts_scale, theme
    style = imgui.get_style()
    if _base_style is None:
        _base_style = _style_fields(style)
    else:
        for name, value in _base_style.items():
            try:
                setattr(style, name, value)
            except Exception:
                pass
    theme = themes.apply(theme_name, accent_color)
    if font_spec is not None and font_spec is not _font_spec:
        _font_spec = font_spec
        _fonts_scale = None
    _wanted_scale = scale
    style.scale_all_sizes(scale)
    imgui.get_io().font_global_scale = 1.0
    return theme


def fonts_stale() -> bool:
    return _fonts_scale != _wanted_scale


def rebuild_fonts_if_needed(backend=None) -> bool:
    """ Rebuild the font atlas at the current scale. Call between ImGui frames. """
    global _fonts_scale
    if not fonts_stale():
        return False
    scale, spec = _wanted_scale, _font_spec
    io = imgui.get_io()
    atlas = io.fonts
    atlas.clear()
    size = round(spec.size * scale)
    regular = _path(spec.regular, "NotoSans-Regular.ttf")
    bold = _path(spec.bold, "NotoSans-SemiBold.ttf")
    fonts.regular = _add_text_font(atlas, regular, size, spec)
    fonts.bold = _add_text_font(atlas, bold, size, spec)
    fonts.title = _add_text_font(atlas, bold, round(spec.title_size * scale), spec)
    fonts.mono = _add_text_font(atlas, Path(spec.mono), size, spec) if spec.mono else fonts.regular
    fonts.large_icons = None
    if spec.large_icons:
        codes = sorted({ord(ch) for ch in spec.large_icons})
        fonts.large_icons = _add_icons(atlas, round(spec.large_icon_size * scale), spec, merge=False,
                                       ranges=[(code, code) for code in codes])
    fonts.size = float(size)
    fonts.scale = scale
    io.font_default = fonts.regular
    atlas.build()
    if backend is not None:
        backend.refresh_fonts()
    _fonts_scale = scale
    return True


def reset() -> None:
    """ Forget everything tied to an ImGui context (it was destroyed). """
    global _base_style, _fonts_scale, _wanted_scale, theme
    _base_style = None
    _fonts_scale = None
    _wanted_scale = 1.0
    theme = themes.DARK
    fonts.regular = fonts.bold = fonts.title = fonts.mono = fonts.large_icons = None
    fonts.size, fonts.scale = 16.0, 1.0


def _path(custom, default_name: str) -> Path:
    return Path(custom) if custom else data_path("fonts", default_name)


def _flat(ranges) -> list[int]:
    flat = []
    for first, last in ranges:
        flat += [int(first), int(last)]
    return flat + [0]


def _add_text_font(atlas, path: Path, size: int, spec: FontSpec):
    config = imgui.ImFontConfig()
    config.pixel_snap_h = True
    font = atlas.add_font_from_file_ttf(str(path), size, config, _flat([*_TEXT_RANGES, *spec.extra_ranges]))
    _add_icons(atlas, size, spec, merge=True, ranges=[tuple(spec.icon_range)])
    return font


def _add_icons(atlas, text_size: int, spec: FontSpec, *, merge: bool, ranges):
    config = imgui.ImFontConfig()
    config.merge_mode = merge
    config.pixel_snap_h = True
    if merge:
        # Slightly smaller than the text and nudged down, so icons sit centred on the line;
        # a fixed advance so rows of icon + label line up.
        icon_size = round(text_size * 0.86)
        config.glyph_min_advance_x = round(text_size * 1.1)
        config.glyph_offset = imgui.ImVec2(0, round(text_size * 0.04))
    else:
        icon_size = text_size
    return atlas.add_font_from_file_ttf(str(_path(spec.icons, "FontAwesome6-Solid.otf")), icon_size, config, _flat(ranges))
