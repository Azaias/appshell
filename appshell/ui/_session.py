"""
The application's user interface: `app.ui`.

It owns the ImGui frame and the chrome drawn around the layers' own UI: the title bar with
its menus, the status bar, the dock space, registered panels, dialogs, toasts and keyboard
shortcuts. Each frame goes

    chrome and panels  ->  every layer's on_ui_render  ->  dialogs and toasts  ->  present

so a layer's windows dock into the dock space, and dialogs always end up on top.

    app.ui.theme = "light"                      # look: takes effect next frame
    app.ui.menus.add("File", draw_file_menu)    # title bar menus
    app.ui.panels.add(Outline())                # dockable panels
    app.ui.shortcuts.add("Ctrl+S", "Save", save)
    app.ui.notify("Saved", "success")           # a toast
    app.ui.dialogs.confirm("Quit?", on_yes=app.stop)
"""
import logging
from pathlib import Path

from imgui_bundle import imgui

from ..core.event import (Event, KeyPressEvent, MouseButtonPressEvent, MouseMoveEvent, MouseScrollEvent,
                          TextInputEvent, WindowContentScaleEvent)
from ..core.input import CursorMode
from . import appearance, themes
from .chrome.dock import DockSpace
from .chrome.statusbar import StatusBar
from .chrome.titlebar import MenuBar, Titlebar, reserve_hidden_edges
from .dialogs import Dialogs
from .notifications import Notifications
from .panels.base import PanelManager
from .shortcuts import ShortcutRegistry

_log = logging.getLogger("appshell")


