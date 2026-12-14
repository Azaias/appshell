"""
Panels: dockable windows with their own lifetime, registered with `app.ui.panels`. A new
reusable panel goes in this package.
"""
from .base import FunctionPanel, Panel, PanelManager
from .log_panel import LogPanel

__all__ = ["FunctionPanel", "LogPanel", "Panel", "PanelManager"]
