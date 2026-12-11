"""
The operating system's own file dialogs: pick a file to open, several of them, where to
save, or a folder.

    from appshell import filedialog

    path = filedialog.open_file("Open Image", filters=[("Images", "*.png *.jpg"), ("All files", "*")])
    paths = filedialog.open_files()
    path = filedialog.save_file("Export", name="scene.json", filters=[("JSON", "*.json")])
    folder = filedialog.pick_folder(folder=Path.home())

Each call blocks until the user has answered and returns None (`open_files`: an empty list)
when they cancelled. A running application shouldn't block its main loop like that. With
the UI kit, `app.ui.dialogs.open_file(...)` and its siblings ask the same questions and
answer through a callback; without it, run these on a worker thread:

    self.app.run_in_background(filedialog.open_file, "Load Level", on_done=self.load)

On Windows these are the Explorer dialogs, modal to the application's window. Elsewhere
they come from portable-file-dialogs (part of imgui-bundle), which asks the desktop:
osascript on macOS, zenity or kdialog on Linux.
"""
import os
import re
import sys
from pathlib import Path
from typing import Any, Sequence

# What a file may be called to be listed: a label and its patterns, as one string
# ("*.png *.jpg") or a sequence of them. A bare extension ("png", ".png") is fine too.
Filter = tuple[str, "str | Sequence[str]"]


def open_file(title: str = "Open", folder=None, filters: Sequence[Filter] | None = None, owner=None) -> Path | None:
    """ Ask for one existing file. """
    paths = _show("open", title, folder, "", normalize_filters(filters), _handle(owner))
    return paths[0] if paths else None


def open_files(title: str = "Open", folder=None, filters: Sequence[Filter] | None = None, owner=None) -> list[Path]:
    """ Ask for any number of existing files. """
    return _show("open_multiple", title, folder, "", normalize_filters(filters), _handle(owner))


def save_file(title: str = "Save As", folder=None, name: str = "", filters: Sequence[Filter] | None = None,
              owner=None) -> Path | None:
    """
    Ask where to save: `name` is the file name suggested. The dialog itself asks before an
    existing file is chosen. On Windows a name typed without an extension gets the chosen
    filter's first one.
    """
    paths = _show("save", title, folder, name, normalize_filters(filters), _handle(owner))
    return paths[0] if paths else None


def pick_folder(title: str = "Select Folder", folder=None, owner=None) -> Path | None:
    """ Ask for a folder. """
    paths = _show("folder", title, folder, "", [], _handle(owner))
    return paths[0] if paths else None


def normalize_filters(filters: Sequence[Filter] | None) -> list[tuple[str, list[str]]]:
    """ `filters` as `[(label, [pattern, ...]), ...]`, each pattern a glob such as "*.png" or "*". """
    result = []
    for entry in filters or []:
        try:
            label, patterns = entry
        except (TypeError, ValueError):
            raise ValueError(f"A file filter is (label, patterns), not {entry!r}") from None
        if isinstance(patterns, str):
            patterns = re.split(r"[\s;,]+", patterns.strip())
        patterns = [_pattern(str(pattern)) for pattern in patterns if str(pattern).strip()]
        if not patterns:
            raise ValueError(f"The file filter {label!r} has no patterns")
        result.append((str(label), patterns))
    return result


def _pattern(text: str) -> str:
    text = text.strip()
    if "*" in text or "?" in text:
        return text
    return "*." + text.lstrip(".")              # "png" and ".png" mean "*.png"


def _handle(owner) -> int | None:
    """ The OS handle of the window a dialog belongs to: by default the running application's. """
    if owner is None:
        from .application import Application
        app = Application.instance()
        owner = app.window if app is not None else None
    return getattr(owner, "native_handle", owner)


def _start_folder(folder) -> str:
    """ The folder to open in, as an absolute path; "" leaves it to the OS (where the user was last). """
    if not folder:
        return ""
    path = os.path.abspath(os.fspath(folder))
    if not os.path.isdir(path):
        path = os.path.dirname(path)            # a file was given: start beside it
    return path if os.path.isdir(path) else ""


def _show(mode: str, title: str, folder: Any, name: str, filters: list[tuple[str, list[str]]],
          owner: int | None) -> list[Path]:
    """
    Show one dialog and wait for the answer: the chosen paths, none when cancelled. `mode` is
    "open", "open_multiple", "save" or "folder". Everything above ends up here.
    """
    if sys.platform == "win32":
        from ..platform import filedialog_win32 as backend
    else:
        from ..platform import filedialog_pfd as backend
    return [Path(path) for path in backend.show(mode, title, _start_folder(folder), name, filters, owner)]