class UI:
    def __init__(self, app):
        self.app = app
        self.spec = spec = app.spec.ui
        self.menus = MenuBar()
        self.titlebar = Titlebar()
        self.statusbar = StatusBar()
        self.dock = DockSpace(spec.dock_passthrough)
        self.panels = PanelManager(self)
        self.notifications = Notifications()
        self.shortcuts = ShortcutRegistry()
        self.dialogs = Dialogs(app)
        # Keep mouse and keyboard events from layers while the UI is using them.
        self.block_events = spec.block_events

        themes.get(spec.theme)                  # fail now on a misspelt name, not at the first frame
        self._theme = spec.theme
        self._scale = float(spec.scale)
        self._accent = tuple(spec.accent) if spec.accent is not None else None
        self._look_dirty = True
        self._backend = None
        self._in_frame = False
        self._logo = None                       # a moderngl texture
        self._pass_mouse = False
        self._pass_keyboard = False
        self._content_rect: tuple[float, float, float, float] | None = None
        if spec.window_menu:
            self.menus.add("Window", self._draw_window_menu, order=900,
                           visible=lambda: any(p.in_menu for p in self.panels))

    # ---------- Look ---------- #
    @property
    def theme(self) -> str:
        return self._theme

    @theme.setter
    def theme(self, name: str) -> None:
        themes.get(name)
        self._theme = name
        self._look_dirty = True

    @property
    def accent(self) -> tuple[float, float, float] | None:
        """ The accent colour overriding the theme's own (None: the theme's). """
        return self._accent

    @accent.setter
    def accent(self, color) -> None:
        self._accent = tuple(color)[:3] if color is not None else None
        self._look_dirty = True

    @property
    def scale(self) -> float:
        """ The requested UI scale; 0 follows the monitor (see `effective_scale`). """
        return self._scale

    @scale.setter
    def scale(self, value: float) -> None:
        self._scale = max(0.0, float(value))
        self._look_dirty = True

    @property
    def effective_scale(self) -> float:
        if self._scale > 0:
            return self._scale
        return appearance.quantize_scale(self.app.window.get_content_scale())

    @property
    def palette(self) -> themes.Theme:
        """ The colours of the theme in effect. """
        return appearance.theme

    @property
    def fonts(self) -> appearance.Fonts:
        """ The current fonts (`regular`, `bold`, `title`, `mono`, `large_icons`). Read them each time. """
        return appearance.fonts

    @property
    def backdrop_color(self) -> tuple[float, float, float, float]:
        """ The theme's colour behind everything; what the window is cleared to. """
        palette = appearance.theme
        if self._backend is None:               # not started yet: look the theme up
            theme = themes.get(self._theme)
            palette = theme if isinstance(theme, themes.Theme) else palette
        return (*themes.rgb(palette.backdrop), 1.0)

    # ---------- State ---------- #
    @property
    def is_active(self) -> bool:
        """ Whether the UI is up (between the window's creation and shutdown). """
        return self._backend is not None and self._backend.active

    @property
    def wants_mouse(self) -> bool:
        """ The cursor is over the UI, or the UI holds the mouse. """
        return self.is_active and imgui.get_io().want_capture_mouse

    @property
    def wants_keyboard(self) -> bool:
        """ A UI window has keyboard focus. """
        return self.is_active and imgui.get_io().want_capture_keyboard

    @property
    def wants_text(self) -> bool:
        """ The user is typing into a text field. """
        return self.is_active and imgui.get_io().want_text_input

    @property
    def content_rect(self) -> tuple[float, float, float, float]:
        """
        (x, y, width, height) of the window area the chrome leaves free, in window coordinates
        from the top left: the dock space's central node, or without a dock space what is
        between the title bar and the status bar. This is where a layer's own rendering
        shows; it is as of the last frame drawn.
        """
        if self._content_rect is not None:
            return self._content_rect
        width, height = self.app.window.get_size()
        return (0.0, 0.0, float(width), float(height))

    def allow_events(self, mouse: bool = True, keyboard: bool = True) -> None:
        """
        Let the next frame's input events through to layers even though the UI has the mouse
        or the keyboard. For a panel that shows the layer's own rendering (a canvas, a game
        view): call it each frame the panel is hovered or focused.
        """
        self._pass_mouse = self._pass_mouse or mouse
        self._pass_keyboard = self._pass_keyboard or keyboard

    # ---------- Shorthands ---------- #
    def notify(self, message: str, kind: str = "info", duration: float | None = None) -> None:
        """ Show a toast; `kind` is "info", "success", "warning" or "error". """
        self.notifications.notify(message, kind, duration)

    def status(self, message: str, kind: str = "", duration: float = 5.0) -> None:
        """ Show a passing message in the status bar. """
        self.statusbar.message(message, kind, duration)

    def reset_layout(self) -> None:
        """ Put every panel back in its default place and reopen the closed ones. """
        for panel in self.panels:
            panel.open = True
        self.dock.reset()

    # ---------- Driven by the application ---------- #
    def _attach(self) -> None:
        window = self.app.window
        backend = window.ui_backend
        if backend is None:
            raise RuntimeError(f"{type(window).__name__} did not create a UI backend although the UI is enabled")
        self._backend = backend
        layout_saved = False
        if self.spec.remember_layout:
            path = self.app.user_dir / "layout.ini"
            layout_saved = path.exists()
            imgui.get_io().set_ini_filename(str(path))
        if not layout_saved:
            self.dock.reset()
        if self.spec.titlebar:
            self.titlebar.attach(window)
        self._load_logo()
        self._apply_look()

    def _detach(self) -> None:
        try:
            self.panels.clear()
        finally:
            if self._logo is not None:
                try:
                    self._logo.release()
                except Exception:
                    pass
                self._logo = None
            # The layout is written by ImGui when the window destroys the context.
            self._backend = None
            appearance.reset()

    def _apply_look(self) -> None:
        self._look_dirty = False
        appearance.apply(self._theme, self.effective_scale, self._accent, self.spec.fonts)
        appearance.rebuild_fonts_if_needed(self._backend)
        self.app.window.set_dark_mode(appearance.theme.dark)

    def _load_logo(self) -> None:
        path = self.spec.logo or self.app.window.spec.icon
        gl = getattr(self.app.window, "gl", None)
        if not path or gl is None:
            return
        try:
            from PIL import Image
            with Image.open(Path(path)) as image:
                image = image.convert("RGBA")
                image.thumbnail((128, 128), Image.LANCZOS)
                texture = gl.texture(image.size, 4, image.tobytes())
            texture.build_mipmaps()
            self._logo = texture
        except Exception as error:
            _log.warning("Could not load the title bar logo %s (%s)", path, error)

    def _begin_frame(self) -> None:
        # Themes, scales and fonts change between frames: ImGui locks the font atlas during one.
        if self._look_dirty:
            self._apply_look()
        else:
            appearance.rebuild_fonts_if_needed(self._backend)
        self._pass_mouse = self._pass_keyboard = False
        self._backend.new_frame()
        self._in_frame = True
        try:
            self._draw_chrome()
        except BaseException:
            self._abort_frame()
            raise

    def _draw_chrome(self) -> None:
        spec, window = self.spec, self.app.window
        reserve_hidden_edges(window)
        if spec.titlebar:
            self.titlebar.draw(window, self.menus, self.app.request_close,
                               self._logo.glo if self._logo is not None else None)
        if spec.statusbar:
            self.statusbar.draw()
        rect = None
        if spec.dockspace and spec.docking:
            self.dock.draw()
            rect = self.dock.central_rect()
        if rect is None or rect[2] <= 0 or rect[3] <= 0:        # (the node has no size in its first frame)
            viewport = imgui.get_main_viewport()
            rect = (viewport.work_pos.x - viewport.pos.x, viewport.work_pos.y - viewport.pos.y,
                    viewport.work_size.x, viewport.work_size.y)
        self._content_rect = rect
        self.panels.draw()

    def _end_frame(self) -> None:
        try:
            self.shortcuts.window.draw()
            self.dialogs.draw()
            self.notifications.draw()
        except BaseException:
            self._abort_frame()
            raise
        self.shortcuts.end_frame()
        self._in_frame = False
        self._backend.render()

    def _abort_frame(self) -> None:
        """ Something raised while the UI was being drawn: close the ImGui frame so shutdown is clean. """
        if not self._in_frame:
            return
        self._in_frame = False
        try:
            imgui.end_frame()
        except Exception:
            pass        # windows left open by the failed draw; the context is about to go anyway

    def _filter_event(self, event: Event) -> bool:
        """ Called for every event before the layers: True keeps it from them. """
        if not self.is_active:
            return False
        if isinstance(event, WindowContentScaleEvent):
            if self._scale <= 0:
                self._look_dirty = True         # the window moved to a monitor with another DPI
            return False
        io = imgui.get_io()
        if isinstance(event, KeyPressEvent):
            if self.dialogs.is_open:
                return self.block_events        # a dialog is modal for the keyboard too
            if self.shortcuts.handle(event, typing=io.want_text_input):
                return True
            return self.block_events and io.want_text_input and not self._pass_keyboard
        if isinstance(event, TextInputEvent):
            return self.block_events and io.want_text_input and not self._pass_keyboard
        if isinstance(event, (MouseButtonPressEvent, MouseScrollEvent, MouseMoveEvent)):
            if self.app.window.get_cursor_mode() == CursorMode.CAPTURED:
                return False                    # the application owns a captured cursor
            return self.block_events and io.want_capture_mouse and not self._pass_mouse
        return False

    # ---------- The Window menu ---------- #
    def _draw_window_menu(self) -> None:
        for panel in self.panels:
            if not panel.in_menu:
                continue
            label = f"{panel.icon}  {panel.title}" if panel.icon else panel.title
            if imgui.menu_item(label, "", panel.open)[0]:
                panel.toggle()
        imgui.separator()
        if self.spec.dockspace and imgui.menu_item("Reset Layout", "", False)[0]:
            self.reset_layout()
        if len(self.shortcuts):
            key = self.shortcuts.help_key
            from .shortcuts import key_label
            if imgui.menu_item("Keyboard Shortcuts", key_label(key) if key is not None else "", False)[0]:
                self.shortcuts.window.open = True
