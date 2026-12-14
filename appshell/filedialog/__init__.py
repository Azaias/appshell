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
from ._blocking import open_file, open_files, pick_folder, save_file
from ._native import Filter

__all__ = ["Filter", "open_file", "open_files", "pick_folder", "save_file"]
