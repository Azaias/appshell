"""
Specifications: plain data that describes the application before it starts.

They are dataclasses with sensible defaults, so `main()` stays declarative and the values
can be saved and loaded (`to_dict` / `from_dict`), for instance to remember the window size
a user chose.
"""
from dataclasses import asdict, dataclass, field, fields, is_dataclass
from os import PathLike
from typing import Any

AnyPath = str | PathLike


class _Spec:
    def to_dict(self) -> dict[str, Any]:
        """ The spec as JSON-friendly data (paths become strings, classes are left out). """
        return _plain(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]):
        """ Build a spec from `to_dict` data; unknown keys are ignored, missing ones keep their default. """
        kwargs = {}
        for f in fields(cls):
            if f.name not in data:
                continue
            value = data[f.name]
            default = f.default_factory() if callable(f.default_factory) else None
            if is_dataclass(default) and isinstance(value, dict):
                value = type(default).from_dict(value)
            elif "tuple" in str(f.type):
                value = _tuples(value)          # JSON has no tuples: lists come back
            kwargs[f.name] = value
        return cls(**kwargs)


def _tuples(value):
    return tuple(_tuples(item) for item in value) if isinstance(value, list) else value


def _plain(value):
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items() if not isinstance(v, type)}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, PathLike):
        return str(value)
    return value


@dataclass
class GraphicsSpec(_Spec):
    """ The OpenGL context (core profile). """
    major_version: int = 3
    minor_version: int = 3
    samples: int = 4              # MSAA samples of the window's framebuffer; 0 or 1 turns it off
    depth_bits: int = 24
    stencil_bits: int = 8

    @property
    def version_code(self) -> int:
        return self.major_version * 100 + self.minor_version * 10

    @property
    def glsl_version(self) -> str:
        return f"#version {self.version_code}"


@dataclass
class WindowSpec(_Spec):
    title: str = ""               # empty: the application's name
    width: int = 1280             # client area, at 100% display scale (see `scale_to_monitor`)
    height: int = 720
    min_width: int = 0            # 0: no limit
    min_height: int = 0
    resizable: bool = True
    vsync: bool = True
    maximized: bool = False
    decorated: bool = True        # False: no title bar and no border at all
    # The application draws its own title bar and the OS one is left out (the resize border
    # stays). None decides by itself: on when the UI has a title bar and the platform supports
    # it (Windows with the `glfw_extended` GLFW build); otherwise the OS title bar is used.
    custom_titlebar: bool | None = None
    scale_to_monitor: bool = True  # multiply width/height by the monitor's DPI scale
    centered: bool = True
    icon: AnyPath | None = None   # any image Pillow can open
    redraw_on_resize: bool = True  # keep rendering while the user drags the window border
    # Colour the framebuffer is cleared to each frame. None: the UI theme's backdrop.
    clear_color: tuple[float, float, float, float] | None = None
    graphics: GraphicsSpec = field(default_factory=GraphicsSpec)


@dataclass
class FontSpec(_Spec):
    """
    UI fonts. Paths left as None use the fonts shipped with the package (Noto Sans and
    Font Awesome 6 Free). Sizes are in pixels at 100% scale.
    """
    regular: AnyPath | None = None
    bold: AnyPath | None = None
    mono: AnyPath | None = None       # None: `fonts.mono` is the regular font
    icons: AnyPath | None = None      # an icon font merged into the text fonts
    size: float = 16.0
    title_size: float = 24.0
    # First and last code point of the icons to merge. The default covers Font Awesome 6.
    icon_range: tuple[int, int] = (0xE005, 0xF8FF)
    # Icons also baked large and crisp, for empty states and the like (`fonts.large_icons`).
    large_icons: str = ""
    large_icon_size: float = 48.0
    # Extra text glyph ranges as (first, last) pairs, added to Latin-1, punctuation and arrows.
    extra_ranges: tuple[tuple[int, int], ...] = ()


@dataclass
class UISpec(_Spec):
    """ The ImGui-based user interface and the application chrome drawn around it. """
    enabled: bool = True
    # ----- ImGui -----
    docking: bool = True
    viewports: bool = True        # panels can be dragged out of the main window into their own
    keyboard_nav: bool = True
    gamepad_nav: bool = False
    # ----- Look -----
    theme: str = "dark"           # see `appshell.ui.themes`
    accent: tuple[float, float, float] | None = None   # None: the theme's own accent
    scale: float = 0.0            # 0: follow the monitor's DPI scale
    fonts: FontSpec = field(default_factory=FontSpec)
    # ----- Chrome -----
    titlebar: bool = True         # title bar with menus (custom-drawn where supported, else a menu bar)
    logo: AnyPath | None = None   # image shown at the left of a custom title bar; None: the window icon
    dockspace: bool = True        # a dock space filling the window that panels dock into
    # Let the middle of the dock space show (and pass input to) what layers render underneath.
    dock_passthrough: bool = True
    statusbar: bool = True
    window_menu: bool = True      # a "Window" menu listing panels, Reset Layout and the shortcut list
    # Remember the panel layout between runs (in the application's user directory).
    remember_layout: bool = True
    # Keep mouse and keyboard events away from layers while the UI is using them.
    block_events: bool = True


@dataclass
class ApplicationSpec(_Spec):
    name: str = "Application"
    fps_limit: int = 0            # 0: unlimited (vsync still applies)
    window: WindowSpec = field(default_factory=WindowSpec)
    ui: UISpec = field(default_factory=UISpec)
    # Where per-user files go (window placement, panel layout). None: a folder named after
    # the application in the OS's per-user location, see `appshell.storage.paths.user_dir`.
    user_dir: AnyPath | None = None
    remember_window: bool = True  # restore the window's size, position and maximized state
    # The windowing backend, an `appshell.core.Window` subclass. None: GLFW.
    window_class: type | None = None
