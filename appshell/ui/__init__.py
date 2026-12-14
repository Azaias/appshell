"""
The UI kit: an ImGui-based interface with the chrome an application needs (title bar and
menus, status bar, dock space, panels, dialogs, toasts, shortcuts), themes and crisp fonts
at any display scale, and a set of small widgets.

    import appshell
    from appshell import ui
    from appshell.ui import imgui, icons

`app.ui` is the `UI` object; everything else here is building blocks to draw with.
"""
from imgui_bundle import imgui

from . import appearance, dragdrop, icons, themes, widgets
from ..platform.imgui_backend import UIBackend
from ._session import UI
from .appearance import accent, color, em, fonts
from .chrome import DockSpace, MenuBar, StatusBar, Titlebar
from .dialogs import Dialog, Dialogs, FileDialog
from .notifications import Notifications, Toast
from .panels import FunctionPanel, LogPanel, Panel, PanelManager
from .shortcuts import Shortcut, ShortcutRegistry, parse_chord
from .themes import Theme
from .widgets import (badge, centered_text, col32, colors, danger_button, disabled, ellipsize, empty_state, font,
                      heading, help_marker, icon_button, label, label_column_width, primary_button, progress_bar,
                      search_box, section, spinner, style, style_color, text_size, toggle, toggle_button, tooltip)

__all__ = [
    "imgui", "appearance", "dragdrop", "icons", "themes",
    "accent", "color", "em", "fonts",
    "UI", "UIBackend", "Theme",
    "Panel", "FunctionPanel", "PanelManager", "LogPanel",
    "MenuBar", "Titlebar", "StatusBar", "DockSpace",
    "Dialog", "Dialogs", "FileDialog", "Notifications", "Toast",
    "Shortcut", "ShortcutRegistry", "parse_chord",
    "badge", "centered_text", "col32", "colors", "danger_button", "disabled", "ellipsize", "empty_state", "font",
    "heading", "help_marker", "icon_button", "label", "label_column_width", "primary_button", "progress_bar",
    "search_box", "section", "spinner", "style", "style_color", "text_size", "toggle", "toggle_button", "tooltip",
]
