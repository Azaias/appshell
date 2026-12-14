"""
The frame drawn around an application's content: the title bar with its menus, the status
bar and the dock space. `app.ui` owns one of each; reach them as `app.ui.titlebar`,
`app.ui.menus`, `app.ui.statusbar` and `app.ui.dock`.
"""
from .dock import DockSpace
from .statusbar import StatusBar
from .titlebar import MenuBar, Titlebar

__all__ = ["DockSpace", "MenuBar", "StatusBar", "Titlebar"]
