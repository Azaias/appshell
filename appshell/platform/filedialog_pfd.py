"""
File dialogs through portable-file-dialogs, which comes with imgui-bundle: it asks the
desktop for its own dialog (osascript on macOS, zenity or kdialog on Linux). For the
platforms without a backend of their own here; see `appshell.filedialog` for the interface.

The dialog belongs to another process, so it is not modal to the application's window.
"""
import os
import time


def show(mode: str, title: str, folder: str, name: str, filters: list[tuple[str, list[str]]],
         owner: int | None) -> list[str]:
    try:
        from imgui_bundle import portable_file_dialogs as pfd
    except ImportError as error:
        raise RuntimeError("File dialogs need imgui-bundle on this platform") from error
    # A folder to start in ends with a separator; a file name may follow it.
    start = os.path.join(folder, "") + name if folder else name
    flat = [text for label, patterns in filters for text in (label, " ".join(patterns))]
    if mode == "folder":
        dialog = pfd.select_folder(title, start, pfd.opt.force_path if folder else pfd.opt.none)
    elif mode == "save":
        dialog = pfd.save_file(title, start, flat or None)
    else:
        dialog = pfd.open_file(title, start, flat or None,
                               pfd.opt.multiselect if mode == "open_multiple" else pfd.opt.none)
    # (Asked without waiting, and slept on here: its own waiting would keep every other
    # Python thread from running.)
    while not dialog.ready(0):
        time.sleep(0.05)
    result = dialog.result()
    paths = [result] if isinstance(result, str) else list(result)
    return [path for path in paths if path]
