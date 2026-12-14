"""
Showing one native file dialog and waiting for the answer, shared by the blocking calls and
the UI kit's dialogs. `show` picks the operating system's adapter: `_win32` on Windows,
`_pfd` (portable-file-dialogs) elsewhere.
"""
import os
import re
import sys
from pathlib import Path
from typing import Any, Sequence

# What a file may be called to be listed: a label and its patterns, as one string
# ("*.png *.jpg") or a sequence of them. A bare extension ("png", ".png") is fine too.
Filter = tuple[str, "str | Sequence[str]"]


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


def _start_folder(folder) -> str:
    """ The folder to open in, as an absolute path; "" leaves it to the OS (where the user was last). """
    if not folder:
        return ""
    path = os.path.abspath(os.fspath(folder))
    if not os.path.isdir(path):
        path = os.path.dirname(path)            # a file was given: start beside it
    return path if os.path.isdir(path) else ""


def show(mode: str, title: str, folder: Any, name: str, filters: list[tuple[str, list[str]]],
         owner: int | None) -> list[Path]:
    """
    Show one dialog and wait for the answer: the chosen paths, none when cancelled. `mode` is
    "open", "open_multiple", "save" or "folder". The blocking calls and `app.ui.dialogs`
    both end up here.
    """
    if sys.platform == "win32":
        from . import _win32 as backend
    else:
        from . import _pfd as backend
    return [Path(path) for path in backend.show(mode, title, _start_folder(folder), name, filters, owner)]
