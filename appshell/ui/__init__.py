"""
The UI kit: an ImGui-based interface with the chrome an application needs (title bar and
menus, status bar, dock space, panels, dialogs, toasts, shortcuts), themes and crisp fonts
at any display scale, and a set of small widgets.

    from appshell.ui import Panel, imgui, widgets

    class Inspector(Panel):
        title = "Inspector"

        def draw(self):
            widgets.section("Document")
            if widgets.primary_button("Check"):
                self.ui.notify("Checked", "success")

`app.ui` is the `UI` object; everything else here is building blocks to draw with:
`chrome` (title bar, menus, status bar, dock space), `panels`, `dialogs`, `notifications`,
`shortcuts`, `themes`, `appearance` (fonts, colours, `em` sizing), `icons`, `widgets` and
`dragdrop`.
"""
from imgui_bundle import imgui

from . import appearance, dragdrop, icons, themes, widgets
from . import chrome, dialogs, notifications, panels, shortcuts
from ._session import UI
from .panels import Panel

__all__ = [
    "UI", "Panel", "imgui",
    "appearance", "chrome", "dialogs", "dragdrop", "icons", "notifications",
    "panels", "shortcuts", "themes", "widgets",
]
