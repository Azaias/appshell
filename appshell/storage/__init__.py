"""
Files an application keeps: where they live (`paths`) and user settings saved as JSON
(`Settings`). Nothing here needs a running application.

    from appshell.storage import Settings, paths

    logo = paths.resource_path("logo.png")
"""
from . import paths
from .settings import Settings

__all__ = ["Settings", "paths"]
