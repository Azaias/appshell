"""
The blocking file dialog calls. Each waits for the user and returns their answer; see
`appshell.filedialog` for how to use them from a running application.
"""
from pathlib import Path
from typing import Sequence

from . import _native
from ._native import Filter, normalize_filters


def open_file(title: str = "Open", folder=None, filters: Sequence[Filter] | None = None, owner=None) -> Path | None:
    """ Ask for one existing file. """
    paths = _native.show("open", title, folder, "", normalize_filters(filters), _handle(owner))
    return paths[0] if paths else None


def open_files(title: str = "Open", folder=None, filters: Sequence[Filter] | None = None, owner=None) -> list[Path]:
    """ Ask for any number of existing files. """
    return _native.show("open_multiple", title, folder, "", normalize_filters(filters), _handle(owner))


def save_file(title: str = "Save As", folder=None, name: str = "", filters: Sequence[Filter] | None = None,
              owner=None) -> Path | None:
    """
    Ask where to save: `name` is the file name suggested. The dialog itself asks before an
    existing file is chosen. On Windows a name typed without an extension gets the chosen
    filter's first one.
    """
    paths = _native.show("save", title, folder, name, normalize_filters(filters), _handle(owner))
    return paths[0] if paths else None


def pick_folder(title: str = "Select Folder", folder=None, owner=None) -> Path | None:
    """ Ask for a folder. """
    paths = _native.show("folder", title, folder, "", [], _handle(owner))
    return paths[0] if paths else None


def _handle(owner) -> int | None:
    """ The OS handle of the window a dialog belongs to: by default the running application's. """
    if owner is None:
        from ..core._application import Application
        app = Application.instance()
        owner = app.window if app is not None else None
    return getattr(owner, "native_handle", owner)
